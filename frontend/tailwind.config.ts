/**
 * Tailwind CSS configuration specifying content scan paths.
 *
 * Purpose : Enables utility class generation across `frontend/src/`.
 * Props   : N/A (configuration)
 * Used by : PostCSS / Tailwind compiler
 */

import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {},
  },
  plugins: [],
};

export default config;
