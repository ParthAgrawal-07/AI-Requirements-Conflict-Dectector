import { useEffect, useState } from "react";
import type { RequirementRead, RequirementState } from "../../api/types";
import { useAuth } from "../../app/auth";
import { Badge } from "../../components/Badge";
import type { BadgeTone } from "../../components/Badge";
import { useParams, useSearchParams } from "react-router-dom";
import { usePermissions } from "../../app/usePermissions";
import { Button } from "../../components/Button";
import { Icon } from "../../components/Icon";
import { Drawer } from "../../components/Drawer";
import { useMembers } from "../channels/api";
import { scopeFromParams, type DrillScope } from "../dashboard/drilldown";
import { ScopeNote } from "../dashboard/ScopeNote";
import { useRequirements, type RequirementFilters } from "./api";
import { OwnerChip } from "./OwnerChip";
import { OwnershipRequestDialog } from "./OwnershipRequestDialog";
import { VersionHistory } from "./VersionHistory";

const PAGE_SIZE = 50;

type Filter = "all" | "Approved" | "Proposed" | "mine";
const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "Approved", label: "Approved" },
  { id: "Proposed", label: "Proposed" },
  { id: "mine", label: "Mine" },
];

const STATE_TONE: Record<RequirementState, BadgeTone> = {
  Proposed: "proposed",
  Under_Review: "proposed",
  Approved: "approved",
  Implemented: "approved",
  Rejected: "neutral",
  Deprecated: "neutral",
};

const ORIGIN_LABEL: Record<RequirementRead["origin"], string> = {
  document: "Document",
  post: "Post",
  change_request: "Change request",
};

export function StateBadge({ requirement }: { requirement: RequirementRead }) {
  const label = requirement.state.replace("_", " ");
  const version = requirement.state === "Approved" ? ` v${requirement.current_version}` : "";
  return (
    <Badge tone={STATE_TONE[requirement.state]}>
      {label}
      {version}
    </Badge>
  );
}

/** The requirements screen's table (US-04): printed ID, text, state, owner, origin, group,
 *  with search, state/origin filters and pages. Shows why it is empty when it is. */
export function RequirementsTable({
  projectId,
  extractionFailed = false,
}: {
  projectId: string;
  extractionFailed?: boolean;
}) {
  const { user } = useAuth();
  const [params] = useSearchParams(); // a dashboard tile opens the list filtered (FR-28)
  const fromUrl = params.get("state");
  const [filter, setFilter] = useState<Filter>(
    fromUrl === "Approved" || fromUrl === "Proposed" ? fromUrl : "all",
  );
  // The card's whole population, any state included, until a filter here is chosen (B16).
  const [ownFilter, setOwnFilter] = useState(false);
  const drill: DrillScope = ownFilter ? {} : scopeFromParams(params);
  const [origin, setOrigin] = useState<RequirementFilters["origin"]>(undefined);
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);

  useEffect(() => {
    const timer = setTimeout(() => {
      setQ(search.trim());
      setOffset(0);
    }, 300); // don't query on every keystroke
    return () => clearTimeout(timer);
  }, [search]);

  const onFilterChange = (nextFilter: Filter) => {
    setFilter(nextFilter);
    setOwnFilter(true);
    setOffset(0);
  };

  const onOriginChange = (nextOrigin: RequirementFilters["origin"]) => {
    setOrigin(nextOrigin);
    setOffset(0);
  };

  const filters: RequirementFilters = {
    ...drill,
    q: q || undefined,
    state: filter === "Approved" || filter === "Proposed" ? filter : drill.state,
    owner: filter === "mine" ? user?.id : drill.owner,
    origin,
    limit: PAGE_SIZE,
    offset,
  };
  const { data, isLoading, isError, error } = useRequirements(projectId, filters);
  const total = data?.total ?? 0;
  const [ownership, setOwnership] = useState<RequirementRead | null>(null);
  const [history, setHistory] = useState<RequirementRead | null>(null);
  // Only a requirement of the project on screen: going Back to another project closes the drawer.
  const historyShown = history && history.project_id === projectId ? history : null;
  // The dialog follows the refreshed row (an accepted request changes the owner); the clicked
  // copy only stands in while the row is off the current page.
  const selected = ownership
    ? (data?.items.find((item) => item.requirement_id === ownership.requirement_id) ?? ownership)
    : null;
  const { can } = usePermissions({ projectId });
  const { workspaceId } = useParams();
  const members = useMembers(workspaceId);
  const names = new Map((members.data ?? []).map((m) => [m.user.id, m.user.full_name]));

  return (
    <section aria-label="Requirements">
      <ScopeNote
        scope={drill}
        ownerIsMe={drill.owner === user?.id}
        clearTo={`/w/${workspaceId ?? ""}/p/${projectId}/requirements`}
      />
      <div className="toolbar">
        <div className="pill-group" role="group" aria-label="Filter by state">
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              className="pill"
              aria-pressed={filter === item.id}
              onClick={() => onFilterChange(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="toolbar-end">
          <label className="visually-hidden" htmlFor="req-origin">
            Origin
          </label>
          <select
            id="req-origin"
            className="select"
            value={origin ?? ""}
            onChange={(event) =>
              onOriginChange((event.target.value || undefined) as RequirementFilters["origin"])
            }
          >
            <option value="">Any origin</option>
            <option value="document">Document</option>
            <option value="post">Post</option>
            <option value="change_request">Change request</option>
          </select>
          <label className="visually-hidden" htmlFor="req-search">
            Search requirements
          </label>
          <div className="search">
            <Icon name="search" />
            <input
              id="req-search"
              className="input"
              type="search"
              maxLength={200}
              placeholder="Search ID or text"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
        </div>
      </div>

      <div className="card table-wrap">
        {isError ? (
          <div className="empty-state error-state" role="alert">
            <strong>Could not load requirements:</strong>{" "}
            <span>{error instanceof Error ? error.message : "error"}</span>
          </div>
        ) : isLoading ? (
          <p className="empty-state">Loading requirements…</p>
        ) : total === 0 ? (
          <EmptyState filtered={Boolean(q || origin || filter !== "all")} failed={extractionFailed} />
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th scope="col">ID</th>
                <th scope="col">Statement</th>
                <th scope="col">State</th>
                <th scope="col">Owner</th>
                <th scope="col">Origin</th>
                <th scope="col">Group</th>
              </tr>
            </thead>
            <tbody>
              {data?.items.map((item) => (
                <tr key={item.requirement_id}>
                  <td className="mono">
                    {item.source_req_id ?? <span className="muted">—</span>}
                    {item.is_protected && (
                      <span className="protected-flag" title="Protected" aria-label="Protected">
                        ⚑
                      </span>
                    )}
                  </td>
                  <td>
                    {item.body}
                    {item.needs_review && (
                      <div className="cell-note">
                        <Badge tone="info" icon="?" title={item.review_reasons.join(" ")}>
                          Check extraction
                        </Badge>
                      </div>
                    )}
                  </td>
                  <td>
                    <StateBadge requirement={item} />{" "}
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={`History of ${item.source_req_id ?? "this requirement"}`}
                      onClick={() => setHistory(item)}
                    >
                      v{item.current_version} · History
                    </Button>
                  </td>
                  <td>
                    <OwnerChip ownerName={item.owner_name} group={null} />{" "}
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={`Ownership of ${item.source_req_id ?? "this requirement"}`}
                      onClick={() => setOwnership(item)}
                    >
                      Ownership…
                    </Button>
                  </td>
                  <td>{ORIGIN_LABEL[item.origin]}</td>
                  <td>{item.stakeholder_group ?? <span className="muted">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {total > 0 && (
        <div className="pager">
          <span className="muted">
            Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
          </span>
          <Button
            size="sm"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            Previous
          </Button>
          <Button
            size="sm"
            disabled={offset + PAGE_SIZE >= total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Next
          </Button>
        </div>
      )}

      <Drawer
        open={historyShown !== null}
        onClose={() => setHistory(null)}
        title={`History of ${historyShown?.source_req_id ?? "requirement"}`}
      >
        {historyShown && <VersionHistory requirementId={historyShown.requirement_id} />}
      </Drawer>

      {selected && (
        <OwnershipRequestDialog
          open
          onClose={() => setOwnership(null)}
          projectId={projectId}
          requirement={selected}
          canRequest={can("req.propose")}
          canManage={can("baseline.manage")}
          names={names}
        />
      )}
    </section>
  );
}

function EmptyState({ filtered, failed }: { filtered: boolean; failed: boolean }) {
  if (failed) {
    return (
      <p className="empty-state" role="status">
        Extraction failed, so there are no requirements yet. The reason is shown on the
        document above; fix the file and upload it again.
      </p>
    );
  }
  if (filtered) {
    return <p className="empty-state">No requirements match these filters.</p>;
  }
  return (
    <p className="empty-state">
      No requirements yet. Upload an SRS to extract them, or wait for a running upload to finish.
    </p>
  );
}
