/**
 * Root landing page redirecting users directly to the `/chat` analyst workspace.
 *
 * Role in the system : Initial entry view at `/`.
 * Read this after    : frontend/src/app/layout.tsx
 * Props              : None
 * Used by            : Next.js App Router
 */

import { redirect } from "next/navigation";

export default function HomePage() {
  redirect("/chat");
}
