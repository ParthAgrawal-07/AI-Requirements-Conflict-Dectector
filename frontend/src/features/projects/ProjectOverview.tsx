// Project home overview (US-13 headline numbers on the Home board): four tiles that say where the
// project stands and open the page behind each number. Reads GET /projects/{p}/analytics with no
// filters, the same query (and cache entry) as the Insights page, so both stay live together.

import { Link } from "react-router-dom";
import { useProjectDashboard } from "../dashboard/api";

interface Tile {
  label: string;
  value: number;
  note: string;
  to: string;
  tone?: "conflict" | "proposed";
}

const NO_FILTERS = {};

interface ProjectOverviewProps {
  projectId: string;
  /** The project's route prefix, e.g. /w/{w}/p/{p}. */
  base: string;
}

export function ProjectOverview({ projectId, base }: ProjectOverviewProps) {
  const dashboard = useProjectDashboard(projectId, NO_FILTERS);

  if (dashboard.isError) return null; // the rest of Home still works without the numbers
  const data = dashboard.data;
  if (!data) {
    return (
      <div className="stat-grid" aria-busy="true" aria-label="Loading project overview">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="stat-tile stat-tile-loading" />
        ))}
      </div>
    );
  }

  // "Open" means still awaiting review (flagged), as on Insights and the workspace list;
  // accepted (confirmed) findings are counted there separately.
  const openFindings = data.findings.by_status.flagged ?? 0;
  const high = data.findings.by_severity.high ?? 0;
  const approved = data.requirements.by_state.Approved ?? 0;
  const tiles: Tile[] = [
    {
      label: "Requirements",
      value: data.requirements.total,
      note: `${approved} approved`,
      to: `${base}/requirements`,
    },
    {
      label: "Open findings",
      value: openFindings,
      note: high > 0 ? `${high} high severity` : "None high severity",
      to: `${base}/findings`,
      tone: openFindings > 0 ? "conflict" : undefined,
    },
    {
      label: "Open issues",
      value: data.issues.open,
      note: `${data.issues.auto_open} opened automatically`,
      to: `${base}/issues`,
    },
    {
      label: "Open change requests",
      value: data.change_requests.open,
      note: data.change_requests.open > 0 ? "Waiting for review" : "Nothing waiting",
      to: `${base}/changes`,
      tone: data.change_requests.open > 0 ? "proposed" : undefined,
    },
  ];

  return (
    <ul className="stat-grid" aria-label="Project overview">
      {tiles.map((tile) => (
        <li key={tile.label}>
          <Link className="stat-tile" to={tile.to} data-tone={tile.tone}>
            <span className="stat-label">{tile.label}</span>
            <span className="stat-value">{tile.value}</span>
            <span className="stat-note">{tile.note}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
