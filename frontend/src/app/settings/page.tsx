/**
 * Settings and CSV data upload page at `/settings`.
 *
 * Purpose : Allows runtime switching between Groq and Ollama and uploading campaign CSVs.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

import { useEffect, useState } from "react";
import { CsvUploadForm } from "@/components/settings/csv-upload-form";
import { getSettings, listClients, switchLlmProvider } from "@/lib/api/client";
import type { BackendSettings, ClientSummary } from "@/lib/api/types";

export default function SettingsPage() {
  const [settings, setSettings] = useState<BackendSettings | null>(null);
  const [clients, setClients] = useState<ClientSummary[]>([]);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    getSettings().then(setSettings).catch(() => setSettings(null));
    listClients().then(setClients).catch(() => setClients([]));
  }, []);

  async function handleSwitch(provider: "groq" | "ollama") {
    setSaving(true);
    setMessage(null);
    try {
      const updated = await switchLlmProvider(provider);
      setSettings(updated);
      setMessage(`Switched active LLM provider to ${updated.llm_provider} (${updated.active_model}).`);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Failed to switch provider.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Settings &amp; Data Upload</h1>
        <p className="text-sm text-slate-600">
          Switch LLM backends at runtime or import daily campaign metrics via CSV.
        </p>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">LLM Provider</h2>
        {settings ? (
          <div className="mt-3 space-y-3 text-sm">
            <div>
              Active: <strong>{settings.llm_provider}</strong> ({settings.active_model})
            </div>
            <div className="flex gap-3">
              <button
                type="button"
                disabled={saving}
                onClick={() => handleSwitch("groq")}
                className={`rounded-md px-4 py-1.5 font-medium ${
                  settings.llm_provider === "groq"
                    ? "bg-slate-900 text-white"
                    : "border border-slate-300 bg-white text-slate-700"
                }`}
              >
                Groq ({settings.groq_model})
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => handleSwitch("ollama")}
                className={`rounded-md px-4 py-1.5 font-medium ${
                  settings.llm_provider === "ollama"
                    ? "bg-slate-900 text-white"
                    : "border border-slate-300 bg-white text-slate-700"
                }`}
              >
                Ollama ({settings.ollama_model})
              </button>
            </div>
            <div className="text-xs text-slate-500">
              Guardrails: max_steps={settings.agent_max_steps} · timeout={settings.agent_timeout_seconds}s · max_budget_change=±{settings.max_budget_change_pct}%
            </div>
          </div>
        ) : (
          <p className="mt-2 text-sm text-slate-500">Backend settings unavailable.</p>
        )}
        {message && <p className="mt-3 text-xs text-emerald-700">{message}</p>}
      </div>

      {clients.length > 0 && <CsvUploadForm clients={clients} />}
    </div>
  );
}
