import type { ChangeStatus } from "../features/changes/api";

const LABEL: Partial<Record<ChangeStatus, { text: string; tone: string }>> = {
  open: { text: "Awaiting review", tone: "tag-review" },
  needs_update: { text: "Changes requested", tone: "tag-warn" },
  approved: { text: "Ready to merge", tone: "tag-given" },
  draft: { text: "Draft", tone: "tag-muted" },
  merged: { text: "Merged", tone: "tag-merged" },
};

/** GitHub-style labels for where a change request stands. ``mine`` adds the one that matters most
 *  to the person looking: their own review is what it is waiting for. */
export function ReviewTag({ status, mine = false }: { status: ChangeStatus; mine?: boolean }) {
  const label = LABEL[status];
  return (
    <>
      {mine && <span className="tag tag-mine">● Your review is required</span>}
      {label && <span className={`tag ${label.tone}`}>{label.text}</span>}
    </>
  );
}
