/**
 * Interactive chat page streaming agent reasoning, citations, caveats, and tool traces.
 *
 * Purpose : Primary analyst interface at `/chat`.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AgentTracePanel } from "@/components/chat/agent-trace-panel";
import { listClients, streamChat } from "@/lib/api/client";
import type { ClientSummary, FinalAnswerPayload, TraceEvent } from "@/lib/api/types";

export default function ChatPage() {
  const [clients, setClients] = useState<ClientSummary[]>([]);
  const [clientId, setClientId] = useState<string>("");
  const [question, setQuestion] = useState("");
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [finalPayload, setFinalPayload] = useState<FinalAnswerPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listClients()
      .then(setClients)
      .catch(() => setClients([]));
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim() || loading) return;
    setLoading(true);
    setError(null);
    setEvents([]);
    setFinalPayload(null);

    try {
      await streamChat(
        question.trim(),
        clientId ? Number(clientId) : null,
        (evt) => setEvents((prev) => [...prev, evt]),
        (payload) => setFinalPayload(payload)
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to stream answer.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Analyst Chat</h1>
        <p className="text-sm text-slate-600">
          Ask performance questions, diagnose anomalies, or request budget proposals.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:flex-row">
        <select
          value={clientId}
          onChange={(e) => setClientId(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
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
          placeholder="e.g. Why did CPA spike on Glow Botanics Meta Ads?"
          className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />

        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="rounded-md bg-slate-900 px-5 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {loading ? "Analyzing..." : "Ask"}
        </button>
      </form>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {finalPayload && (
        <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-900">
            {finalPayload.answer.answer_text}
          </p>

          {Object.keys(finalPayload.answer.key_figures).length > 0 && (
            <div className="mt-4 flex flex-wrap gap-2">
              {Object.entries(finalPayload.answer.key_figures).map(([k, v]) => (
                <span key={k} className="rounded bg-slate-100 px-2.5 py-1 font-mono text-xs text-slate-800">
                  {k}: <strong>{v}</strong>
                </span>
              ))}
            </div>
          )}

          {finalPayload.answer.caveats.length > 0 && (
            <div className="mt-4 rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <strong>Caveats:</strong> {finalPayload.answer.caveats.join(" | ")}
            </div>
          )}

          {finalPayload.answer.proposed_action_ids.length > 0 && (
            <div className="mt-4 text-xs text-emerald-700">
              Created pending actions: {finalPayload.answer.proposed_action_ids.join(", ")} ·{" "}
              <Link href="/approvals" className="font-semibold underline">
                Review in Approvals
              </Link>
            </div>
          )}
        </div>
      )}

      <AgentTracePanel events={events} telemetry={finalPayload} />
    </div>
  );
}
