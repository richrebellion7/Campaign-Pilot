/**
 * Shared TypeScript contracts matching the FastAPI backend schemas.
 *
 * Purpose : Provides strict types for API responses, SSE events, and UI state.
 * Props   : N/A (type definitions)
 * Used by : src/lib/api/client.ts and all Next.js App Router pages
 */

export interface ClientSummary {
  id: number;
  name: string;
  industry: string;
}

export interface CampaignSummary {
  campaign_id: number;
  client_id: number;
  client_name: string;
  channel: string;
  campaign_name: string;
  objective: string;
  daily_budget: number;
  status: string;
  notes: string;
}

export interface MetricRow {
  period: string;
  impressions: number;
  clicks: number;
  spend: number;
  conversions: number;
  revenue: number;
  ctr: number | null;
  cpc: number | null;
  conversion_rate: number | null;
  cpa: number | null;
  roas: number | null;
}

export interface AgentAnswer {
  answer_text: string;
  key_figures: Record<string, number>;
  referenced_campaign_ids: number[];
  caveats: string[];
  proposed_action_ids: number[];
}

export interface TraceEvent {
  type: "run_started" | "tool_call" | "tool_result" | "final_answer" | "error" | "run_finished";
  tool?: string;
  args?: Record<string, unknown>;
  result_preview?: string;
  message?: string;
}

export interface FinalAnswerPayload {
  run_id: number;
  intent: string;
  status: string;
  answer: AgentAnswer;
  prompt_tokens: number;
  completion_tokens: number;
  est_cost_usd: number;
  latency_ms: number;
}

export interface ActionItem {
  id: number;
  run_id: number | null;
  campaign_id: number;
  campaign_name: string | null;
  action_type: string;
  params: Record<string, unknown>;
  rationale: string;
  evidence: Array<Record<string, unknown>>;
  confidence: string;
  status: string;
  decided_at: string | null;
  decision_note: string | null;
  applied_at: string | null;
  created_at: string;
}

export interface ReportItem {
  id: number;
  client_id: number;
  client_name: string | null;
  period_start: string;
  period_end: string;
  markdown_body: string;
  delivered_via: string;
  created_at: string;
}

export interface BackendSettings {
  llm_provider: "groq" | "ollama";
  active_model: string;
  groq_model: string;
  ollama_model: string;
  ollama_base_url: string;
  agent_max_steps: number;
  agent_timeout_seconds: number;
  max_budget_change_pct: number;
  report_cron: string;
  timezone: string;
}

export interface CsvUploadResult {
  client_id: number;
  rows_processed: number;
  rows_upserted: number;
  campaigns_created: string[];
  errors: Array<{ row_number: number; error: string }>;
}

export interface HealthStatus {
  status: "ok" | "degraded";
  database: boolean;
  database_detail: string;
  llm_provider: string;
  llm_reachable: boolean;
  llm_detail: string;
}
