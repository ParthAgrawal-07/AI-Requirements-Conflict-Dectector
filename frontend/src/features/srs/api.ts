// The updated SRS (Pranshu — US-61 UI; API by Bansil: /projects/{p}/srs…, /srs/{id}…).
// Keys: ["srs-list", projectId], ["srs", id], ["srs-readiness", projectId, baselineId],
// ["srs-compare", a, b]. srs.* events invalidate the first two (app/socket.ts).

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../api/client";
import type { UUID } from "../../api/types";

export interface ReadinessCheck {
  key: "open_questions" | "high_findings" | "open_change_requests" | "open_issues";
  label: string;
  ok: boolean;
  count: number;
  links: { type: "finding" | "change_request" | "issue"; id: UUID; key: string }[];
}

export interface Readiness {
  baseline_id: UUID | null;
  baseline_revision: number;
  requirements: number;
  ready: boolean;
  checks: ReadinessCheck[];
}

export interface SrsSection {
  key: string;
  order: number;
  title: string;
  kind: "narrative" | "requirements" | "appendix";
  body: string;
  source: "llm" | "template" | "system" | "edited";
  status: "pending" | "generating" | "accepted";
  ai_pending: boolean;
  locked: boolean;
  regenerations: number;
  instruction: string | null;
  note: string | null;
  llm_model: string | null;
  accepted_by: UUID | null;
  accepted_at: string | null;
}

export interface FidelityFailure {
  code: "missing" | "duplicated" | "not_baseline" | "normative";
  message: string;
  section_key: string | null;
  label: string | null;
}

export interface Fidelity {
  passed: boolean;
  checked_at: string;
  requirements_checked: number;
  failures: FidelityFailure[];
  excluded?: Record<string, number>;
}

export interface Srs {
  id: UUID;
  project_id: UUID;
  baseline_id: UUID | null;
  baseline_revision: number;
  version_label: string | null;
  status: "generating" | "draft" | "published" | "discarded";
  requirements: number;
  sections_total: number;
  sections_accepted: number;
  override_reason: string | null;
  fidelity: Fidelity | null;
  llm_calls: number;
  created_by: UUID | null;
  created_at: string;
  published_by: UUID | null;
  published_by_name: string | null;
  published_at: string | null;
}

export interface SrsDetail extends Srs {
  readiness: ReadinessCheck[];
  sections: SrsSection[];
}

export interface SrsComparison {
  base: Srs;
  target: Srs;
  sections: { key: string; title: string; change: "added" | "removed" | "changed" | "unchanged"; before: string | null; after: string | null }[];
  requirements: {
    added: { label: string | null; body: string }[];
    removed: { label: string | null; body: string }[];
    changed: { label: string | null; from_version: number; to_version: number; before: string; after: string }[];
  };
}

export interface OpenItemsCounts {
  counts: Record<string, number>;
  baseline_revision: number;
  baseline_label: string | null;
}

export function useReadiness(projectId: string, baselineId: string | null) {
  return useQuery({
    queryKey: ["srs-readiness", projectId, baselineId],
    queryFn: () =>
      apiFetch<Readiness>(`/projects/${projectId}/srs/readiness`, { query: { baseline_id: baselineId ?? undefined } }),
  });
}

export function useSrsList(projectId: string) {
  return useQuery({
    queryKey: ["srs-list", projectId],
    queryFn: () => apiFetch<Srs[]>(`/projects/${projectId}/srs`),
  });
}

export function useSrs(id: string | null) {
  return useQuery({
    queryKey: ["srs", id],
    enabled: Boolean(id),
    queryFn: () => apiFetch<SrsDetail>(`/srs/${id}`),
    // While sections are being written, re-check now and then even without the socket.
    refetchInterval: (query) => (query.state.data?.status === "generating" ? 4000 : false),
  });
}

export function useCreateSrs(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { baseline_id?: string | null; override_reason?: string }) =>
      apiFetch<SrsDetail>(`/projects/${projectId}/srs`, {
        method: "POST",
        json: { baseline_id: input.baseline_id ?? null, override_reason: input.override_reason },
      }),
    onSuccess: (created) => {
      queryClient.setQueryData(["srs", created.id], created);
      void queryClient.invalidateQueries({ queryKey: ["srs-list", projectId] });
    },
  });
}

export function useReviewSection(srsId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { key: string; action: "accept" | "edit" | "regenerate"; body?: string; instruction?: string }) =>
      apiFetch<SrsDetail>(`/srs/${srsId}/sections/${input.key}`, {
        method: "PATCH",
        json: { action: input.action, body: input.body, instruction: input.instruction },
      }),
    onSuccess: (detail) => queryClient.setQueryData(["srs", srsId], detail),
  });
}

export function useFidelity(srsId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<Fidelity>(`/srs/${srsId}/fidelity`, { method: "POST" }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["srs", srsId] }),
  });
}

export function usePublish(srsId: string, projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<SrsDetail>(`/srs/${srsId}/publish`, { method: "POST" }),
    onSuccess: (detail) => {
      queryClient.setQueryData(["srs", srsId], detail);
      void queryClient.invalidateQueries({ queryKey: ["srs-list", projectId] });
    },
  });
}

export function useDiscard(srsId: string, projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<Srs>(`/srs/${srsId}/discard`, { method: "POST" }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["srs-list", projectId] }),
  });
}

export function useSrsCompare(a: string | null, b: string | null) {
  return useQuery({
    queryKey: ["srs-compare", a, b],
    enabled: Boolean(a && b && a !== b),
    staleTime: Infinity, // published versions never change
    queryFn: () => apiFetch<SrsComparison>(`/srs/${a}/compare/${b}`),
  });
}

export function useOpenItemsCounts(path: string) {
  return useQuery({
    queryKey: ["open-items", path],
    queryFn: () => apiFetch<OpenItemsCounts>(path, { query: { format: "json" } }),
  });
}
