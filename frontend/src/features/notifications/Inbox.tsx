import { useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "../../components/Button";
import { Icon, type IconName } from "../../components/Icon";
import {
  GROUPS,
  useMarkRead,
  useNotificationCounts,
  useNotifications,
  type InboxGroup,
  type Notification,
} from "./api";

const GROUP_ICON: Record<InboxGroup, IconName> = {
  review: "changes",
  assigned: "user",
  mentioned: "at",
  watching: "eye",
  results: "findings",
  join_requests: "members",
};

const TIME = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });
const DAY = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });
const DAY_YEAR = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" });

/** "Today, 1:29 PM", "Yesterday, 9:02 AM", "Nov 3, 4:15 PM" — minutes are enough for an inbox. */
export function formatWhen(iso: string, now: Date = new Date()): string {
  const when = new Date(iso);
  const startOfDay = (date: Date) => new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
  const days = Math.round((startOfDay(now) - startOfDay(when)) / 86_400_000);
  const day =
    days === 0 ? "Today"
    : days === 1 ? "Yesterday"
    : when.getFullYear() === now.getFullYear() ? DAY.format(when)
    : DAY_YEAR.format(when);
  return `${day}, ${TIME.format(when)}`;
}

/** Why it is here, in the words a person would use. */
const REASON: Record<InboxGroup, string> = {
  review: "Your review is required",
  assigned: "Assigned to you",
  mentioned: "You were mentioned",
  watching: "Something you watch changed",
  results: "A result on your requirement",
  join_requests: "Someone asks to join",
};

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
  const total = counts.data?.total ?? 0;

  return (
    <div className="page inbox">
      <header className="page-header">
        <div>
          <h1>Inbox</h1>
          <p className="page-sub">{total ? `${total} unread` : "Nothing unread"}</p>
        </div>
        <Button onClick={() => markRead.mutate("all")} disabled={!total}>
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
          <GroupButton
            icon="inbox"
            label="Everything"
            count={total}
            selected={group === null}
            onSelect={() => setGroup(null)}
          />
          {GROUPS.map((item) => (
            <GroupButton
              key={item.id}
              icon={GROUP_ICON[item.id]}
              label={item.label}
              count={counts.data?.[item.id] ?? 0}
              selected={group === item.id}
              onSelect={() => setGroup(item.id)}
            />
          ))}
        </nav>
        <section aria-label="Notifications" className="inbox-main">
          <div className="pill-group" role="group" aria-label="Show">
            <button type="button" className="pill" aria-pressed={unread} onClick={() => setUnread(true)}>
              Unread
            </button>
            <button type="button" className="pill" aria-pressed={!unread} onClick={() => setUnread(false)}>
              All
            </button>
          </div>
          {list.isLoading && <p className="page-state">Loading…</p>}
          {!list.isLoading && rows.length === 0 && (
            <div className="placeholder">
              <p className="placeholder-title">You are up to date</p>
              <p className="muted">
                {unread ? (
                  <>
                    No unread notifications here.{" "}
                    <button type="button" className="link-button" onClick={() => setUnread(false)}>
                      Show earlier ones
                    </button>
                  </>
                ) : (
                  "Reviews, assignments, mentions and analysis results for you land here."
                )}
              </p>
            </div>
          )}
          {rows.length > 0 && (
            <ul className="inbox-list">
              {rows.map((row) => (
                <InboxRow key={row.id} row={row} onDone={() => markRead.mutate([row.id])} />
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

interface GroupButtonProps {
  icon: IconName;
  label: string;
  count: number;
  selected: boolean;
  onSelect: () => void;
}

function GroupButton({ icon, label, count, selected, onSelect }: GroupButtonProps) {
  return (
    <button type="button" className="inbox-group" aria-pressed={selected} onClick={onSelect}>
      <Icon name={icon} />
      <span className="inbox-group-label">{label}</span>
      {count > 0 && <span className="count">{count}</span>}
    </button>
  );
}

function InboxRow({ row, onDone }: { row: Notification; onDone: () => void }) {
  const reason = row.read ? GROUPS.find((group) => group.id === row.group)?.label : REASON[row.group];
  return (
    <li className={`inbox-row ${row.read ? "is-read" : "is-unread"}${row.group === "review" && !row.read ? " needs-me" : ""}`}>
      <span className="inbox-dot" aria-hidden="true" />
      <span className="inbox-icon" aria-hidden="true">
        <Icon name={GROUP_ICON[row.group]} />
      </span>
      <div className="inbox-text">
        <span className="sr-only">{row.read ? "Read: " : "Unread: "}</span>
        <Link className="inbox-title" to={row.payload.url} onClick={() => !row.read && onDone()}>
          {row.payload.title}
        </Link>
        <span className="inbox-meta">
          <span className={`tag tag-${row.group}`}>{reason}</span>
          {row.payload.key && <span className="mono">{row.payload.key}</span>}
          <time dateTime={row.updated_at}>{formatWhen(row.updated_at)}</time>
        </span>
      </div>
      {!row.read && (
        <Button variant="ghost" size="sm" onClick={onDone}>
          Mark done
        </Button>
      )}
    </li>
  );
}
