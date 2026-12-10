/**
 * Human-in-the-loop approvals queue page at `/approvals`.
 *
 * Purpose : Lists pending, applied, and rejected budget proposals with Approve/Reject controls.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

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
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Action Approvals</h1>
          <p className="text-sm text-slate-600">
            Agents propose bounded changes; only human approval applies them.
          </p>
        </div>

        <div className="flex gap-1 rounded-md border border-slate-200 bg-white p-1">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab || "all"}
              type="button"
              onClick={() => setStatusFilter(tab)}
              className={`rounded px-3 py-1 text-xs font-medium capitalize ${
                statusFilter === tab ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {tab || "all"}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {actions.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
          No actions found for this filter.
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
