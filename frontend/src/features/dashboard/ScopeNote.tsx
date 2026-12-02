import { Link } from "react-router-dom";
import { hasScope, type DrillScope } from "./drilldown";

const LABEL: Record<keyof DrillScope, string> = {
  req_type: "type",
  group: "group",
  owner: "owner",
  state: "state",
  priority: "priority",
};

export interface ScopeNoteProps {
  scope: DrillScope;
  /** Who the owner filter names, when it is the viewer. */
  ownerIsMe?: boolean;
  /** The same list without the dashboard's filters. */
  clearTo: string;
}

/** Says that a list was opened from a filtered dashboard card, and offers the whole list. */
export function ScopeNote({ scope, ownerIsMe = false, clearTo }: ScopeNoteProps) {
  if (!hasScope(scope)) return null;
  const parts = (Object.keys(scope) as (keyof DrillScope)[]).map((key) =>
    key === "owner" ? (ownerIsMe ? "owner: me" : "one owner") : `${LABEL[key]}: ${String(scope[key]).replace("_", " ")}`,
  );
  return (
    <p className="banner" role="status">
      About requirements filtered on the dashboard ({parts.join(", ")}). <Link to={clearTo}>Show all</Link>
    </p>
  );
}
