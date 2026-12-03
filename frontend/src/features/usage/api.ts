import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../../api/client";
import type { UUID } from "../../api/types";

// AI usage (NFR-28, US-31): calls used and left this month. Tokens are estimates.
export interface Usage {
  project_id: UUID;
  project_name: string;
  limit: number;
  used: number;
  remaining: number;
  blocked: number;
  input_tokens: number;
  output_tokens: number;
  exhausted: boolean;
  low: boolean;
  resets_at: string;
}

export interface WorkspaceUsage {
  limit: number;
  used: number;
  remaining: number;
  input_tokens: number;
  output_tokens: number;
  exhausted: boolean;
  projects: Usage[];
}

export interface UsageCall {
  id: UUID;
  at: string;
  model: string;
  status: "ok" | "failed" | "blocked";
  input_tokens: number;
  output_tokens: number;
}

const REFRESH_MS = 60_000;

export function useProjectUsage(projectId: string) {
  return useQuery({
    queryKey: ["llm-usage", projectId],
    queryFn: () => apiFetch<Usage>(`/projects/${projectId}/llm-usage`),
    enabled: Boolean(projectId),
    refetchInterval: REFRESH_MS,
  });
}

export function useWorkspaceUsage(workspaceId: string | undefined) {
  return useQuery({
    queryKey: ["llm-usage", "workspace", workspaceId],
    queryFn: () => apiFetch<WorkspaceUsage>(`/workspaces/${workspaceId}/llm-usage`),
    enabled: Boolean(workspaceId),
    refetchInterval: REFRESH_MS,
  });
}

export function useUsageLog(projectId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["llm-usage", projectId, "log"],
    queryFn: () => apiFetch<UsageCall[]>(`/projects/${projectId}/llm-usage/log`),
    enabled: Boolean(projectId) && enabled,
  });
}
