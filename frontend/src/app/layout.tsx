/**
 * Root Next.js App Router layout for CampaignPilot.
 *
 * Role in the system : Provides shared HTML shell, NavBar, and responsive page canvas.
 * Read this after    : frontend/README.md
 * Props              : children (ReactNode)
 * Used by            : Next.js App Router
 */

import type { Metadata } from "next";
import { ChatProvider } from "@/components/chat/chat-context";
import { NavBar } from "@/components/layout/nav-bar";
import "./globals.css";

export const metadata: Metadata = {
  title: "CampaignPilot — Agentic Ad Analyst",
  description: "Multi-agent AI analyst for digital-marketing agencies",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-gradient-to-b from-slate-50 via-slate-50 to-indigo-50/30 text-slate-900 antialiased">
        <ChatProvider>
          <NavBar />
          <main className="mx-auto max-w-7xl px-4 py-7 sm:px-6 lg:px-8">{children}</main>
        </ChatProvider>
      </body>
    </html>
  );
}
