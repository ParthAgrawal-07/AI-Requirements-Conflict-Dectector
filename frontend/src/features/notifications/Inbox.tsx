import { useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "../../components/Button";
import { GROUPS, useMarkRead, useNotificationCounts, useNotifications, type InboxGroup } from "./api";

const ICON: Record<InboxGroup, string> = {
  review: "◉",
  assigned: "➜",
  mentioned: "@",
  watching: "◎",
  results: "✓",
  join_requests: "＋",
};

/** Why it is here, in the words a person would use. */
const REASON: Record<InboxGroup, string> = {
  review: "Your review is required",
  assigned: "Assigned to you",
  mentioned: "You were mentioned",
  watching: "Something you watch changed",
  results: "A result on your requirement",
  join_requests: "Someone asks to join",
};

const SECOND = 1000;
function ago(iso: string, now = Date.now()): string {
  const seconds = Math.max(0, Math.round((now - new Date(iso).getTime()) / SECOND));
  if (seconds < 60) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  if (days < 8) return `${days} d ago`;
  return new Date(iso).toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" });
}

/** The inbox (US-38, interface design §11): grouped by why it is here. What waits on *you* —
 *  reviews first — is lifted to the top and marked, so it cannot be missed among the rest. Each row
 *  opens its subject and marks it done; "Mark all read" clears the bell. */
export function Inbox() {
  const [group, setGroup] = useState<InboxGroup | null>(null);
  const [unread, setUnread] = useState(true);
  const counts = useNotificationCounts();
  const list = useNotifications(group, unread);
  const markRead = useMarkRead();
  // Reviews on top, then newest first; the server's order is kept within each.
  const rows = [...(list.data ?? [])].sort(
    (a, b) => Number(b.group === "review" && !b.read) - Number(a.group === "review" && !a.read),
  );
  const waiting = counts.data?.review ?? 0;

  return (
    <div className="page inbox">
      <header className="page-header">
        <div>
          <h1>Inbox</h1>
          <p className="muted small" style={{ margin: 0 }}>
            {counts.data?.total ? `${counts.data.total} unread` : "You are up to date"}
          </p>
        </div>
        <Button variant="secondary" onClick={() => markRead.mutate("all")} disabled={!counts.data?.total}>
          Mark all read
        </Button>
      </header>

      {waiting > 0 && (
        <div className="banner banner-review" role="status">
          <p>
            <strong>
              {waiting} review{waiting === 1 ? " is" : "s are"} waiting for you.
            </strong>{" "}
            <button type="button" className="link-button" onClick={() => { setGroup("review"); setUnread(true); }}>
              Show them
            </button>
          </p>
        </div>
      )}

      <div className="inbox-layout">
        <nav aria-label="Inbox groups" className="inbox-groups">
          <button type="button" className="nav-link" aria-pressed={group === null} onClick={() => setGroup(null)}>
            <span>Everything</span> {counts.data ? <span className="count">{counts.data.total}</span> : null}
          </button>
          {GROUPS.map((item) => (
            <button
              key={item.id}
              type="button"
              className="nav-link"
              aria-pressed={group === item.id}
              onClick={() => setGroup(item.id)}
            >
              <span>
                <span className={`inbox-icon inbox-icon-${item.id}`} aria-hidden="true">{ICON[item.id]}</span> {item.label}
              </span>{" "}
              {counts.data?.[item.id] ? <span className={`count${item.id === "review" ? " count-hot" : ""}`}>{counts.data[item.id]}</span> : null}
            </button>
          ))}
        </nav>
        <section aria-label="Notifications">
          <label className="checkbox">
            <input type="checkbox" checked={unread} onChange={(event) => setUnread(event.target.checked)} /> Unread
            only
          </label>
          {list.isLoading && <p className="muted">Loading…</p>}
          {!list.isLoading && rows.length === 0 && (
            <div className="empty-state card">
              <strong>Nothing here.</strong>
              <p className="muted small" style={{ margin: 0 }}>
                {unread ? "You are up to date. Untick “Unread only” to see what you have done already." : "No notifications yet."}
              </p>
            </div>
          )}
          <ul className="inbox-list">
            {rows.map((row) => {
              const hot = row.group === "review" && !row.read;
              return (
                <li key={row.id} className={`${row.read ? "read" : "unread"}${hot ? " hot" : ""}`}>
                  <span className="sr-only">{row.read ? "Read: " : "Unread: "}</span>
                  <span className={`inbox-icon inbox-icon-${row.group}`} aria-hidden="true">{ICON[row.group]}</span>
                  <div className="inbox-body">
                    <p className="inbox-title">
                      <Link to={row.payload.url} onClick={() => !row.read && markRead.mutate([row.id])}>
                        {row.payload.title}
                      </Link>
                    </p>
                    <p className="small">
                      <span className={`tag tag-${row.group}`}>{REASON[row.group]}</span>{" "}
                      <span className="mono muted">{row.payload.key}</span>{" "}
                      <time className="muted" dateTime={row.updated_at} title={new Date(row.updated_at).toLocaleString()}>
                        {ago(row.updated_at)}
                      </time>
                    </p>
                  </div>
                  {!row.read && (
                    <Button variant="ghost" size="sm" onClick={() => markRead.mutate([row.id])}>
                      Mark done
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      </div>
    </div>
  );
}
