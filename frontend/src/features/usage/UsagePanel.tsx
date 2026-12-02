import { useState } from "react";
import { NavLink } from "react-router-dom";
import { usePermissions } from "../../app/usePermissions";
import { Button } from "../../components/Button";
import { useProjectUsage, useUsageLog, useWorkspaceUsage, type Usage } from "./api";

const number = new Intl.NumberFormat();
const day = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "long" });
const time = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

function tone(usage: { exhausted: boolean; low?: boolean }): "out" | "low" | "ok" {
  return usage.exhausted ? "out" : usage.low ? "low" : "ok";
}

/** The message shown whenever the month's AI allowance is finished (or nearly). */
export function UsageBanner({ usage }: { usage: Usage }) {
  if (usage.exhausted) {
    return (
      <p className="banner-usage banner-usage-out" role="alert">
        <strong>The AI allowance for {usage.project_name} is used up.</strong> Analysis is paused
        until {day.format(new Date(usage.resets_at))}. A project manager can raise the limit in the
        project settings. Your work so far is kept.
      </p>
    );
  }
  if (usage.low) {
    return (
      <p className="banner-usage banner-usage-low" role="status">
        Only {number.format(usage.remaining)} AI {usage.remaining === 1 ? "call" : "calls"} left this
        month for {usage.project_name}.
      </p>
    );
  }
  return null;
}

/** Project home card: calls left, the meter, estimated tokens, and (for managers) the log. */
export function UsagePanel({ projectId }: { projectId: string }) {
  const usage = useProjectUsage(projectId);
  const { can } = usePermissions({ projectId });
  const [showLog, setShowLog] = useState(false);
  const log = useUsageLog(projectId, showLog && can("baseline.manage"));
  if (!usage.data) return null;
  const u = usage.data;
  const percent = u.limit > 0 ? Math.min(100, Math.round((u.used / u.limit) * 100)) : 100;
  return (
    <section className="card usage-card" aria-label="AI usage">
      <div className="usage-head">
        <h2>AI usage this month</h2>
        <span className={`tag usage-tag usage-${tone(u)}`}>
          {u.exhausted ? "Finished" : u.low ? "Running low" : "OK"}
        </span>
      </div>
      <UsageBanner usage={u} />
      <p className="usage-figures">
        <strong>{number.format(u.remaining)}</strong> of {number.format(u.limit)} calls left ·{" "}
        {number.format(u.used)} used
      </p>
      <div
        className={`meter meter-${tone(u)}`}
        role="progressbar"
        aria-label="AI calls used"
        aria-valuemin={0}
        aria-valuemax={u.limit}
        aria-valuenow={u.used}
      >
        <span style={{ width: `${percent}%` }} />
      </div>
      <p className="muted small">
        About {number.format(u.input_tokens)} tokens sent and {number.format(u.output_tokens)}{" "}
        received (estimated). Resets on {day.format(new Date(u.resets_at))}.
        {u.blocked > 0 && ` ${number.format(u.blocked)} requests were refused after it ran out.`}
      </p>
      {can("baseline.manage") && (
        <>
          <Button size="sm" variant="ghost" aria-expanded={showLog} onClick={() => setShowLog(!showLog)}>
            {showLog ? "Hide the usage log" : "Show the usage log"}
          </Button>
          {showLog && (
            <table className="table usage-log">
              <thead>
                <tr>
                  <th scope="col">When</th>
                  <th scope="col">Model</th>
                  <th scope="col">Result</th>
                  <th scope="col">Tokens in / out</th>
                </tr>
              </thead>
              <tbody>
                {(log.data ?? []).map((call) => (
                  <tr key={call.id}>
                    <td>{time.format(new Date(call.at))}</td>
                    <td className="mono">{call.model || "—"}</td>
                    <td>{call.status === "ok" ? "Done" : call.status === "failed" ? "Failed" : "Refused: allowance finished"}</td>
                    <td className="mono">
                      {number.format(call.input_tokens)} / {number.format(call.output_tokens)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {showLog && log.data?.length === 0 && <p className="muted small">No AI calls yet this month.</p>}
        </>
      )}
    </section>
  );
}

/** Top-bar chip for the whole app: calls left across the workspace's projects. */
export function UsageChip({ workspaceId, projectId }: { workspaceId?: string; projectId?: string }) {
  const workspace = useWorkspaceUsage(workspaceId);
  const data = workspace.data;
  if (!data || !workspaceId) return null;
  const here = projectId ? data.projects.find((p) => p.project_id === projectId) : undefined;
  const shown = here ?? data;
  const state = tone({ exhausted: shown.exhausted, low: here ? here.low : false });
  const target = projectId ? `/w/${workspaceId}/p/${projectId}` : `/w/${workspaceId}`;
  return (
    <NavLink
      to={target}
      className={`usage-chip usage-${state}`}
      title={`AI calls left this month${here ? " in this project" : " across the workspace"}; tokens are estimated (${number.format(shown.input_tokens + shown.output_tokens)} so far)`}
    >
      AI {shown.exhausted ? "finished" : `${number.format(shown.remaining)} left`}
    </NavLink>
  );
}

/** Shown above every page of a project once its allowance is finished or nearly so. */
export function ProjectUsageNotice({ projectId }: { projectId: string }) {
  const usage = useProjectUsage(projectId);
  return usage.data ? <UsageBanner usage={usage.data} /> : null;
}
