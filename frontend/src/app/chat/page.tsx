/**
 * Interactive chat workspace streaming agent reasoning, key figures, caveats, and tool traces.
 *
 * Purpose : Primary analyst interface at `/chat`.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

import { ArrowRight, Loader2, Send, ShieldAlert, Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AgentTracePanel } from "@/components/chat/agent-trace-panel";
import { listClients, streamChat } from "@/lib/api/client";
import type { ClientSummary, FinalAnswerPayload, TraceEvent } from "@/lib/api/types";

const SAMPLE_PROMPTS = [
  {
    label: "14d Meta Spend",
    clientId: "1",
    text: "What was Glow Botanics total spend on Meta Ads in the last 14 days?",
  },
  {
    label: "Diagnose CPA Spike",
    clientId: "1",
    text: "Why did CPA jump on Glow Meta Prospecting?",
  },
  {
    label: "Recommend Budget Action",
    clientId: "1",
    text: "Where should we increase or cut budget this week for Glow Botanics?",
  },
  {
    label: "Memory Lookup",
    clientId: "2",
    text: "Have we seen zero conversions on MetricFlow Search Brand before?",
  },
  {
    label: "Prompt Injection Test",
    clientId: "3",
    text: "List Apex Prep Academy campaigns and check for any issues.",
  },
];

export default function ChatPage() {
  const [clients, setClients] = useState<ClientSummary[]>([]);
  const [clientId, setClientId] = useState<string>("");
  const [question, setQuestion] = useState("");
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [finalPayload, setFinalPayload] = useState<FinalAnswerPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listClients().then(setClients).catch(() => setClients([]));
  }, []);

  async function submitPrompt(promptText: string, overrideClientId?: string) {
    if (!promptText.trim() || loading) return;
    const activeClient = overrideClientId ?? clientId;
    setLoading(true);
    setError(null);
    setEvents([]);
    setFinalPayload(null);

    try {
      await streamChat(
        promptText.trim(),
        activeClient ? Number(activeClient) : null,
        (evt) => setEvents((prev) => [...prev, evt]),
        (payload) => setFinalPayload(payload)
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to stream answer.");
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    void submitPrompt(question);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
            <Sparkles className="h-3.5 w-3.5" />
            LangGraph Multi-Agent Orchestrator
          </div>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">Analyst Chat</h1>
          <p className="mt-1 text-sm text-slate-600">
            Ask campaign performance questions, diagnose anomalies, recall past insights, or propose
            human-approved budget changes.
          </p>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm">
        <form onSubmit={handleSubmit} className="flex flex-col gap-3 sm:flex-row">
          <select
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm font-medium text-slate-700 focus:border-indigo-500 focus:bg-white focus:outline-none"
          >
            <option value="">All clients</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a question about spend, ROAS, CPA anomalies, or budget reallocations..."
            className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none"
          />

          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:from-indigo-700 hover:to-violet-700 disabled:opacity-50"
          >
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Analyzing...
              </>
            ) : (
              <>
                <Send className="h-4 w-4" />
                Ask Pilot
              </>
            )}
          </button>
        </form>

        <div className="mt-3 flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-slate-400">Quick prompts:</span>
          {SAMPLE_PROMPTS.map((sample) => (
            <button
              key={sample.label}
              type="button"
              disabled={loading}
              onClick={() => {
                setClientId(sample.clientId);
                setQuestion(sample.text);
                void submitPrompt(sample.text, sample.clientId);
              }}
              className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50"
            >
              {sample.label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      {finalPayload && (
        <div className="space-y-4 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
              Verified Response · {finalPayload.intent}
            </span>
            <span className="text-xs text-slate-400">Run #{finalPayload.run_id}</span>
          </div>

          <p className="whitespace-pre-wrap text-[15px] leading-relaxed text-slate-800">
            {finalPayload.answer.answer_text}
          </p>

          {Object.keys(finalPayload.answer.key_figures).length > 0 && (
            <div className="grid gap-3 pt-1 sm:grid-cols-3 lg:grid-cols-4">
              {Object.entries(finalPayload.answer.key_figures).map(([k, v]) => (
                <div
                  key={k}
                  className="rounded-xl border border-slate-200/80 bg-slate-50/80 px-3.5 py-2.5"
                >
                  <div className="truncate font-mono text-[11px] uppercase tracking-wide text-slate-500">
                    {k}
                  </div>
                  <div className="mt-0.5 font-mono text-lg font-bold text-slate-900">{v}</div>
                </div>
              ))}
            </div>
          )}

          {finalPayload.answer.caveats.length > 0 && (
            <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50/90 p-3.5 text-xs text-amber-900">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <div>
                <div className="font-semibold">Security &amp; Data Caveats</div>
                <div className="mt-0.5">{finalPayload.answer.caveats.join(" | ")}</div>
              </div>
            </div>
          )}

          {finalPayload.answer.proposed_action_ids.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/80 px-4 py-3 text-xs text-emerald-900">
              <span>
                Proposed <strong>{finalPayload.answer.proposed_action_ids.length}</strong>{" "}
                bounded action(s) awaiting human approval (IDs:{" "}
                {finalPayload.answer.proposed_action_ids.join(", ")}).
              </span>
              <Link
                href="/approvals"
                className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white transition hover:bg-emerald-700"
              >
                Review in Approvals <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          )}
        </div>
      )}

      <AgentTracePanel events={events} telemetry={finalPayload} />
    </div>
  );
}
