/**
 * Recharts line chart plotting daily spend, conversions, and CPA for one campaign.
 *
 * Purpose : Visualizes daily campaign performance trends on the `/campaigns` page.
 * Props   : campaign (CampaignSummary), metrics (MetricRow[])
 * Used by : frontend/src/app/campaigns/page.tsx
 */

"use client";

import { Activity } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { CampaignSummary, MetricRow } from "@/lib/api/types";

interface MetricsChartProps {
  campaign: CampaignSummary;
  metrics: MetricRow[];
}

export function MetricsChart({ campaign, metrics }: MetricsChartProps) {
  const totalSpend = metrics.reduce((acc, m) => acc + m.spend, 0);
  const totalConversions = metrics.reduce((acc, m) => acc + m.conversions, 0);
  const totalRevenue = metrics.reduce((acc, m) => acc + m.revenue, 0);
  const avgRoas = totalSpend > 0 ? totalRevenue / totalSpend : 0;

  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-4">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
            <Activity className="h-5 w-5" />
          </span>
          <div>
            <h3 className="text-lg font-bold text-slate-900">{campaign.campaign_name}</h3>
            <p className="text-xs text-slate-500">
              {campaign.client_name} · <span className="font-mono">{campaign.channel}</span> ·
              Budget ${campaign.daily_budget.toLocaleString()}/day
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-3 text-xs">
          <div className="rounded-xl bg-slate-50 px-3 py-1.5">
            <span className="text-slate-500">30d Spend: </span>
            <strong className="font-mono text-slate-900">${totalSpend.toFixed(0)}</strong>
          </div>
          <div className="rounded-xl bg-slate-50 px-3 py-1.5">
            <span className="text-slate-500">Conversions: </span>
            <strong className="font-mono text-slate-900">{totalConversions}</strong>
          </div>
          <div className="rounded-xl bg-emerald-50 px-3 py-1.5">
            <span className="text-emerald-700">ROAS: </span>
            <strong className="font-mono text-emerald-800">{avgRoas.toFixed(2)}x</strong>
          </div>
        </div>
      </div>

      {metrics.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-sm text-slate-500">
          No metrics loaded for {campaign.campaign_name}.
        </div>
      ) : (
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={metrics}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="period" tick={{ fontSize: 11, fill: "#64748b" }} />
              <YAxis yAxisId="left" tick={{ fontSize: 11, fill: "#64748b" }} />
              <YAxis
                yAxisId="right"
                orientation="right"
                tick={{ fontSize: 11, fill: "#64748b" }}
              />
              <Tooltip
                contentStyle={{
                  borderRadius: "12px",
                  border: "1px solid #e2e8f0",
                  boxShadow: "0 4px 12px rgba(15, 23, 42, 0.08)",
                }}
              />
              <Legend />
              <Line
                yAxisId="left"
                type="monotone"
                dataKey="spend"
                stroke="#4f46e5"
                strokeWidth={2}
                dot={false}
              />
              <Line
                yAxisId="right"
                type="monotone"
                dataKey="conversions"
                stroke="#10b981"
                strokeWidth={2}
                dot={false}
              />
              <Line
                yAxisId="left"
                type="monotone"
                dataKey="cpa"
                stroke="#ef4444"
                strokeWidth={2}
                dot={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
