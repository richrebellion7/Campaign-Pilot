/**
 * Recharts line chart plotting spend, conversions, and CPA over time for one campaign.
 *
 * Purpose : Visualizes daily campaign performance trends on the `/campaigns` page.
 * Props   : campaignName (string), metrics (MetricRow[])
 * Used by : frontend/src/app/campaigns/page.tsx
 */

"use client";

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
import type { MetricRow } from "@/lib/api/types";

interface MetricsChartProps {
  campaignName: string;
  metrics: MetricRow[];
}

export function MetricsChart({ campaignName, metrics }: MetricsChartProps) {
  if (metrics.length === 0) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
        No metrics loaded for {campaignName}.
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <h3 className="mb-4 text-base font-semibold text-slate-900">
        {campaignName} — Daily Spend, Conversions &amp; CPA
      </h3>
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={metrics}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="period" tick={{ fontSize: 11 }} />
            <YAxis yAxisId="left" />
            <YAxis yAxisId="right" orientation="right" />
            <Tooltip />
            <Legend />
            <Line yAxisId="left" type="monotone" dataKey="spend" stroke="#2563eb" dot={false} />
            <Line yAxisId="right" type="monotone" dataKey="conversions" stroke="#16a34a" dot={false} />
            <Line yAxisId="left" type="monotone" dataKey="cpa" stroke="#dc2626" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
