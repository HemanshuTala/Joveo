import axios from "axios";

import type {
  AnalysisResultResponse,
  AnalysisResumePayload,
  AnalysisStartPayload,
  AnalysisStatusResponse,
  DashboardOverview,
  HealthStatus,
  HistoryItem,
  UserPreferences,
} from "@/types/analysis";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "",
  timeout: 30000,
});

export async function fetchHealth(): Promise<HealthStatus> {
  const { data } = await api.get<HealthStatus>("/api/health");
  return data;
}

export async function fetchOverview(): Promise<DashboardOverview> {
  const { data } = await api.get<DashboardOverview>("/api/analysis/overview");
  return data;
}

export async function fetchHistory(savedOnly = false): Promise<HistoryItem[]> {
  const { data } = await api.get<HistoryItem[]>("/api/analysis/history", {
    params: { saved_only: savedOnly },
  });
  return data;
}

export async function startAnalysis(payload: AnalysisStartPayload): Promise<AnalysisStatusResponse> {
  const { data } = await api.post<AnalysisStatusResponse>("/api/analysis/start", payload);
  return data;
}

export async function resumeAnalysis(
  threadId: string,
  payload: AnalysisResumePayload
): Promise<AnalysisStatusResponse> {
  const { data } = await api.post<AnalysisStatusResponse>(`/api/analysis/${threadId}/resume`, payload);
  return data;
}

export async function fetchAnalysisStatus(threadId: string): Promise<AnalysisStatusResponse> {
  const { data } = await api.get<AnalysisStatusResponse>(`/api/analysis/${threadId}/status`);
  return data;
}

export async function fetchAnalysisResult(threadId: string): Promise<AnalysisResultResponse> {
  const { data } = await api.get<AnalysisResultResponse>(`/api/analysis/${threadId}/result`);
  return data;
}

export async function toggleSaveReport(threadId: string, saved: boolean): Promise<{ is_saved: boolean }> {
  const { data } = await api.post<{ thread_id: string; is_saved: boolean }>(
    `/api/analysis/${threadId}/save`,
    null,
    { params: { saved } }
  );
  return data;
}

export async function deleteAnalysis(threadId: string): Promise<void> {
  await api.delete(`/api/analysis/${threadId}`);
}

export async function fetchPreferences(): Promise<UserPreferences> {
  const { data } = await api.get<UserPreferences>("/api/preferences");
  return data;
}

export async function updatePreferences(prefs: Partial<UserPreferences>): Promise<UserPreferences> {
  const { data } = await api.put<UserPreferences>("/api/preferences", prefs);
  return data;
}

export function getExportUrl(threadId: string, format: "json" | "markdown" | "pdf"): string {
  const base = import.meta.env.VITE_API_BASE_URL || "";
  return `${base}/api/analysis/${threadId}/export/${format}`;
}
