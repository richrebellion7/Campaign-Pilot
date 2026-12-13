/**
 * Human-in-the-loop approvals queue page at `/approvals`.
 *
 * Purpose : Lists pending, applied, and rejected budget proposals with Approve/Reject controls.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

import { ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { ActionCard } from "@/components/approvals/action-card";
import { approveAction, listActions, rejectAction } from "@/lib/api/client";
import type { ActionItem } from "@/lib/api/types";

const STATUS_TABS = ["pending", "applied", "rejected", ""] as const;

export default function ApprovalsPage() {
  const [statusFilter, setStatusFilter] = useState<string>("pending");
  const [actions, setActions] = useState<ActionItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const items = await listActions(statusFilter || undefined);
      setActions(items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load actions.");
    }
  }, [statusFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleApprove(id: number, note: string) {
    setBusy(true);
    try {
      await approveAction(id, note);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approve failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReject(id: number, note: string) {
    setBusy(true);
    try {
      await rejectAction(id, note);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reject failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-800">
            <ShieldCheck className="h-3.5 w-3.5" />
            Human-in-the-Loop Gate (±30% Bounded)
          </div>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">Action Approvals</h1>
          <p className="mt-1 text-sm text-slate-600">
            Agents can only propose changes—human approval applies DB mutations and records FAISS
            learnings.
          </p>
        </div>

        <div className="flex gap-1 rounded-xl border border-slate-200 bg-white p-1 shadow-xs">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab || "all"}
              type="button"
              onClick={() => setStatusFilter(tab)}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold capitalize transition ${
                statusFilter === tab
                  ? "bg-slate-900 text-white shadow-xs"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {tab || "all"}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      {actions.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <p className="text-sm font-medium text-slate-700">
            No {statusFilter || ""} actions found.
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Ask the Recommender in Chat (e.g. &quot;Where should we move budget for Glow
            Botanics?&quot;) to create new bounded proposals.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {actions.map((act) => (
            <ActionCard
              key={act.id}
              action={act}
              onApprove={handleApprove}
              onReject={handleReject}
              busy={busy}
            />
          ))}
        </div>
      )}
    </div>
  );
}
