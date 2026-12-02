import { useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { useAuth } from "../../app/auth";
import { useProjectRealtime } from "../../app/socket";
import { Button } from "../../components/Button";
import {
  STATUS_LABEL,
  useFindings,
  type FindingCategory,
  type FindingFilters,
  type FindingStatus,
} from "./api";
import { FindingCard } from "./FindingCard";
import { FindingDrawer } from "./FindingDrawer";
import { scopeFromParams } from "../dashboard/drilldown";
import { ScopeNote } from "../dashboard/ScopeNote";

const CATEGORIES: FindingCategory[] = ["Conflicting", "Duplicate", "Dependent", "Ambiguous", "Incomplete"];
const STATUSES = Object.keys(STATUS_LABEL) as FindingStatus[];
const PAGE = 20;

/** The project's findings (US-05, US-07, US-10): most confident first, filter by category, review
 *  state or low confidence, open one side by side and review it there. */
export function FindingsPage() {
  const { workspaceId = "", projectId = "" } = useParams();
  const { user } = useAuth();
  useProjectRealtime(projectId);
  // A dashboard tile or a notification opens this page already filtered (FR-28, US-38).
  const [params] = useSearchParams();
  const [category, setCategory] = useState<FindingCategory | undefined>(
    (params.get("category") as FindingCategory | null) ?? undefined,
  );
  const [status, setStatus] = useState<FindingStatus | undefined>(
    (params.get("status") as FindingStatus | null) ?? undefined,
  );
  const severity = (params.get("severity") as FindingFilters["severity"] | null) ?? undefined;
  const source = params.get("source") ?? undefined;
  const scope = scopeFromParams(params);
  const includeDismissed = params.get("include_dismissed") === "true" || undefined;
  const [lowOnly, setLowOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<string | null>(params.get("finding"));
  const findings = useFindings(projectId, {
    category,
    status,
    low_confidence: lowOnly ? true : undefined,
    severity,
    source,
    include_dismissed: includeDismissed,
    limit: PAGE,
    offset,
  }, scope);
  const page = findings.data;

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>Findings</h1>
          <p className="page-sub">
            Found by AI analysis and rule checks — both can miss issues, and people decide.
          </p>
        </div>
      </div>
      <ScopeNote
        scope={scope}
        ownerIsMe={scope.owner === user?.id}
        clearTo={`/w/${workspaceId}/p/${projectId}/findings`}
      />
      <div className="filters" role="group" aria-label="Filter findings">
        <label>
          Category{" "}
          <select
            value={category ?? ""}
            onChange={(event) => {
              setCategory((event.target.value || undefined) as FindingCategory | undefined);
              setOffset(0);
            }}
          >
            <option value="">All</option>
            {CATEGORIES.map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
        </label>
        <label>
          Review{" "}
          <select
            value={status ?? ""}
            onChange={(event) => {
              setStatus((event.target.value || undefined) as FindingStatus | undefined);
              setOffset(0);
            }}
          >
            <option value="">All</option>
            {STATUSES.map((item) => (
              <option key={item} value={item}>
                {STATUS_LABEL[item]}
              </option>
            ))}
          </select>
        </label>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={lowOnly}
            onChange={(event) => {
              setLowOnly(event.target.checked);
              setOffset(0);
            }}
          />{" "}
          Only low confidence
        </label>
      </div>
      {findings.isLoading && <p className="page-state">Loading findings…</p>}
      {findings.isError && <p role="alert">The findings could not be loaded.</p>}
      {page && page.items.length === 0 && (
        <div className="placeholder">
          <p className="placeholder-title">No findings yet</p>
          <p className="muted">They appear here when an analysis finishes.</p>
        </div>
      )}
      <div className="finding-list">
        {page?.items.map((finding) => (
          <FindingCard key={finding.id} finding={finding} onOpen={(f) => setOpen(f.id)} />
        ))}
      </div>
      {page && page.total > PAGE && (
        <nav className="pager" aria-label="Pages">
          <Button size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
            Previous
          </Button>
          <span className="muted">
            {offset + 1}–{Math.min(offset + PAGE, page.total)} of {page.total}
          </span>
          <Button size="sm" disabled={offset + PAGE >= page.total} onClick={() => setOffset(offset + PAGE)}>
            Next
          </Button>
        </nav>
      )}
      <FindingDrawer projectId={projectId} findingId={open} onClose={() => setOpen(null)} />
    </div>
  );
}
