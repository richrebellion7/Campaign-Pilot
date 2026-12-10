/**
 * Detail viewer rendering a generated weekly client Markdown report.
 *
 * Purpose : Displays report metadata, delivery channel, and formatted body.
 * Props   : report (ReportItem | null)
 * Used by : frontend/src/app/reports/page.tsx
 */

import type { ReportItem } from "@/lib/api/types";

interface ReportViewerProps {
  report: ReportItem | null;
}

export function ReportViewer({ report }: ReportViewerProps) {
  if (!report) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
        Select a report from the list or click &quot;Generate now&quot;.
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex items-center justify-between border-b border-slate-200 pb-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">
            {report.client_name ?? `Client #${report.client_id}`}
          </h2>
          <p className="text-xs text-slate-500">
            {report.period_start} to {report.period_end}
          </p>
        </div>
        <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
          Delivered via: {report.delivered_via}
        </span>
      </div>
      <pre className="mt-4 whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-800">
        {report.markdown_body}
      </pre>
    </div>
  );
}
