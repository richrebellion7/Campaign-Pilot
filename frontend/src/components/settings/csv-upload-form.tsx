/**
 * CSV upload form for importing daily campaign metrics on the `/settings` page.
 *
 * Purpose : Uploads a CSV file to `POST /api/data/upload` and displays per-row results.
 * Props   : clients (ClientSummary[])
 * Used by : frontend/src/app/settings/page.tsx
 */

"use client";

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
    <form onSubmit={handleSubmit} className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-base font-semibold text-slate-900">Import Campaign CSV</h2>
      <div className="space-y-1 text-xs text-slate-600">
        <p>
          <strong>Required columns:</strong>{" "}
          <span className="font-mono">
            date, campaign_name, channel, impressions, clicks, spend, conversions, revenue
          </span>
        </p>
        <p>
          <strong>Allowed channels:</strong>{" "}
          <span className="font-mono">google_search, meta_ads, youtube, linkedin</span> ·{" "}
          <strong>Date format:</strong> <span className="font-mono">YYYY-MM-DD</span> ·{" "}
          <span>Non-negative numbers (clicks &le; impressions)</span>
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <select
          value={clientId}
          onChange={(e) => setClientId(Number(e.target.value))}
          className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
        >
          {clients.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>

        <input
          type="file"
          accept=".csv,text/csv"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="text-sm"
        />

        <button
          type="submit"
          disabled={!file || submitting}
          className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white disabled:opacity-50"
        >
          {submitting ? "Uploading..." : "Upload CSV"}
        </button>
      </div>

      {error && <p className="text-sm text-rose-600">{error}</p>}

      {result && (
        <div className="rounded bg-slate-50 p-3 text-xs text-slate-700">
          <div>
            Processed {result.rows_processed} rows · Upserted{" "}
            <strong>{result.rows_upserted}</strong>
          </div>
          {result.campaigns_created.length > 0 && (
            <div>Created campaigns: {result.campaigns_created.join(", ")}</div>
          )}
          {result.errors.length > 0 && (
            <ul className="mt-2 list-disc pl-4 text-rose-600">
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
