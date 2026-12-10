/**
 * Campaigns explorer page at `/campaigns`.
 *
 * Purpose : Displays campaign table and Recharts daily spend/conversions/CPA trend chart.
 * Props   : None
 * Used by : Next.js App Router
 */

"use client";

import { useEffect, useState } from "react";
import { MetricsChart } from "@/components/campaigns/metrics-chart";
import { getCampaignMetrics, listCampaigns, listClients } from "@/lib/api/client";
import type { CampaignSummary, ClientSummary, MetricRow } from "@/lib/api/types";

export default function CampaignsPage() {
  const [clients, setClients] = useState<ClientSummary[]>([]);
  const [clientId, setClientId] = useState<string>("");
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
        if (rows.length > 0) setSelectedCampaign(rows[0]);
      })
      .catch(() => setCampaigns([]));
  }, [clientId]);

  useEffect(() => {
    if (!selectedCampaign) return;
    getCampaignMetrics(selectedCampaign.campaign_id)
      .then(setMetrics)
      .catch(() => setMetrics([]));
  }, [selectedCampaign]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Campaigns</h1>
          <p className="text-sm text-slate-600">
            Click any campaign row to inspect daily spend, conversions, and CPA.
          </p>
        </div>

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
      </div>

      {selectedCampaign && (
        <MetricsChart campaignName={selectedCampaign.campaign_name} metrics={metrics} />
      )}

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Client</th>
              <th className="px-4 py-3">Campaign</th>
              <th className="px-4 py-3">Channel</th>
              <th className="px-4 py-3">Daily Budget</th>
              <th className="px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {campaigns.map((camp) => (
              <tr
                key={camp.campaign_id}
                onClick={() => setSelectedCampaign(camp)}
                className={`cursor-pointer transition ${
                  selectedCampaign?.campaign_id === camp.campaign_id
                    ? "bg-slate-100"
                    : "hover:bg-slate-50"
                }`}
              >
                <td className="px-4 py-2.5 text-slate-600">{camp.client_name}</td>
                <td className="px-4 py-2.5 font-medium text-slate-900">{camp.campaign_name}</td>
                <td className="px-4 py-2.5 font-mono text-xs text-slate-600">{camp.channel}</td>
                <td className="px-4 py-2.5">${camp.daily_budget.toFixed(2)}</td>
                <td className="px-4 py-2.5">
                  <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs text-emerald-800">
                    {camp.status}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
