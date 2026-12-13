/**
 * Weekly client reports page at `/reports`.
 *
 * Purpose : Lists generated reports, renders formatted details, and triggers refreshed or
 *           custom-week report generation.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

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
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Weekly Reports</h1>
          <p className="text-sm text-slate-600">
            Generate or refresh weekly summaries (leave week empty for latest 7 days, or pick a Q1
            2026 week like 2026-03-23 for uploaded CSV data).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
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
            className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
          />

          <button
            type="button"
            disabled={generating}
            onClick={handleGenerateNow}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {generating ? "Generating..." : "Generate now"}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="grid gap-5 md:grid-cols-3">
        <div className="space-y-2">
          {reports.map((rep) => (
            <button
              key={rep.id}
              type="button"
              onClick={() => setSelected(rep)}
              className={`w-full rounded-lg border p-3 text-left transition ${
                selected?.id === rep.id
                  ? "border-slate-900 bg-slate-900 text-white"
                  : "border-slate-200 bg-white text-slate-800 hover:bg-slate-50"
              }`}
            >
              <div className="text-sm font-semibold">
                {rep.client_name ?? `Client #${rep.client_id}`}
              </div>
              <div className="text-xs opacity-80">
                {rep.period_start} .. {rep.period_end}
              </div>
            </button>
          ))}
        </div>

        <div className="md:col-span-2">
          <ReportViewer report={selected} />
        </div>
      </div>
    </div>
  );
}
