/**
 * Detail viewer rendering a generated weekly client report as clean formatted UI.
 *
 * Purpose : Parses report Markdown into styled headings, KPI highlights, and bullet lists.
 * Props   : report (ReportItem | null)
 * Used by : frontend/src/app/reports/page.tsx
 */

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
      <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
        Select a report from the list or click &quot;Generate now&quot;.
      </div>
    );
  }

  const lines = report.markdown_body.split(/\r?\n/);

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex items-center justify-between border-b border-slate-200 pb-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">
            {report.client_name ?? `Client #${report.client_id}`}
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Reporting window: {report.period_start} to {report.period_end}
          </p>
        </div>
        <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
          Delivered via: {report.delivered_via}
        </span>
      </div>

      <div className="mt-5 space-y-2 text-sm text-slate-700">
        {lines.map((raw, idx) => {
          const line = raw.trim();
          if (!line) return <div key={idx} className="h-1" />;
          if (line.startsWith("# ")) {
            return (
              <h3 key={idx} className="text-lg font-bold text-slate-900">
                {line.slice(2)}
              </h3>
            );
          }
          if (line.startsWith("## ")) {
            return (
              <h4
                key={idx}
                className="mt-4 border-b border-slate-100 pb-1 text-sm font-semibold uppercase tracking-wide text-slate-600"
              >
                {line.slice(3)}
              </h4>
            );
          }
          if (line.startsWith("- ")) {
            return (
              <div
                key={idx}
                className="flex items-start gap-2 rounded-md bg-slate-50 px-3 py-2 text-sm"
              >
                <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-slate-400" />
                <div>{renderInlineBold(line.slice(2))}</div>
              </div>
            );
          }
          return <p key={idx}>{renderInlineBold(line)}</p>;
        })}
      </div>
    </div>
  );
}
