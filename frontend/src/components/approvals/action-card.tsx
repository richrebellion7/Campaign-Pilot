/**
 * Card displaying one proposed budget action with evidence and Approve/Reject controls.
 *
 * Purpose : Enables human-in-the-loop review on the `/approvals` page.
 * Props   : action (ActionItem), onApprove, onReject, busy (boolean)
 * Used by : frontend/src/app/approvals/page.tsx
 */

"use client";

import { useState } from "react";
import type { ActionItem } from "@/lib/api/types";

interface ActionCardProps {
  action: ActionItem;
  onApprove: (id: number, note: string) => Promise<void>;
  onReject: (id: number, note: string) => Promise<void>;
  busy: boolean;
}

export function ActionCard({ action, onApprove, onReject, busy }: ActionCardProps) {
  const [note, setNote] = useState("");
  const changePct = action.params?.change_pct;

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Action #{action.id} · {action.action_type}
          </span>
          <h3 className="text-base font-semibold text-slate-900">
            {action.campaign_name ?? `Campaign #${action.campaign_id}`}
            {typeof changePct === "number" && (
              <span className="ml-2 rounded bg-slate-100 px-2 py-0.5 text-xs font-mono">
                {changePct > 0 ? `+${changePct}%` : `${changePct}%`}
              </span>
            )}
          </h3>
        </div>
        <div className="flex gap-2 text-xs font-medium">
          <span className="rounded-full bg-amber-100 px-2.5 py-1 text-amber-800">
            confidence: {action.confidence}
          </span>
          <span className="rounded-full bg-slate-100 px-2.5 py-1 text-slate-700">
            {action.status}
          </span>
        </div>
      </div>

      <p className="mt-3 text-sm text-slate-700">{action.rationale}</p>

      <div className="mt-3 rounded bg-slate-50 p-3 text-xs">
        <div className="font-semibold text-slate-700">Evidence</div>
        <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-600">
          {action.evidence.map((ev, idx) => (
            <li key={idx}>
              {String(ev.metric)}: <strong>{String(ev.value)}</strong> ({String(ev.period)})
              {ev.insight_id ? ` · Insight #${String(ev.insight_id)}` : ""}
            </li>
          ))}
        </ul>
      </div>

      {action.status === "pending" ? (
        <div className="mt-4 flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Optional reviewer note (saved to memory on reject)..."
            className="flex-1 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => onApprove(action.id, note)}
            className="rounded-md bg-emerald-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
          >
            Approve &amp; Apply
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onReject(action.id, note)}
            className="rounded-md bg-rose-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-rose-700 disabled:opacity-50"
          >
            Reject
          </button>
        </div>
      ) : (
        action.decision_note && (
          <p className="mt-3 text-xs text-slate-500">Reviewer note: {action.decision_note}</p>
        )
      )}
    </div>
  );
}
