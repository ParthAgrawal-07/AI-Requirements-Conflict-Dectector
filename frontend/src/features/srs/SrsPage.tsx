import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { apiDownload } from "../../api/download";
import { usePermissions } from "../../app/usePermissions";
import { Button } from "../../components/Button";
import { useToast } from "../../components/Toast";
import { useDiscard, useFidelity, usePublish, useSrs, useSrsCompare, useSrsList, type Srs, type SrsDetail } from "./api";
import { ExcludedBanner } from "./ExcludedBanner";
import { ReadinessCard } from "./ReadinessCard";
import { SectionReview } from "./SectionReview";

/** Baselines › Updated SRS (Pranshu — US-61, US-41, US-59; interface design §8d): readiness, then
 *  section-by-section review with the fidelity check, then published versions to compare and
 *  export as DOCX, PDF or Markdown beside the open-items report. */
export function SrsPage() {
  const { workspaceId = "", projectId = "" } = useParams();
  const list = useSrsList(projectId);
  const versions = list.data ?? [];
  const draft = versions.find((d) => d.status === "draft" || d.status === "generating");
  const published = versions.filter((d) => d.status === "published");
  const [openedId, setOpenedId] = useState<string | null>(null);
  const draftId = openedId ?? draft?.id ?? null;

  return (
    <div className="page srs-page">
      <p>
        <Link to={`/w/${workspaceId}/p/${projectId}/baselines`}>← Baselines</Link>
      </p>
      <header className="page-header">
        <h1>Updated SRS</h1>
        {published[0] && (
          <span className="muted small">
            SRS {published[0].version_label} published{" "}
            {published[0].published_at ? new Date(published[0].published_at).toLocaleDateString() : ""}
          </span>
        )}
      </header>
      {list.isLoading && <p className="muted">Loading…</p>}
      {!list.isLoading && !draftId && <ReadinessCard onCreated={setOpenedId} />}
      {draftId && <Draft projectId={projectId} srsId={draftId} onClosed={() => setOpenedId(null)} />}
      <Published versions={published} />
    </div>
  );
}

function Draft({ projectId, srsId, onClosed }: { projectId: string; srsId: string; onClosed: () => void }) {
  const srs = useSrs(srsId);
  const data = srs.data;
  if (!data) return srs.isLoading ? <p className="muted">Loading the draft…</p> : null;
  if (data.status === "published" || data.status === "discarded") return null;
  return (
    <section aria-label="Review">
      <header className="row-actions">
        <h2>Review · SRS draft</h2>
        <span className="muted small">
          {data.sections_accepted} of {data.sections_total} sections accepted · Fidelity:{" "}
          {data.fidelity ? (data.fidelity.passed ? "passed" : "failed") : "not run"}
          {data.status === "generating" && " · the AI is writing the narrative…"}
        </span>
      </header>
      {data.override_reason && (
        <p className="small" role="note">
          Generated with open items: {data.override_reason} (Appendix B lists them).
        </p>
      )}
      <SectionReview projectId={projectId} srs={data} />
      <Gate projectId={projectId} srs={data} onClosed={onClosed} />
    </section>
  );
}

function Gate({ projectId, srs, onClosed }: { projectId: string; srs: SrsDetail; onClosed: () => void }) {
  const { can } = usePermissions({ projectId });
  const notify = useToast();
  const fidelity = useFidelity(srs.id);
  const publish = usePublish(srs.id, projectId);
  const discard = useDiscard(srs.id, projectId);
  const allAccepted = srs.sections_accepted === srs.sections_total;
  const report = srs.fidelity;
  const fail = (error: unknown) => notify(error instanceof ApiError ? error.message : "Something went wrong", "error");
  return (
    <div className="srs-gate">
      {report && !report.passed && (
        <div role="alert">
          <p>The fidelity check fails:</p>
          <ul>
            {report.failures.map((f, i) => (
              <li key={i}>{f.message}</li>
            ))}
          </ul>
        </div>
      )}
      {report?.passed && <p className="small">✓ Every baseline requirement appears once, verbatim; nothing else does.</p>}
      <div className="row-actions">
        {can("srs.generate") && (
          <Button loading={fidelity.isPending} disabled={srs.status !== "draft"}
            onClick={() => fidelity.mutate(undefined, { onError: fail })}>
            Run fidelity check
          </Button>
        )}
        {can("srs.publish") && (
          <Button variant="primary" loading={publish.isPending} disabled={!allAccepted || !report?.passed}
            title={!allAccepted ? "Accept every section first" : !report?.passed ? "Run a passing fidelity check first" : undefined}
            onClick={() => publish.mutate(undefined, { onError: fail, onSuccess: (d) => notify(`SRS ${d.version_label} published`, "success") })}>
            Publish
          </Button>
        )}
        {can("srs.generate") && (
          <Button variant="ghost" loading={discard.isPending}
            onClick={() => discard.mutate(undefined, { onError: fail, onSuccess: onClosed })}>
            Discard draft
          </Button>
        )}
        <Button variant="ghost" onClick={() => void apiDownload(`/srs/${srs.id}/export`, "srs-draft.md", { format: "md" }).catch(fail)}>
          Preview as Markdown
        </Button>
      </div>
    </div>
  );
}

function Published({ versions }: { versions: Srs[] }) {
  const notify = useToast();
  const [base, setBase] = useState<string | null>(null);
  const [target, setTarget] = useState<string | null>(null);
  const comparison = useSrsCompare(base, target);
  if (versions.length === 0) return null;
  const latest = versions[0];
  const download = (srs: Srs, format: string) =>
    void apiDownload(`/srs/${srs.id}/export`, `srs-${srs.version_label}.${format}`, { format }).catch((error) =>
      notify(error instanceof ApiError ? error.message : "The download failed", "error"),
    );
  return (
    <section aria-label="Published versions">
      <h2>Published</h2>
      <ExcludedBanner openItemsPath={`/srs/${latest.id}/open-items`} name={`srs-${latest.version_label}`} />
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Version</th>
              <th scope="col">Baseline revision</th>
              <th scope="col">Published</th>
              <th scope="col">Export</th>
              <th scope="col">Compare</th>
            </tr>
          </thead>
          <tbody>
            {versions.map((v) => (
              <tr key={v.id}>
                <td>
                  <strong>SRS {v.version_label}</strong>
                </td>
                <td>{v.baseline_revision}</td>
                <td>
                  {v.published_at ? new Date(v.published_at).toLocaleString() : "—"}
                  {v.published_by_name && ` · ${v.published_by_name}`}
                </td>
                <td>
                  {(["docx", "pdf", "md"] as const).map((format) => (
                    <Button key={format} size="sm" variant="ghost" onClick={() => download(v, format)}>
                      {format.toUpperCase()}
                    </Button>
                  ))}
                </td>
                <td>
                  <label>
                    <input type="radio" name="srs-base" checked={base === v.id} onChange={() => setBase(v.id)} /> from
                  </label>{" "}
                  <label>
                    <input type="radio" name="srs-target" checked={target === v.id} onChange={() => setTarget(v.id)} /> to
                  </label>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {comparison.data && (
        <div className="srs-compare" aria-live="polite">
          <h3>
            SRS {comparison.data.base.version_label} → {comparison.data.target.version_label}
          </h3>
          <p className="small">
            Requirements: {comparison.data.requirements.added.length} added ·{" "}
            {comparison.data.requirements.changed.length} changed · {comparison.data.requirements.removed.length} removed
          </p>
          <ul className="small">
            {comparison.data.sections
              .filter((s) => s.change !== "unchanged")
              .map((s) => (
                <li key={s.key}>
                  {s.title}: {s.change}
                </li>
              ))}
          </ul>
        </div>
      )}
    </section>
  );
}
