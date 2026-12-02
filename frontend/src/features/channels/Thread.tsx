import { useEffect, useRef } from "react";
import { Button } from "../../components/Button";
import { Drawer } from "../../components/Drawer";
import { threadMessages, usePostMessage, useThread, type Member, type Message } from "./api";
import { Composer } from "./Composer";
import { MessageItem } from "./MessageItem";

export interface ThreadProps {
  root: Message | null;
  members: Member[];
  canPost: boolean;
  readOnly: boolean; // archived channel
  /** A message the link pointed at (``?message=``): loaded, scrolled to and marked. */
  highlightId?: string | null;
  onClose: () => void;
}

/** A thread in the side drawer (US-29): the first message, its replies a page at a time, and a
 *  reply box. */
export function Thread({ root, members, canPost, readOnly, highlightId = null, onClose }: ThreadProps) {
  const thread = useThread(root?.id ?? null);
  const reply = usePostMessage(root?.channel_id ?? "", root?.id ?? null);
  const loaded = threadMessages(thread.data?.pages);
  const items = loaded.length ? loaded : root ? [root] : [];
  const found = highlightId !== null && items.some((message) => message.id === highlightId);
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = thread;

  // A linked reply may sit on a later page: keep reading until it is there (review B15).
  useEffect(() => {
    if (highlightId && !found && hasNextPage && !isFetchingNextPage) void fetchNextPage();
  }, [highlightId, found, hasNextPage, isFetchingNextPage, fetchNextPage]);

  const target = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (found) target.current?.scrollIntoView?.({ block: "center" });
  }, [found]);

  return (
    <Drawer open={root !== null} title="Thread" onClose={onClose}>
      {thread.isError && <p role="alert">The thread could not be loaded.</p>}
      <div className="thread" role="log" aria-label="Thread messages">
        {items.map((message) =>
          message.id === highlightId ? (
            <div key={message.id} ref={target} className="message-target" aria-current="true">
              <MessageItem message={message} members={members} canPost={canPost} />
            </div>
          ) : (
            <MessageItem key={message.id} message={message} members={members} canPost={canPost} />
          ),
        )}
      </div>
      {hasNextPage && (
        <Button size="sm" variant="ghost" loading={isFetchingNextPage} onClick={() => void fetchNextPage()}>
          Load more replies
        </Button>
      )}
      {canPost && !readOnly && root && !root.deleted && (
        <Composer label="Reply in thread" members={members} onSend={(body) => reply.mutateAsync(body)} />
      )}
    </Drawer>
  );
}
