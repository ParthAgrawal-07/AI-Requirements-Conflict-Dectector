import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAuth } from "../../app/auth";
import { useProjectRealtime } from "../../app/socket";
import { Button } from "../../components/Button";
import { BarChart, Donut, type Datum } from "../../components/Charts";
import { useProjectDashboard, type Counts, type DashboardFilters } from "./api";
import { drillLink, scopeOf } from "./drilldown";

const SOURCE_LABEL: Record<string, string> = { ai: "AI", rule: "Rule", person: "Person" };
const STATUS_LABEL: Record<string, string> = {
  flagged: "Open",
  confirmed: "Accepted",
  dismissed: "Dismissed",
  merged: "Merged",
  reclassified: "Reclassified",
};

interface TileProps {
  title: string;
  counts: Counts;
  label?: (key: string) => string;
  /** Where each number leads (FR-28): the list, filtered to exactly what was counted. */
  href?: (key: string) => string | null;
}

/** One card of numbers drawn as bars. Each number is a link to the filtered list it counts. */
function Tile({ title, counts, label = (key) => key, href, donut = false }: TileProps & { donut?: boolean }) {
  const entries = Object.entries(counts);
  const data = entries.map(([key, value]) => ({ key, label: label(key), value }));
  const renderCount = ({ key, value }: Datum) => {
    const to = href?.(key);
    return to && value > 0 ? <Link to={to}>{value}</Link> : value;
  };
  return (
    <section className="tile" aria-label={title}>
      <h2 className="tile-title">{title}</h2>
      {entries.length === 0 ? (
        <p className="muted small">None</p>
      ) : donut ? (
        <Donut data={data} title={title} render={renderCount} />
      ) : (
        <BarChart data={data} render={renderCount} />
      )}
    </section>
  );
}

function Kpi({ value, label, to, tone = "" }: { value: number; label: string; to: string; tone?: string }) {
  return (
    <Link to={to} className={`kpi ${tone}`}>
      <span className="kpi-value">{value}</span>
      <span className="kpi-label">{label}</span>
    </Link>
  );
}

/** Insights › Dashboard (US-13, interface design §12): findings, requirements, change requests
 *  and issues, filtered by requirement fields; the numbers equal the lists they open. */
export function DashboardPage() {
  const { workspaceId = "", projectId = "" } = useParams();
  const { user } = useAuth();
  useProjectRealtime(projectId);
  const [filters, setFilters] = useState<DashboardFilters>({});
  const [defaulted, setDefaulted] = useState(false);
  const board = useProjectDashboard(projectId, filters);
  const data = board.data;
  const base = `/w/${workspaceId}/p/${projectId}`;
  // Every number links to its list with these filters too, so the list shows what was counted.
  const scope = scopeOf(filters);

  // NFR-16: start on the view that suits the role (the server suggests it), once.
  useEffect(() => {
    if (!defaulted && data) {
      setDefaulted(true);
      if (data.suggested_filters.owner) setFilters({ owner: data.suggested_filters.owner });
    }
  }, [data, defaulted]);

  const set = (change: Partial<DashboardFilters>) =>
    setFilters((current) => {
      const next = { ...current, ...change };
      for (const key of Object.keys(next) as (keyof DashboardFilters)[]) {
        if (!next[key]) delete next[key];
      }
      return next;
    });

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Insights</h1>
          <p className="muted" style={{ margin: 0 }}>
            Counts of what analysis, rules and people found — analysis can miss issues.
          </p>
        </div>
        <Link to="ai-feedback">AI feedback →</Link>
      </header>

      <div className="filters" role="group" aria-label="Filter the dashboard">
        <label>
          <input
            type="checkbox"
            checked={filters.owner === user?.id}
            onChange={(event) => set({ owner: event.target.checked ? user?.id : undefined })}
          />{" "}
          My requirements
        </label>
        <label>
          Type{" "}
          <select
            value={filters.req_type ?? ""}
            onChange={(event) => set({ req_type: (event.target.value || undefined) as DashboardFilters["req_type"] })}
          >
            <option value="">All</option>
            <option value="functional">Functional</option>
            <option value="non_functional">Non-functional</option>
            <option value="constraint">Constraint</option>
          </select>
        </label>
        <label>
          Priority{" "}
          <select
            value={filters.priority ?? ""}
            onChange={(event) => set({ priority: (event.target.value || undefined) as DashboardFilters["priority"] })}
          >
            <option value="">All</option>
            <option value="must">Must</option>
            <option value="should">Should</option>
            <option value="could">Could</option>
            <option value="wont">Won&rsquo;t</option>
          </select>
        </label>
        <label>
          Group{" "}
          <input
            value={filters.group ?? ""}
            placeholder="e.g. Security"
            onChange={(event) => set({ group: event.target.value || undefined })}
          />
        </label>
        {Object.keys(filters).length > 0 && (
          <Button variant="ghost" size="sm" onClick={() => setFilters({})}>
            Clear filters
          </Button>
        )}
      </div>

      {board.isError && <p role="alert">The dashboard could not be loaded.</p>}
      {data && (
        <div className="kpis">
          <Kpi value={data.findings.by_status.flagged ?? 0} label="Findings to review" to={drillLink(`${base}/findings`, scope, { status: "flagged" })} tone="kpi-hot" />
          <Kpi value={data.requirements.total} label="Requirements" to={drillLink(`${base}/requirements`, scope, {})} />
          <Kpi value={data.change_requests.open} label="Open change requests" to={drillLink(`${base}/changes`, scope, { open: "true" })} />
          <Kpi value={data.issues.open} label="Open issues" to={drillLink(`${base}/issues`, scope, { status: "open" })} />
        </div>
      )}
      {data && (
        <div className="tiles">
          <Tile
            title={`Findings (${data.findings.total})`}
            counts={data.findings.by_category}
            href={(key) => drillLink(`${base}/findings`, scope, { category: key, include_dismissed: "true" })}
          />
          <Tile
            title="Findings by severity"
            counts={data.findings.by_severity}
            label={(key) => (key === "unset" ? "Not assessed" : key[0].toUpperCase() + key.slice(1))}
            href={(key) =>
              key === "unset" ? null : drillLink(`${base}/findings`, scope, { severity: key, include_dismissed: "true" })
            }
          />
          <Tile
            title="Findings by review"
            donut
            counts={data.findings.by_status}
            label={(key) => STATUS_LABEL[key] ?? key}
            href={(key) => drillLink(`${base}/findings`, scope, { status: key })}
          />
          <Tile
            title="Found by"
            counts={data.findings.by_source}
            label={(key) => SOURCE_LABEL[key] ?? key}
            href={(key) => drillLink(`${base}/findings`, scope, { source: key, include_dismissed: "true" })}
          />
          <Tile
            title={`Requirements (${data.requirements.total})`}
            donut
            counts={data.requirements.by_state}
            label={(key) => key.replace("_", " ")}
            href={(key) => drillLink(`${base}/requirements`, scope, { state: key })}
          />
          <Tile
            title={`Open change requests (${data.change_requests.open})`}
            counts={data.change_requests.by_risk}
            label={(key) => (key === "unknown" ? "Checks not run" : `${key[0].toUpperCase()}${key.slice(1)} risk`)}
            href={(key) => drillLink(`${base}/changes`, scope, { open: "true", risk: key })}
          />
          <Tile
            title="Issues"
            counts={{ open: data.issues.open, closed: data.issues.closed, "opened automatically, open": data.issues.auto_open }}
            label={(key) => key[0].toUpperCase() + key.slice(1)}
            href={(key) =>
              drillLink(`${base}/issues`, scope, {
                status: key === "closed" ? "closed" : "open",
                auto: key === "open" || key === "closed" ? undefined : "true",
              })
            }
          />
        </div>
      )}
    </div>
  );
}
