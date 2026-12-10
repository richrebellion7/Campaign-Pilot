/**
 * Weekly client reports page at `/reports`.
 *
 * Purpose : Lists generated reports, renders full Markdown details, and triggers manual runs.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

import { useCallback, useEffect, useState } from "react";
import { ReportViewer } from "@/components/reports/report-viewer";
import { generateReports, listReports } from "@/lib/api/client";
import type { ReportItem } from "@/lib/api/types";

export default function ReportsPage() {
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [selected, setSelected] = useState<ReportItem | null>(null);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const items = await listReports();
      setReports(items);
      setSelected((prev) => prev ?? items[0] ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reports.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleGenerateNow() {
    setGenerating(true);
    setError(null);
    try {
      await generateReports();
      const items = await listReports();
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
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Weekly Reports</h1>
          <p className="text-sm text-slate-600">
            Idempotent weekly summaries delivered to Slack or local outbox.
          </p>
        </div>
        <button
          type="button"
          disabled={generating}
          onClick={handleGenerateNow}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {generating ? "Generating..." : "Generate now"}
        </button>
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
