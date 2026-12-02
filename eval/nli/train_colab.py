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

import json
from pathlib import Path

import torch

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
