/**
 * Detail viewer rendering a generated weekly client report as clean formatted UI.
 *
 * Purpose : Parses report Markdown into styled headings, KPI cards, and bullet lists.
 * Props   : report (ReportItem | null)
 * Used by : frontend/src/app/reports/page.tsx
 */

import { Calendar, FileText } from "lucide-react";
import type { ReportItem } from "@/lib/api/types";

interface ReportViewerProps {
  report: ReportItem | null;
}

function renderInlineBold(text: string) {
  const parts = text.split(/(\*\*.*?\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export function ReportViewer({ report }: ReportViewerProps) {
  if (!report) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center text-sm text-slate-500">
        Select a report from the list or click &quot;Generate now&quot;.
      </div>
    );
  }

  const lines = report.markdown_body.split(/\r?\n/);

  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
            <FileText className="h-5 w-5" />
          </span>
          <div>
            <h2 className="text-xl font-bold text-slate-900">
              {report.client_name ?? `Client #${report.client_id}`}
            </h2>
            <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500">
              <Calendar className="h-3.5 w-3.5" />
              {report.period_start} to {report.period_end}
            </p>
          </div>
        </div>
        <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
          Delivered via: {report.delivered_via}
        </span>
      </div>

      <div className="mt-5 space-y-2 text-sm text-slate-700">
        {lines.map((raw, idx) => {
          const line = raw.trim();
          if (!line) return <div key={idx} className="h-1" />;
          if (line.startsWith("# ")) {
            return (
              <h3 key={idx} className="text-base font-bold text-slate-900">
                {line.slice(2)}
              </h3>
            );
          }
          if (line.startsWith("## ")) {
            return (
              <h4
                key={idx}
                className="mt-5 border-b border-slate-100 pb-1.5 text-xs font-bold uppercase tracking-wider text-indigo-700"
              >
                {line.slice(3)}
              </h4>
            );
          }
          if (line.startsWith("- ")) {
            const content = line.slice(2);
            const isHighAlert = content.includes("[HIGH]");
            return (
              <div
                key={idx}
                className={`flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-sm ${
                  isHighAlert
                    ? "border-rose-200 bg-rose-50/70 text-rose-900"
                    : "border-slate-200/70 bg-slate-50/70"
                }`}
              >
                <span
                  className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                    isHighAlert ? "bg-rose-500" : "bg-indigo-400"
                  }`}
                />
                <div>{renderInlineBold(content)}</div>
              </div>
            );
          }
          return <p key={idx}>{renderInlineBold(line)}</p>;
        })}
      </div>
    </div>
  );
}
