import type { DashboardFilters } from "./api";

/** The dashboard's requirement filters that every list it links to accepts (FR-28). The backend
 *  applies them with the same queries as the counts, so a list shows exactly what was counted
 *  (review B16). */
export type DrillScope = Pick<DashboardFilters, "req_type" | "group" | "owner" | "state" | "priority">;

const KEYS = ["req_type", "group", "owner", "state", "priority"] as const;

/** The scope of a dashboard (its filters, minus the single-requirement one). */
export function scopeOf(filters: DashboardFilters): DrillScope {
  return Object.fromEntries(KEYS.flatMap((key) => (filters[key] ? [[key, filters[key]]] : []))) as DrillScope;
}

/** The scope a list was opened with, read from its URL. */
export function scopeFromParams(params: URLSearchParams): DrillScope {
  return Object.fromEntries(KEYS.flatMap((key) => (params.get(key) ? [[key, params.get(key)]] : []))) as DrillScope;
}

export function hasScope(scope: DrillScope): boolean {
  return Object.keys(scope).length > 0;
}

/** ``path`` with the scope and the clicked dimension (which wins over the scope) as its query. */
export function drillLink(path: string, scope: DrillScope, clicked: Record<string, string | undefined> = {}): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries({ ...scope, ...clicked })) {
    if (value) query.set(key, value);
  }
  const text = query.toString();
  return text ? `${path}?${text}` : path;
}
