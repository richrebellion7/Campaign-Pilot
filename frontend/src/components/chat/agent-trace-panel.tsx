/**
 * Collapsible timeline panel displaying live MCP tool calls, results, tokens, cost, and latency.
 *
 * Purpose : Shows learners and analysts every step the LangGraph agent executed in real time.
 * Props   : events (TraceEvent[]), telemetry (FinalAnswerPayload | null)
 * Used by : frontend/src/app/chat/page.tsx
 */

"use client";

import {
  Activity,
  ChevronDown,
  ChevronUp,
  Clock,
  Coins,
  Cpu,
  Terminal,
  Wrench,
} from "lucide-react";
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
    <div className="rounded-2xl border border-slate-200/80 bg-white shadow-sm">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between px-5 py-3.5 text-left transition hover:bg-slate-50/70"
      >
        <div className="flex items-center gap-2.5">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
            <Terminal className="h-4 w-4" />
          </span>
          <div>
            <span className="text-sm font-semibold text-slate-900">Agent Execution Trace</span>
            <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
              {toolEvents.length} tool events
            </span>
          </div>
        </div>
        <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-500">
          {open ? (
            <>
              Hide <ChevronUp className="h-4 w-4" />
            </>
          ) : (
            <>
              Show <ChevronDown className="h-4 w-4" />
            </>
          )}
        </span>
      </button>

      {open && (
        <div className="space-y-3 border-t border-slate-100 bg-slate-50/60 p-5 text-xs">
          {telemetry && (
            <div className="grid gap-2 sm:grid-cols-4">
              <div className="flex items-center gap-2 rounded-xl border border-slate-200/80 bg-white px-3 py-2">
                <Activity className="h-4 w-4 text-indigo-500" />
                <div>
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">Intent</div>
                  <div className="font-semibold text-slate-800">{telemetry.intent}</div>
                </div>
              </div>
              <div className="flex items-center gap-2 rounded-xl border border-slate-200/80 bg-white px-3 py-2">
                <Cpu className="h-4 w-4 text-violet-500" />
                <div>
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">Tokens</div>
                  <div className="font-mono font-semibold text-slate-800">
                    {telemetry.prompt_tokens} in / {telemetry.completion_tokens} out
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 rounded-xl border border-slate-200/80 bg-white px-3 py-2">
                <Coins className="h-4 w-4 text-emerald-600" />
                <div>
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">Est. Cost</div>
                  <div className="font-mono font-semibold text-slate-800">
                    ${telemetry.est_cost_usd.toFixed(6)}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 rounded-xl border border-slate-200/80 bg-white px-3 py-2">
                <Clock className="h-4 w-4 text-amber-500" />
                <div>
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">Latency</div>
                  <div className="font-mono font-semibold text-slate-800">
                    {telemetry.latency_ms} ms
                  </div>
                </div>
              </div>
            </div>
          )}

          {events.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 bg-white p-5 text-center text-slate-500">
              Submit a question above to inspect live LangGraph routing and MCP tool calls.
            </div>
          ) : (
            <div className="space-y-2.5">
              {events.map((evt, idx) => {
                const isCall = evt.type === "tool_call";
                const isResult = evt.type === "tool_result";
                const isErr = evt.type === "error";
                return (
                  <div
                    key={idx}
                    className={`rounded-xl border p-3 shadow-xs ${
                      isErr
                        ? "border-rose-200 bg-rose-50"
                        : isCall
                          ? "border-indigo-200/80 bg-white"
                          : "border-slate-200/80 bg-white"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2 font-mono font-semibold text-slate-800">
                        <Wrench
                          className={`h-3.5 w-3.5 ${
                            isCall
                              ? "text-indigo-600"
                              : isResult
                                ? "text-emerald-600"
                                : "text-slate-400"
                          }`}
                        />
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                            isCall
                              ? "bg-indigo-100 text-indigo-700"
                              : isResult
                                ? "bg-emerald-100 text-emerald-700"
                                : isErr
                                  ? "bg-rose-100 text-rose-700"
                                  : "bg-slate-100 text-slate-600"
                          }`}
                        >
                          {evt.type}
                        </span>
                        <span>{evt.tool ?? ""}</span>
                      </div>
                    </div>
                    {evt.args && (
                      <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-900 p-2.5 text-[11px] text-slate-100">
                        {JSON.stringify(evt.args, null, 2)}
                      </pre>
                    )}
                    {evt.result_preview && (
                      <pre className="mt-2 max-h-40 overflow-auto rounded-lg bg-emerald-950/5 p-2.5 text-[11px] text-emerald-800">
                        {evt.result_preview}
                      </pre>
                    )}
                    {evt.message && <p className="mt-1.5 text-rose-700">{evt.message}</p>}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
