/**
 * Campaigns explorer page at `/campaigns`.
 *
 * Purpose : Displays portfolio KPI cards, channel filters, campaign table, and trend chart.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

import { DollarSign, Layers, Radio } from "lucide-react";
import { useEffect, useState } from "react";
import { MetricsChart } from "@/components/campaigns/metrics-chart";
import { getCampaignMetrics, listCampaigns, listClients } from "@/lib/api/client";
import type { CampaignSummary, ClientSummary, MetricRow } from "@/lib/api/types";

const CHANNEL_BADGE: Record<string, string> = {
  google_search: "bg-blue-50 text-blue-700 border-blue-200",
  meta_ads: "bg-indigo-50 text-indigo-700 border-indigo-200",
  youtube: "bg-rose-50 text-rose-700 border-rose-200",
  linkedin: "bg-sky-50 text-sky-700 border-sky-200",
};

export default function CampaignsPage() {
  const [clients, setClients] = useState<ClientSummary[]>([]);
  const [clientId, setClientId] = useState<string>("");
  const [channelFilter, setChannelFilter] = useState<string>("");
  const [campaigns, setCampaigns] = useState<CampaignSummary[]>([]);
  const [selectedCampaign, setSelectedCampaign] = useState<CampaignSummary | null>(null);
  const [metrics, setMetrics] = useState<MetricRow[]>([]);

  useEffect(() => {
    listClients().then(setClients).catch(() => setClients([]));
  }, []);

  useEffect(() => {
    const idNum = clientId ? Number(clientId) : undefined;
    listCampaigns(idNum)
      .then((rows) => {
        setCampaigns(rows);
        if (rows.length > 0) {
          setSelectedCampaign((prev) =>
            prev ? (rows.find((r) => r.campaign_id === prev.campaign_id) ?? rows[0]) : rows[0]
          );
        } else {
          setSelectedCampaign(null);
        }
      })
      .catch(() => setCampaigns([]));
  }, [clientId]);

  useEffect(() => {
    if (!selectedCampaign) return;
    getCampaignMetrics(selectedCampaign.campaign_id)
      .then(setMetrics)
      .catch(() => setMetrics([]));
  }, [selectedCampaign]);

  const filtered = channelFilter
    ? campaigns.filter((c) => c.channel === channelFilter)
    : campaigns;
  const activeCount = filtered.filter((c) => c.status === "active").length;
  const totalBudget = filtered.reduce((sum, c) => sum + c.daily_budget, 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">Campaigns Explorer</h1>
          <p className="mt-1 text-sm text-slate-600">
            Select a campaign below to inspect its daily spend, conversion volume, and CPA trends.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-xs"
          >
            <option value="">All clients</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            value={channelFilter}
            onChange={(e) => setChannelFilter(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-xs"
          >
            <option value="">All channels</option>
            <option value="google_search">google_search</option>
            <option value="meta_ads">meta_ads</option>
            <option value="youtube">youtube</option>
            <option value="linkedin">linkedin</option>
          </select>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="flex items-center gap-3.5 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
            <Layers className="h-5 w-5" />
          </span>
          <div>
            <div className="text-xs font-medium text-slate-500">Campaigns Shown</div>
            <div className="text-2xl font-bold text-slate-900">{filtered.length}</div>
          </div>
        </div>

        <div className="flex items-center gap-3.5 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
            <Radio className="h-5 w-5" />
          </span>
          <div>
            <div className="text-xs font-medium text-slate-500">Active Campaigns</div>
            <div className="text-2xl font-bold text-slate-900">{activeCount}</div>
          </div>
        </div>

        <div className="flex items-center gap-3.5 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
            <DollarSign className="h-5 w-5" />
          </span>
          <div>
            <div className="text-xs font-medium text-slate-500">Combined Daily Budget</div>
            <div className="font-mono text-2xl font-bold text-slate-900">
              ${totalBudget.toLocaleString(undefined, { maximumFractionDigits: 0 })}
            </div>
          </div>
        </div>
      </div>

      {selectedCampaign && <MetricsChart campaign={selectedCampaign} metrics={metrics} />}

      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50/90 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-5 py-3.5">Client</th>
                <th className="px-5 py-3.5">Campaign</th>
                <th className="px-5 py-3.5">Channel</th>
                <th className="px-5 py-3.5">Objective</th>
                <th className="px-5 py-3.5">Daily Budget</th>
                <th className="px-5 py-3.5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((camp) => {
                const isSelected = selectedCampaign?.campaign_id === camp.campaign_id;
                return (
                  <tr
                    key={camp.campaign_id}
                    onClick={() => setSelectedCampaign(camp)}
                    className={`cursor-pointer transition ${
                      isSelected ? "bg-indigo-50/70" : "hover:bg-slate-50"
                    }`}
                  >
                    <td className="px-5 py-3 text-slate-600">{camp.client_name}</td>
                    <td className="px-5 py-3 font-semibold text-slate-900">{camp.campaign_name}</td>
                    <td className="px-5 py-3">
                      <span
                        className={`inline-block rounded-full border px-2.5 py-0.5 font-mono text-xs font-medium ${
                          CHANNEL_BADGE[camp.channel] ?? "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {camp.channel}
                      </span>
                    </td>
                    <td className="px-5 py-3 capitalize text-slate-600">{camp.objective}</td>
                    <td className="px-5 py-3 font-mono font-medium text-slate-900">
                      ${camp.daily_budget.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </td>
                    <td className="px-5 py-3">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          camp.status === "active"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        <span
                          className={`h-1.5 w-1.5 rounded-full ${
                            camp.status === "active" ? "bg-emerald-500" : "bg-slate-400"
                          }`}
                        />
                        {camp.status}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
