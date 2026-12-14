/**
 * Typed HTTP + Server-Sent Events (SSE) client for the CampaignPilot FastAPI backend.
 *
 * Purpose : Centralizes all backend API calls so UI components contain zero fetch boilerplate.
 * Props   : N/A (client module)
 * Used by : /chat, /approvals, /reports, /campaigns, /settings pages
 */

import type {
  ActionItem,
  BackendSettings,
  CampaignSummary,
  ClientSummary,
  CsvUploadResult,
  FinalAnswerPayload,
  HealthStatus,
  MetricRow,
  ReportItem,
  TraceEvent,
} from "./types";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001").replace(/\/+$/, "");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    const msg = body?.error?.message ?? `Request failed (${resp.status})`;
    throw new Error(msg);
  }
  return (await resp.json()) as T;
}

export function getHealth(): Promise<HealthStatus> {
  return requestJson<HealthStatus>("/api/health");
}

export function listClients(): Promise<ClientSummary[]> {
  return requestJson<ClientSummary[]>("/api/clients");
}

export function listCampaigns(clientId?: number): Promise<CampaignSummary[]> {
  const query = clientId !== undefined ? `?client_id=${clientId}` : "";
  return requestJson<CampaignSummary[]>(`/api/campaigns${query}`);
}

export function getCampaignMetrics(campaignId: number): Promise<MetricRow[]> {
  return requestJson<MetricRow[]>(`/api/campaigns/${campaignId}/metrics?granularity=day`);
}

export function listActions(status?: string): Promise<ActionItem[]> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return requestJson<ActionItem[]>(`/api/actions${query}`);
}

export function approveAction(actionId: number, note?: string): Promise<ActionItem> {
  return requestJson<ActionItem>(`/api/actions/${actionId}/approve`, {
    method: "POST",
    body: JSON.stringify({ note: note || null }),
  });
}

export function rejectAction(actionId: number, note?: string): Promise<ActionItem> {
  return requestJson<ActionItem>(`/api/actions/${actionId}/reject`, {
    method: "POST",
    body: JSON.stringify({ note: note || null }),
  });
}

export function listReports(clientId?: number): Promise<ReportItem[]> {
  const query = clientId !== undefined ? `?client_id=${clientId}` : "";
  return requestJson<ReportItem[]>(`/api/reports${query}`);
}

export function generateReports(
  clientId?: number,
  weekStart?: string,
  force = true
): Promise<{ results: unknown[] }> {
  return requestJson<{ results: unknown[] }>("/api/reports/generate", {
    method: "POST",
    body: JSON.stringify({
      client_id: clientId ?? null,
      week_start: weekStart || null,
      force,
    }),
  });
}

export function getSettings(): Promise<BackendSettings> {
  return requestJson<BackendSettings>("/api/settings");
}

export function switchLlmProvider(
  provider: "groq" | "ollama",
  model?: string
): Promise<BackendSettings> {
  return requestJson<BackendSettings>("/api/settings/llm-provider", {
    method: "PUT",
    body: JSON.stringify({ provider, model: model || null }),
  });
}

export async function uploadCsv(clientId: number, file: File): Promise<CsvUploadResult> {
  const form = new FormData();
  form.append("client_id", String(clientId));
  form.append("file", file);
  const resp = await fetch(`${API_BASE}/api/data/upload`, {
    method: "POST",
    body: form,
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body?.error?.message ?? `Upload failed (${resp.status})`);
  }
  return (await resp.json()) as CsvUploadResult;
}

export async function streamChat(
  question: string,
  clientId: number | null,
  onEvent: (event: TraceEvent) => void,
  onFinalAnswer: (payload: FinalAnswerPayload) => void
): Promise<void> {
  const resp = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, client_id: clientId }),
  });
  if (!resp.ok || !resp.body) {
    throw new Error(`Chat request failed (${resp.status})`);
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let currentEvent = "message";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      if (line.startsWith("event:")) {
        currentEvent = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        const raw = line.slice(5).trim();
        if (!raw) continue;
        const parsed = JSON.parse(raw) as Record<string, unknown>;
        if (currentEvent === "final_answer") {
          onFinalAnswer(parsed as unknown as FinalAnswerPayload);
        } else {
          onEvent({
            type: currentEvent as TraceEvent["type"],
            ...(parsed as Omit<TraceEvent, "type">),
          });
        }
      }
    }
  }
}
