/**
 * Root Next.js App Router layout for CampaignPilot.
 *
 * Role in the system : Provides shared HTML shell and global styles across all pages.
 * Read this after    : frontend/README.md
 * Props              : children (ReactNode)
 * Used by            : Next.js App Router
 */

import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "CampaignPilot",
  description: "Agentic AI analyst for digital-marketing agencies",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased">{children}</body>
    </html>
  );
}
