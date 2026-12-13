/**
 * Top navigation bar linking all five CampaignPilot workspaces with live health status.
 *
 * Purpose : Persistent header across Chat, Approvals, Reports, Campaigns, and Settings.
 * Props   : None
 * Used by : frontend/src/app/layout.tsx
 */

"use client";

import {
  BarChart3,
  CheckCircle2,
  Compass,
  FileText,
  MessageSquare,
  Settings,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api/client";
import type { HealthStatus } from "@/lib/api/types";

const NAV_LINKS = [
  { href: "/chat", label: "Chat", icon: MessageSquare },
  { href: "/approvals", label: "Approvals", icon: CheckCircle2 },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/campaigns", label: "Campaigns", icon: BarChart3 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function NavBar() {
  const pathname = usePathname();
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setHealth(null));
  }, [pathname]);

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
        <Link href="/chat" className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow-sm">
            <Compass className="h-5 w-5" />
          </span>
          <div>
            <span className="block text-base font-bold tracking-tight text-slate-900">
              CampaignPilot
            </span>
            <span className="block text-[11px] font-medium text-slate-500">
              Agentic Ad Analyst
            </span>
          </div>
        </Link>

        <nav className="flex flex-wrap items-center gap-1 rounded-xl bg-slate-100/80 p-1">
          {NAV_LINKS.map((item) => {
            const active = pathname === item.href;
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-all ${
                  active
                    ? "bg-white text-indigo-700 shadow-sm ring-1 ring-slate-200/80"
                    : "text-slate-600 hover:bg-white/60 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="hidden items-center gap-2 sm:flex">
          {health ? (
            <span
              title={health.llm_detail}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${
                health.llm_reachable && health.database
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                  : "border-amber-200 bg-amber-50 text-amber-800"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  health.llm_reachable && health.database ? "bg-emerald-500" : "bg-amber-500"
                }`}
              />
              {health.llm_provider.toUpperCase()} · {health.database ? "DB OK" : "DB Issue"}
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-100 px-3 py-1 text-xs font-medium text-slate-500">
              <span className="h-2 w-2 rounded-full bg-slate-400" />
              Connecting...
            </span>
          )}
        </div>
      </div>
    </header>
  );
}
