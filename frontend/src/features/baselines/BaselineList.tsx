import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { apiDownload } from "../../api/download";
import { usePermissions } from "../../app/usePermissions";
import { Button } from "../../components/Button";
import { useToast } from "../../components/Toast";
import { ExcludedBanner } from "../srs/ExcludedBanner";
import { useBaselines, useFreezeBaseline } from "./api";
import { CompareView } from "./CompareView";

/** Baselines (US-40): labelled, frozen snapshots of the agreed requirements, and the comparison
 *  of any two ("v1.1" against "v1.0"). Freezing needs ``baseline.manage``. */
export function BaselineList() {
  const { workspaceId = "", projectId = "" } = useParams();
  const { can } = usePermissions({ projectId });
  const notify = useToast();
  const baselines = useBaselines(projectId);
  const freeze = useFreezeBaseline(projectId);
  const [label, setLabel] = useState("");
  const [note, setNote] = useState("");
  const [base, setBase] = useState<string | null>(null);
  const [target, setTarget] = useState<string | null>(null);
  const list = useMemo(() => baselines.data ?? [], [baselines.data]);
  // The list is newest first. Until the person chooses, compare the newest baseline with the one
  // before it, so the usual question ("what changed since last time?") is answered on arrival.
  useEffect(() => {
    if (list.length > 1 && base === null && target === null) {
      setBase(list[1].id);
      setTarget(list[0].id);
    }
  }, [list, base, target]);
  const fail = (error: unknown) => notify(error instanceof ApiError ? error.message : "The download failed", "error");
  const exportBaseline = (id: string, label: string, format: string) =>
    void apiDownload(`/baselines/${id}/export`, `srs-${label}.${format}`, { format }).catch(fail);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!label.trim()) return;
    freeze.mutate(
      { label: label.trim(), note: note.trim() || undefined },
      {
        onSuccess: (created) => {
          notify(`Baseline ${created.label} frozen with ${created.requirement_count} requirements`, "success");
          setLabel("");
          setNote("");
        },
        onError: (error) => notify(error instanceof ApiError ? error.message : "Could not freeze the baseline", "error"),
      },
    );
  };

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Baselines</h1>
          <p className="muted" style={{ margin: 0 }}>
            Frozen snapshots of the approved and implemented requirements. Snapshots never change.
          </p>
        </div>
        <Link to={`/w/${workspaceId}/p/${projectId}/baselines/srs`}>Updated SRS →</Link>
      </header>

      <ExcludedBanner
        openItemsPath={`/projects/${projectId}/open-items`}
        exportPath={`/projects/${projectId}/export`}
        name="current-baseline"
      />

      {can("baseline.manage") && (
        <form className="inline-form" onSubmit={submit} aria-label="Freeze a baseline">
          <label>
            Label{" "}
            <input value={label} onChange={(event) => setLabel(event.target.value)} placeholder="v1.1" maxLength={80} required />
          </label>
          <label>
            Note{" "}
            <input value={note} onChange={(event) => setNote(event.target.value)} placeholder="Sign-off with the client" />
          </label>
          <Button variant="primary" type="submit" loading={freeze.isPending}>
            Freeze baseline
          </Button>
        </form>
      )}

      {baselines.isLoading && <p className="muted">Loading…</p>}
      {!baselines.isLoading && list.length === 0 && (
        <div className="placeholder">
          <p className="placeholder-title">No baselines yet</p>
          <p className="muted">
            Freeze a baseline to keep a snapshot of the agreed requirements you can compare later.
          </p>
        </div>
      )}
      {list.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Label</th>
                <th scope="col">Requirements</th>
                <th scope="col">Baseline revision</th>
                <th scope="col">Frozen by</th>
                <th scope="col">When</th>
                <th scope="col">Export</th>
                <th scope="col">Compare</th>
              </tr>
            </thead>
            <tbody>
              {list.map((row) => (
                <tr key={row.id}>
                  <td>
                    <strong>{row.label}</strong>
                    {row.note && <div className="muted small">{row.note}</div>}
                  </td>
                  <td>{row.requirement_count}</td>
                  <td>{row.baseline_revision}</td>
                  <td>{row.created_by_name ?? "—"}</td>
                  <td>{new Date(row.created_at).toLocaleString()}</td>
                  <td>
                    {(["docx", "pdf", "md"] as const).map((format) => (
                      <Button key={format} size="sm" variant="ghost" aria-label={`Export ${row.label} as ${format.toUpperCase()}`}
                        onClick={() => exportBaseline(row.id, row.label, format)}>
                        {format.toUpperCase()}
                      </Button>
                    ))}
                  </td>
                  <td>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setBase(row.id);
                        if (target === row.id) setTarget(null);
                      }}
                      aria-pressed={base === row.id}
                    >
                      {base === row.id ? "✓ From" : "Set as from"}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setTarget(row.id);
                        if (base === row.id) setBase(null);
                      }}
                      aria-pressed={target === row.id}
                    >
                      {target === row.id ? "✓ To" : "Set as to"}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {list.length > 1 && (
        <section aria-labelledby="compare-title" className="compare-panel">
          <h2 id="compare-title">Compare two baselines</h2>
          <div className="inline-form">
            <label>
              From{" "}
              <select value={base ?? ""} onChange={(event) => setBase(event.target.value || null)}>
                <option value="">Choose…</option>
                {list.map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.label}
                  </option>
                ))}
              </select>
            </label>
            <Button
              variant="ghost"
              size="sm"
              aria-label="Swap from and to"
              onClick={() => {
                setBase(target);
                setTarget(base);
              }}
            >
              ⇄
            </Button>
            <label>
              To{" "}
              <select value={target ?? ""} onChange={(event) => setTarget(event.target.value || null)}>
                <option value="">Choose…</option>
                {list.map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <CompareView base={base} target={target} />
        </section>
      )}
    </div>
  );
}
