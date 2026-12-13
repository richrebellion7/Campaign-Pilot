/**
 * Weekly client reports page at `/reports`.
 *
 * Purpose : Lists generated reports, renders formatted details, and triggers refreshed or
 *           custom-week report generation.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

import { FileSpreadsheet, Loader2, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { ReportViewer } from "@/components/reports/report-viewer";
import { generateReports, listClients, listReports } from "@/lib/api/client";
import type { ClientSummary, ReportItem } from "@/lib/api/types";

export default function ReportsPage() {
  const [clients, setClients] = useState<ClientSummary[]>([]);
  const [clientId, setClientId] = useState<string>("");
  const [weekStart, setWeekStart] = useState<string>("");
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [selected, setSelected] = useState<ReportItem | null>(null);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const items = await listReports(clientId ? Number(clientId) : undefined);
      setReports(items);
      setSelected((prev) =>
        prev ? (items.find((r) => r.id === prev.id) ?? items[0] ?? null) : (items[0] ?? null)
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reports.");
    }
  }, [clientId]);

  useEffect(() => {
    listClients().then(setClients).catch(() => setClients([]));
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleGenerateNow() {
    setGenerating(true);
    setError(null);
    try {
      await generateReports(
        clientId ? Number(clientId) : undefined,
        weekStart || undefined,
        true
      );
      const items = await listReports(clientId ? Number(clientId) : undefined);
      setReports(items);
      setSelected(items[0] ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Report generation failed.");
    } finally {
      setGenerating(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
            <FileSpreadsheet className="h-3.5 w-3.5" />
            APScheduler + Slack / Outbox Delivery
          </div>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">Weekly Reports</h1>
          <p className="mt-1 text-sm text-slate-600">
            Generate or refresh summaries (leave week empty for latest 7 days, or pick a Q1 2026
            week like 2026-03-23 for CSV data).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-slate-200/80 bg-white p-2 shadow-sm">
          <select
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-medium text-slate-700"
          >
            <option value="">All clients</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          <input
            type="date"
            value={weekStart}
            onChange={(e) => setWeekStart(e.target.value)}
            aria-label="Week start date"
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700"
          />

          <button
            type="button"
            disabled={generating}
            onClick={handleGenerateNow}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:from-indigo-700 hover:to-violet-700 disabled:opacity-50"
          >
            {generating ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Generating...
              </>
            ) : (
              <>
                <RefreshCw className="h-4 w-4" />
                Generate now
              </>
            )}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-2.5">
          {reports.map((rep) => {
            const active = selected?.id === rep.id;
            return (
              <button
                key={rep.id}
                type="button"
                onClick={() => setSelected(rep)}
                className={`w-full rounded-2xl border p-4 text-left transition ${
                  active
                    ? "border-indigo-600 bg-gradient-to-r from-indigo-600 to-violet-600 text-white shadow-md"
                    : "border-slate-200/80 bg-white text-slate-800 hover:border-indigo-200 hover:bg-indigo-50/40"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold">
                    {rep.client_name ?? `Client #${rep.client_id}`}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                      active ? "bg-white/20 text-white" : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    #{rep.id}
                  </span>
                </div>
                <div className={`mt-1 text-xs ${active ? "text-indigo-100" : "text-slate-500"}`}>
                  {rep.period_start} → {rep.period_end}
                </div>
              </button>
            );
          })}
        </div>

        <div className="lg:col-span-2">
          <ReportViewer report={selected} />
        </div>
      </div>
    </div>
  );
}
