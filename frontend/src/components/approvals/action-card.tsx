/**
 * Card displaying one proposed budget action with evidence and Approve/Reject controls.
 *
 * Purpose : Enables human-in-the-loop review on the `/approvals` page.
 * Props   : action (ActionItem), onApprove, onReject, busy (boolean)
 * Used by : frontend/src/app/approvals/page.tsx
 */

"use client";

import {
  ArrowLeftRight,
  Check,
  PauseCircle,
  TrendingDown,
  TrendingUp,
  X,
} from "lucide-react";
import { useState } from "react";
import type { ActionItem } from "@/lib/api/types";

interface ActionCardProps {
  action: ActionItem;
  onApprove: (id: number, note: string) => Promise<void>;
  onReject: (id: number, note: string) => Promise<void>;
  busy: boolean;
}

const ACTION_ICONS: Record<string, typeof TrendingUp> = {
  increase_budget: TrendingUp,
  decrease_budget: TrendingDown,
  pause_campaign: PauseCircle,
  shift_budget: ArrowLeftRight,
};

export function ActionCard({ action, onApprove, onReject, busy }: ActionCardProps) {
  const [note, setNote] = useState("");
  const changePct = action.params?.change_pct;
  const Icon = ACTION_ICONS[action.action_type] ?? TrendingUp;

  const statusTone =
    action.status === "applied"
      ? "border-l-emerald-500"
      : action.status === "rejected"
        ? "border-l-rose-500"
        : "border-l-amber-500";

  const statusBadge =
    action.status === "applied"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : action.status === "rejected"
        ? "bg-rose-50 text-rose-700 border-rose-200"
        : "bg-amber-50 text-amber-800 border-amber-200";

  return (
    <div
      className={`rounded-2xl border border-slate-200/80 border-l-4 ${statusTone} bg-white p-5 shadow-sm transition hover:shadow-md`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-700">
            <Icon className="h-5 w-5" />
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <span>Action #{action.id}</span>
              <span>·</span>
              <span>{action.action_type.replace("_", " ")}</span>
            </div>
            <h3 className="mt-0.5 text-lg font-bold text-slate-900">
              {action.campaign_name ?? `Campaign #${action.campaign_id}`}
              {typeof changePct === "number" && (
                <span
                  className={`ml-2.5 rounded-lg px-2 py-0.5 font-mono text-xs font-semibold ${
                    changePct > 0
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-rose-50 text-rose-700"
                  }`}
                >
                  {changePct > 0 ? `+${changePct}%` : `${changePct}%`}
                </span>
              )}
            </h3>
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs font-semibold">
          <span className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-slate-600">
            confidence: {action.confidence}
          </span>
          <span className={`rounded-full border px-3 py-1 capitalize ${statusBadge}`}>
            {action.status}
          </span>
        </div>
      </div>

      <p className="mt-3 text-sm leading-relaxed text-slate-700">{action.rationale}</p>

      <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {action.evidence.map((ev, idx) => (
          <div
            key={idx}
            className="rounded-xl border border-slate-200/70 bg-slate-50/80 px-3 py-2 text-xs"
          >
            <div className="font-mono text-[11px] uppercase text-slate-500">{String(ev.metric)}</div>
            <div className="mt-0.5 font-mono text-sm font-bold text-slate-900">
              {String(ev.value)}
            </div>
            <div className="text-[11px] text-slate-500">
              Period: {String(ev.period)}
              {ev.insight_id ? ` · Insight #${String(ev.insight_id)}` : ""}
            </div>
          </div>
        ))}
      </div>

      {action.status === "pending" ? (
        <div className="mt-4 flex flex-col gap-2.5 border-t border-slate-100 pt-4 sm:flex-row">
          <input
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Optional reviewer note (saved to FAISS memory on reject)..."
            className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm focus:border-indigo-500 focus:bg-white focus:outline-none"
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => onApprove(action.id, note)}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:opacity-50"
          >
            <Check className="h-4 w-4" /> Approve &amp; Apply
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onReject(action.id, note)}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-rose-700 disabled:opacity-50"
          >
            <X className="h-4 w-4" /> Reject
          </button>
        </div>
      ) : (
        action.decision_note && (
          <div className="mt-3 rounded-xl bg-slate-50 px-3.5 py-2 text-xs text-slate-600">
            <strong>Reviewer note:</strong> {action.decision_note}
          </div>
        )
      )}
    </div>
  );
}
