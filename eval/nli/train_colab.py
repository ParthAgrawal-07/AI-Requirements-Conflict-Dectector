"""Fine-tune an NLI cross-encoder on requirement pairs (exploratory; see ``build_pairs.py``).

Runs on Google Colab (T4 GPU) or any machine with torch + transformers. Starts from an
NLI-trained DeBERTa-v3 checkpoint and keeps its 3-way head (contradiction / entailment /
neutral), so the result is a drop-in for ``eval/nli_eval.py --model <folder>``.

Colab::

    # Runtime → Change runtime type → T4 GPU; upload train.jsonl, val.jsonl, train_colab.py
    !pip -q install sentencepiece
    !python train_colab.py --train train.jsonl --val val.jsonl --out nli-req-deberta
    !zip -qr nli-req-deberta.zip nli-req-deberta

It prints validation accuracy and per-label F1 before training (zero-shot) and after each
epoch, and writes ``training_log.json`` into the folder.

v2: ``--mnli N`` mixes N general MNLI pairs into training (and scores 1,000 MNLI validation
pairs) so the model keeps general reading ability; v1, trained on requirement pairs alone,
forgot how to recognise reworded duplicates. Every epoch is saved to ``<out>/epoch-<n>`` with
fp16 weights (~370 MB each) because the synthetic validation set saturates after one epoch —
the epoch is chosen on benchmark v2's dev split instead (``eval/nli_eval.py``).
"""

import argparse
import json
import math
import random
import time
from pathlib import Path

import torch
from torch.utils.data import DataLoader
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

LABELS = ("contradiction", "entailment", "neutral")


def load(path: Path) -> list[dict[str, str]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def mnli(train_rows: int, val_rows: int, seed: int) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    from datasets import load_dataset

    names = {0: "entailment", 1: "neutral", 2: "contradiction"}  # the dataset card's order

    def take(split: str, n: int) -> list[dict[str, str]]:
        data = load_dataset("nyu-mll/multi_nli", split=split).shuffle(seed=seed).select(range(n))
        return [{"premise": r["premise"], "hypothesis": r["hypothesis"], "label": names[r["label"]],
                 "family": "mnli"} for r in data if r["label"] in names]  # fmt: skip

    return take("train", train_rows), take("validation_matched", val_rows)


def evaluate(model, tokenizer, rows, label_id, device, max_len, batch_size) -> dict[str, float]:  # type: ignore[no-untyped-def]
    model.eval()
    predicted: list[int] = []
    with torch.no_grad():
        for i in range(0, len(rows), batch_size):
            chunk = rows[i : i + batch_size]
            enc = tokenizer([r["premise"] for r in chunk], [r["hypothesis"] for r in chunk],
                            truncation=True, max_length=max_len, padding=True, return_tensors="pt").to(device)  # fmt: skip
            with torch.autocast(device_type=device.type, enabled=device.type == "cuda"):
                predicted += model(**enc).logits.argmax(-1).tolist()
    gold = [label_id[r["label"]] for r in rows]
    result = {"accuracy": sum(p == g for p, g in zip(predicted, gold)) / len(gold)}
    f1s = []
    for name in LABELS:
        k = label_id[name]
        tp = sum(p == k and g == k for p, g in zip(predicted, gold))
        fp = sum(p == k and g != k for p, g in zip(predicted, gold))
        fn = sum(p != k and g == k for p, g in zip(predicted, gold))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        result |= {f"{name}_precision": precision, f"{name}_recall": recall, f"{name}_f1": f1}
        f1s.append(f1)
    result["macro_f1"] = sum(f1s) / len(f1s)
    model.train()
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, default=Path("train.jsonl"))
    parser.add_argument("--val", type=Path, default=Path("val.jsonl"))
    parser.add_argument("--base", default="cross-encoder/nli-deberta-v3-base")
    parser.add_argument("--out", type=Path, default=Path("nli-req-deberta"))
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--lr", type=float, default=1e-5)
    parser.add_argument("--mnli", type=int, default=8000, help="MNLI pairs mixed in; 0 = none")
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--max-len", type=int, default=160)
    parser.add_argument("--warmup", type=float, default=0.1)
    parser.add_argument("--no-fp16", action="store_true", help="if the loss turns NaN")
    parser.add_argument("--seed", type=int, default=314)
    args = parser.parse_args()

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("device:", device, torch.cuda.get_device_name(0) if device.type == "cuda" else "")

    tokenizer = AutoTokenizer.from_pretrained(args.base)
    model = AutoModelForSequenceClassification.from_pretrained(args.base).to(device)
    label_id = {name.lower(): int(i) for i, name in model.config.id2label.items()}
    assert set(LABELS) <= set(label_id), f"not a 3-way NLI model: {model.config.id2label}"

    train, val = load(args.train), load(args.val)
    mnli_val: list[dict[str, str]] = []
    if args.mnli:
        mnli_train, mnli_val = mnli(args.mnli, 1000, args.seed)
        train += mnli_train
        random.shuffle(train)
    print(f"train {len(train)} rows ({args.mnli} MNLI), val {len(val)} rows")
    log: dict[str, object] = {"base": args.base, "args": {k: str(v) for k, v in vars(args).items()}}

    def validate() -> dict[str, float]:
        scores = evaluate(model, tokenizer, val, label_id, device, args.max_len, 64)
        if mnli_val:
            scores["mnli_accuracy"] = evaluate(model, tokenizer, mnli_val, label_id, device, args.max_len, 64)["accuracy"]
        return scores

    zero_shot = validate()
    print("zero-shot val:", json.dumps({k: round(v, 3) for k, v in zero_shot.items()}))
    log["zero_shot"] = zero_shot

    def collate(batch: list[dict[str, str]]) -> dict[str, torch.Tensor]:
        enc = tokenizer([r["premise"] for r in batch], [r["hypothesis"] for r in batch],
                        truncation=True, max_length=args.max_len, padding=True, return_tensors="pt")  # fmt: skip
        enc["labels"] = torch.tensor([label_id[r["label"]] for r in batch])
        return dict(enc)

    loader = DataLoader(train, batch_size=args.batch_size, shuffle=True, collate_fn=collate)
    steps = len(loader) * args.epochs
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    scheduler = get_linear_schedule_with_warmup(optimizer, math.ceil(steps * args.warmup), steps)
    use_fp16 = device.type == "cuda" and not args.no_fp16
    scaler = torch.amp.GradScaler("cuda", enabled=use_fp16)

    epochs: list[dict[str, float]] = []
    model.train()
    for epoch in range(1, args.epochs + 1):
        start, total = time.time(), 0.0
        for step, batch in enumerate(loader, start=1):
            batch = {k: v.to(device) for k, v in batch.items()}
            with torch.autocast(device_type=device.type, enabled=use_fp16):
                loss = model(**batch).loss
            if not torch.isfinite(loss):
                raise SystemExit("loss is NaN/inf — rerun with --no-fp16")
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            optimizer.zero_grad()
            scheduler.step()
            total += loss.item()
            if step % 100 == 0:
                print(f"epoch {epoch} step {step}/{len(loader)} loss {total / step:.4f}")
        scores = validate()
        scores |= {"epoch": epoch, "train_loss": total / len(loader), "seconds": time.time() - start}
        epochs.append(scores)
        print(f"epoch {epoch} val:", json.dumps({k: round(v, 3) for k, v in scores.items()}))
        folder = args.out / f"epoch-{epoch}"
        half = {k: v.half() if v.is_floating_point() else v for k, v in model.state_dict().items()}
        model.save_pretrained(folder, state_dict=half)
        tokenizer.save_pretrained(folder)
        print(f"saved epoch {epoch} to {folder}")
    log["epochs"] = epochs
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "training_log.json").write_text(json.dumps(log, indent=1), encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()
