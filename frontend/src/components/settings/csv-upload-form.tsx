/**
 * CSV upload form for importing daily campaign metrics on the `/settings` page.
 *
 * Purpose : Uploads a CSV file to `POST /api/data/upload` and displays per-row results.
 * Props   : clients (ClientSummary[])
 * Used by : frontend/src/app/settings/page.tsx
 */

"use client";

import { CheckCircle2, FileUp, Upload } from "lucide-react";
import { useState } from "react";
import { uploadCsv } from "@/lib/api/client";
import type { ClientSummary, CsvUploadResult } from "@/lib/api/types";

interface CsvUploadFormProps {
  clients: ClientSummary[];
}

export function CsvUploadForm({ clients }: CsvUploadFormProps) {
  const [clientId, setClientId] = useState<number>(clients[0]?.id ?? 1);
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<CsvUploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await uploadCsv(clientId, file);
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="space-y-4 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm"
    >
      <div className="flex items-center gap-2.5">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
          <FileUp className="h-5 w-5" />
        </span>
        <div>
          <h2 className="text-base font-bold text-slate-900">Import Campaign CSV</h2>
          <p className="text-xs text-slate-500">
            Upserts daily metrics on (campaign, date) and creates unknown campaigns automatically.
          </p>
        </div>
      </div>

      <div className="space-y-1.5 rounded-xl border border-slate-200/70 bg-slate-50 p-3.5 text-xs text-slate-600">
        <p>
          <strong>Required columns:</strong>{" "}
          <span className="font-mono text-slate-800">
            date, campaign_name, channel, impressions, clicks, spend, conversions, revenue
          </span>
        </p>
        <p>
          <strong>Allowed channels:</strong>{" "}
          <span className="font-mono text-slate-800">
            google_search, meta_ads, youtube, linkedin
          </span>{" "}
          · <strong>Date format:</strong> <span className="font-mono text-slate-800">YYYY-MM-DD</span>{" "}
          · Non-negative numbers (clicks &le; impressions)
        </p>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <select
          value={clientId}
          onChange={(e) => setClientId(Number(e.target.value))}
          className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm font-medium text-slate-700"
        >
          {clients.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>

        <label className="flex flex-1 cursor-pointer items-center justify-between rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-2 text-sm text-slate-600 transition hover:border-indigo-400 hover:bg-indigo-50/40">
          <span className="truncate">{file ? file.name : "Choose a .csv file..."}</span>
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="hidden"
          />
        </label>

        <button
          type="submit"
          disabled={!file || submitting}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-slate-900 px-5 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800 disabled:opacity-50"
        >
          <Upload className="h-4 w-4" />
          {submitting ? "Uploading..." : "Upload CSV"}
        </button>
      </div>

      {error && <p className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}

      {result && (
        <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-700">
          <div className="flex items-center gap-2 font-semibold text-emerald-700">
            <CheckCircle2 className="h-4 w-4" />
            Processed {result.rows_processed} rows · Upserted {result.rows_upserted}
          </div>
          {result.campaigns_created.length > 0 && (
            <div>
              <strong>Created campaigns:</strong> {result.campaigns_created.join(", ")}
            </div>
          )}
          {result.errors.length > 0 && (
            <ul className="mt-2 max-h-48 list-disc space-y-1 overflow-y-auto pl-4 text-rose-600">
              {result.errors.map((err) => (
                <li key={err.row_number}>
                  Row {err.row_number}: {err.error}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </form>
  );
}
