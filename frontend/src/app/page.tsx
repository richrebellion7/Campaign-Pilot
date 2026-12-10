/**
 * Root landing page redirecting or linking to primary CampaignPilot workspaces.
 *
 * Role in the system : Initial entry view at `/`.
 * Read this after    : frontend/src/app/layout.tsx
 * Props              : None
 * Used by            : Next.js App Router
 */

export default function HomePage() {
  return (
    <main className="mx-auto max-w-3xl p-8">
      <h1 className="text-2xl font-bold">CampaignPilot</h1>
      <p className="mt-2 text-slate-600">
        Agentic AI analyst for digital-marketing agencies.
      </p>
    </main>
  );
}
