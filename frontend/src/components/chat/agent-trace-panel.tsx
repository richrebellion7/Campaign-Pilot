/**
 * Collapsible panel displaying live MCP tool calls, results, tokens, cost, and latency.
 *
 * Purpose : Shows learners and analysts exactly what tools the agent ran during a chat turn.
 * Props   : events (TraceEvent[]), telemetry (FinalAnswerPayload | null)
 * Used by : frontend/src/app/chat/page.tsx
 */

"use client";

import { useState } from "react";
import type { FinalAnswerPayload, TraceEvent } from "@/lib/api/types";

interface AgentTracePanelProps {
  events: TraceEvent[];
  telemetry: FinalAnswerPayload | null;
}

export function AgentTracePanel({ events, telemetry }: AgentTracePanelProps) {
  const [open, setOpen] = useState(true);
  const toolEvents = events.filter((e) => e.type === "tool_call" || e.type === "tool_result");

  return (
    <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between px-4 py-2.5 text-left text-sm font-semibold text-slate-700"
      >
        <span>Agent Trace ({toolEvents.length} events)</span>
        <span className="text-xs text-slate-500">{open ? "Hide" : "Show"}</span>
      </button>

      {open && (
        <div className="space-y-2 border-t border-slate-200 px-4 py-3 text-xs">
          {telemetry && (
            <div className="flex flex-wrap gap-4 rounded bg-white px-3 py-2 text-slate-600 shadow-sm">
              <span>Intent: <strong>{telemetry.intent}</strong></span>
              <span>Tokens: {telemetry.prompt_tokens} in / {telemetry.completion_tokens} out</span>
              <span>Cost: ${telemetry.est_cost_usd.toFixed(6)}</span>
              <span>Latency: {telemetry.latency_ms} ms</span>
            </div>
          )}

          {events.length === 0 ? (
            <p className="text-slate-500">No tool calls recorded yet.</p>
          ) : (
            events.map((evt, idx) => (
              <div key={idx} className="rounded border border-slate-200 bg-white p-2.5">
                <div className="font-mono font-semibold text-slate-800">
                  [{evt.type}] {evt.tool ?? ""}
                </div>
                {evt.args && (
                  <pre className="mt-1 overflow-x-auto text-slate-600">
                    {JSON.stringify(evt.args, null, 2)}
                  </pre>
                )}
                {evt.result_preview && (
                  <pre className="mt-1 overflow-x-auto text-emerald-700">{evt.result_preview}</pre>
                )}
                {evt.message && <p className="mt-1 text-red-600">{evt.message}</p>}
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
