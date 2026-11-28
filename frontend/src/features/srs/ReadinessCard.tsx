import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { usePermissions } from "../../app/usePermissions";
import { Button } from "../../components/Button";
import { useToast } from "../../components/Toast";
import { useBaselines } from "../baselines/api";
import { useCreateSrs, useReadiness, type ReadinessCheck } from "./api";

const OK_TEXT: Record<ReadinessCheck["key"], string> = {
  open_questions: "No open clarification questions",
  high_findings: "No open High finding without an accepted risk",
  open_change_requests: "No open change requests on included requirements",
  open_issues: "No open issues on included requirements",
};

/** The readiness checklist (Pranshu — US-61, FR-106; interface design §8d): blocking items link to
 *  where they are fixed; a Project Manager may override with a reason, which attaches the
 *  open-items report. */
export function ReadinessCard({ onCreated }: { onCreated: (id: string) => void }) {
  const { workspaceId = "", projectId = "" } = useParams();
  const { can } = usePermissions({ projectId });
  const notify = useToast();
  const baselines = useBaselines(projectId);
  const [baselineId, setBaselineId] = useState<string | null>(null);
  const readiness = useReadiness(projectId, baselineId);
  const create = useCreateSrs(projectId);
  const [overriding, setOverriding] = useState(false);
  const [reason, setReason] = useState("");
  const base = `/w/${workspaceId}/p/${projectId}`;
  const href = (type: string, id: string) =>
    type === "finding" ? `${base}/findings?finding=${id}` : type === "issue" ? `${base}/issues/${id}` : `${base}/changes/${id}`;
  const data = readiness.data;

  const generate = (override?: string) =>
    create.mutate(
      { baseline_id: baselineId, override_reason: override },
      {
        onSuccess: (created) => onCreated(created.id),
        onError: (error) => notify(error instanceof ApiError ? error.message : "Could not start the draft", "error"),
      },
    );

  return (
    <section className="card readiness-card" aria-label="Readiness">
      <h2>Readiness</h2>
      <label className="small">
        From{" "}
        <select className="select" value={baselineId ?? ""} onChange={(e) => setBaselineId(e.target.value || null)}>
          <option value="">the current baseline</option>
          {(baselines.data ?? []).map((b) => (
            <option key={b.id} value={b.id}>
              baseline {b.label}
            </option>
          ))}
        </select>
      </label>
      {readiness.isLoading && <p className="muted">Checking…</p>}
      {data && (
        <>
          <p className="muted small">
            {data.requirements} approved and implemented requirements · baseline revision {data.baseline_revision}
          </p>
          <ul className="readiness">
            {data.checks.map((check) => (
              <li key={check.key}>
                <span aria-hidden="true">{check.ok ? "✓" : "✗"}</span>{" "}
                {check.ok ? OK_TEXT[check.key] : `${check.count} ${check.label.toLowerCase()}`}
                {!check.ok &&
                  check.links.map((link) => (
                    <span key={link.id}>
                      {" "}
                      <Link to={href(link.type, link.id)}>{link.key}</Link>
                    </span>
                  ))}
              </li>
            ))}
          </ul>
          <div className="row-actions">
            <Button variant="primary" disabled={!data.ready || !can("srs.generate")} loading={create.isPending}
              onClick={() => generate()}>
              Generate draft
            </Button>
            {!data.ready && can("srs.publish") && (
              <Button variant="ghost" aria-expanded={overriding} onClick={() => setOverriding(!overriding)}>
                Override with a reason…
              </Button>
            )}
          </div>
          {overriding && (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                if (reason.trim()) generate(reason.trim());
              }}
            >
              <label className="field">
                Why generate now? (recorded; the open-items report is attached)
                <textarea rows={2} maxLength={2000} value={reason} onChange={(e) => setReason(e.target.value)} />
              </label>
              <Button type="submit" disabled={!reason.trim()} loading={create.isPending}>
                Generate with open items
              </Button>
            </form>
          )}
        </>
      )}
    </section>
  );
}
