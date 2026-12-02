// Channels and messages (Pranshu — US-28, US-29; API by Madhav and Dhavni, contract in
// docs/contracts/channels.md and docs/contracts/realtime.md).
//
// Query keys: ["channels", projectId] (sidebar, with unread counts), ["messages", channelId]
// (infinite, newest page first), ["thread", rootId] (infinite: root + a page of replies each),
// ["message", id] (one message, for links into a channel), ["members", workspaceId] (mention picker;
// the same key as the Members tab, so they share one cache entry).

import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
  type QueryClient,
} from "@tanstack/react-query";
import { apiFetch } from "../../api/client";
import type { RoleRef, UUID } from "../../api/types";

export interface Channel {
  id: UUID;
  project_id: UUID;
  name: string;
  topic: string | null;
  is_private: boolean;
  is_default: boolean;
  archived_at: string | null;
  created_by: UUID | null;
  created_at: string;
  unread_count: number;
  last_message_at: string | null;
}

export type MessageKind = "chat" | "requirement_post" | "change_request" | "analysis_card" | "system";

export interface Message {
  id: UUID;
  channel_id: UUID;
  parent_id: UUID | null;
  kind: MessageKind;
  body: string;
  /** null: a system message written by the app (a result card, US-31). */
  author: { id: UUID; full_name: string; is_member: boolean } | null;
  /** A card's ids (run_id, requirement_id…); details are read over REST. */
  payload?: Record<string, unknown> | null;
  mentions: UUID[];
  created_at: string;
  edited_at: string | null;
  deleted: boolean;
  reply_count: number;
  last_reply_at: string | null;
  cursor: string;
}

export interface MessagePage {
  items: Message[]; // oldest first
  next_cursor: string | null; // older messages
}

export interface Member {
  user: { id: UUID; full_name: string; email: string };
  role: RoleRef;
  stakeholder_group: string | null;
  joined_at: string;
  /** Permissions given or taken away for this person beyond their role. */
  permission_overrides?: number;
}

export interface ChannelInput {
  name: string;
  topic?: string | null;
  is_private: boolean;
  member_ids?: UUID[];
}

export function useChannels(projectId: string | undefined) {
  return useQuery({
    queryKey: ["channels", projectId],
    enabled: Boolean(projectId),
    queryFn: () => apiFetch<Channel[]>(`/projects/${projectId}/channels`),
  });
}

export function useChannel(channelId: string) {
  return useQuery({
    queryKey: ["channel", channelId],
    queryFn: () => apiFetch<Channel>(`/channels/${channelId}`),
  });
}

export function useMembers(workspaceId: string | undefined) {
  return useQuery({
    queryKey: ["members", workspaceId],
    enabled: Boolean(workspaceId),
    queryFn: () => apiFetch<Member[]>(`/workspaces/${workspaceId}/members`),
    staleTime: 60_000,
  });
}

export function useCreateChannel(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: ChannelInput) =>
      apiFetch<Channel>(`/projects/${projectId}/channels`, { method: "POST", json: input }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["channels", projectId] }),
  });
}

export function useArchiveChannel(channelId: string, projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<Channel>(`/channels/${channelId}/archive`, { method: "POST" }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["channel", channelId], updated);
      void queryClient.invalidateQueries({ queryKey: ["channels", projectId] });
    },
  });
}

/** Clears the channel's unread count for the caller (POST /channels/{c}/read). */
export function useMarkRead(channel: Channel | undefined) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<void>(`/channels/${channel?.id}/read`, { method: "POST" }),
    onSuccess: () => {
      if (!channel) return;
      queryClient.setQueryData<Channel[]>(["channels", channel.project_id], (list) =>
        list?.map((item) => (item.id === channel.id ? { ...item, unread_count: 0 } : item)),
      );
    },
  });
}

export function useMessages(channelId: string) {
  return useInfiniteQuery({
    queryKey: ["messages", channelId],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      apiFetch<MessagePage>(`/channels/${channelId}/messages`, {
        query: { before: pageParam, limit: 50 },
        signal,
      }),
    getNextPageParam: (page) => page.next_cursor,
  });
}

/** Replies per thread page; the server's maximum. */
export const THREAD_PAGE = 200;

/** A thread, a page of replies at a time (each page repeats the root). The root's reply_count
 *  says whether more pages follow, so a thread longer than a page can be read to the end
 *  (review B14). */
export function useThread(rootId: string | null) {
  return useInfiniteQuery({
    queryKey: ["thread", rootId],
    enabled: Boolean(rootId),
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      apiFetch<Message[]>(
        `/messages/${rootId}/thread${pageParam ? `?after=${encodeURIComponent(pageParam)}` : ""}`,
      ),
    getNextPageParam: (page) => (page.length - 1 === THREAD_PAGE ? page[page.length - 1].cursor : undefined),
  });
}

/** The thread's messages once: the root, then every loaded reply in order. */
export function threadMessages(pages: Message[][] | undefined): Message[] {
  const seen = new Set<UUID>();
  return (pages ?? []).flat().filter((message) => !seen.has(message.id) && Boolean(seen.add(message.id)));
}

/** One message, read on its own (access is checked again): how a link to a message or thread
 *  finds its target when it is not in the loaded history (review B15). */
export function useMessage(id: string | null) {
  return useQuery({
    queryKey: ["message", id],
    enabled: Boolean(id),
    queryFn: () => apiFetch<Message>(`/messages/${id}`),
    retry: false,
  });
}

export function usePostMessage(channelId: string, parentId: string | null = null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: string) =>
      apiFetch<Message>(`/channels/${channelId}/messages`, {
        method: "POST",
        json: { body, parent_id: parentId },
      }),
    onSuccess: (message) => upsertMessage(queryClient, message),
  });
}

export function useEditMessage() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: UUID; body: string }) =>
      apiFetch<Message>(`/messages/${id}`, { method: "PATCH", json: { body } }),
    onSuccess: (message) => upsertMessage(queryClient, message),
  });
}

export function useDeleteMessage() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (message: Message) =>
      apiFetch<void>(`/messages/${message.id}`, { method: "DELETE" }).then(() => message),
    onSuccess: (message) =>
      upsertMessage(queryClient, { ...message, body: "", deleted: true, mentions: [] }),
  });
}

/** Put a message into whatever cache shows it: the channel history (top-level messages) or its
 *  thread (replies, and the root itself). Used by mutations and by realtime events alike. */
export function upsertMessage(queryClient: QueryClient, message: Message): void {
  if (message.parent_id === null) {
    queryClient.setQueryData<InfiniteData<MessagePage>>(["messages", message.channel_id], (data) => {
      if (!data) return data;
      const exists = data.pages.some((page) => page.items.some((item) => item.id === message.id));
      const pages = data.pages.map((page, index) => {
        if (exists) {
          return { ...page, items: page.items.map((item) => (item.id === message.id ? message : item)) };
        }
        // pages[0] is the newest page; new messages go at its end
        return index === 0 ? { ...page, items: [...page.items, message] } : page;
      });
      return { ...data, pages };
    });
  } else {
    void queryClient.invalidateQueries({ queryKey: ["messages", message.channel_id] }); // reply counts
  }
  queryClient.setQueryData<Message>(["message", message.id], (current) => (current ? message : current));
  const threadKey = ["thread", message.parent_id ?? message.id];
  const loaded = queryClient.getQueryData<InfiniteData<Message[]>>(threadKey);
  const last = loaded?.pages[loaded.pages.length - 1];
  const known = loaded?.pages.some((page) => page.some((item) => item.id === message.id));
  if (last && !known && last.length - 1 >= THREAD_PAGE) {
    // Replies may be waiting on unloaded pages: appending here would skip them. Re-read instead.
    void queryClient.invalidateQueries({ queryKey: threadKey });
    return;
  }
  queryClient.setQueryData<InfiniteData<Message[]>>(threadKey, (thread) => {
    if (!thread) return thread;
    const exists = thread.pages.some((page) => page.some((item) => item.id === message.id));
    const pages = thread.pages.map((page, index) => {
      if (exists) return page.map((item) => (item.id === message.id ? message : item));
      // A new reply follows the last loaded page.
      return index === thread.pages.length - 1 ? [...page, message] : page;
    });
    return { ...thread, pages };
  });
}
