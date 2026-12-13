/**
 * Settings and CSV data upload page at `/settings`.
 *
 * Purpose : Allows runtime switching between Groq and Ollama and uploading campaign CSVs.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

import { Cloud, Cpu, Server, Shield } from "lucide-react";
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
      setMessage(
        `Switched active LLM provider to ${updated.llm_provider} (${updated.active_model}).`
      );
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Failed to switch provider.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">
          Settings &amp; Data Upload
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Switch between cloud (Groq) and local (Ollama) inference at runtime or import CSV
          campaign data.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm">
          <div className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <Cpu className="h-5 w-5" />
            </span>
            <div>
              <h2 className="text-base font-bold text-slate-900">LLM Inference Backend</h2>
              <p className="text-xs text-slate-500">
                Both backends share the exact same LangGraph + MCP + local FAISS architecture.
              </p>
            </div>
          </div>

          {settings ? (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => handleSwitch("groq")}
                  className={`rounded-2xl border p-4 text-left transition ${
                    settings.llm_provider === "groq"
                      ? "border-indigo-600 bg-indigo-50/70 ring-1 ring-indigo-600"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <Cloud className="h-5 w-5 text-indigo-600" />
                    {settings.llm_provider === "groq" && (
                      <span className="rounded-full bg-indigo-600 px-2 py-0.5 text-[10px] font-semibold text-white">
                        ACTIVE
                      </span>
                    )}
                  </div>
                  <div className="mt-3 text-sm font-bold text-slate-900">Groq Cloud</div>
                  <div className="mt-0.5 font-mono text-xs text-slate-600">
                    {settings.groq_model}
                  </div>
                </button>

                <button
                  type="button"
                  disabled={saving}
                  onClick={() => handleSwitch("ollama")}
                  className={`rounded-2xl border p-4 text-left transition ${
                    settings.llm_provider === "ollama"
                      ? "border-indigo-600 bg-indigo-50/70 ring-1 ring-indigo-600"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <Server className="h-5 w-5 text-slate-700" />
                    {settings.llm_provider === "ollama" && (
                      <span className="rounded-full bg-indigo-600 px-2 py-0.5 text-[10px] font-semibold text-white">
                        ACTIVE
                      </span>
                    )}
                  </div>
                  <div className="mt-3 text-sm font-bold text-slate-900">Ollama Local</div>
                  <div className="mt-0.5 font-mono text-xs text-slate-600">
                    {settings.ollama_model}
                  </div>
                </button>
              </div>

              <div className="rounded-xl border border-slate-200/70 bg-slate-50 p-3.5 text-xs text-slate-600">
                <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-slate-800">
                  <Shield className="h-3.5 w-3.5 text-indigo-600" /> Active Guardrail Limits
                </div>
                <div className="grid grid-cols-2 gap-y-1 font-mono text-[11px]">
                  <span>max_steps: {settings.agent_max_steps}</span>
                  <span>timeout: {settings.agent_timeout_seconds}s</span>
                  <span>budget_cap: ±{settings.max_budget_change_pct}%</span>
                  <span>cron: {settings.report_cron}</span>
                </div>
              </div>
            </>
          ) : (
            <p className="text-sm text-slate-500">Backend settings unavailable.</p>
          )}

          {message && (
            <p className="rounded-xl bg-emerald-50 px-3.5 py-2 text-xs font-medium text-emerald-700">
              {message}
            </p>
          )}
        </div>

        {clients.length > 0 && <CsvUploadForm clients={clients} />}
      </div>
    </div>
  );
}
