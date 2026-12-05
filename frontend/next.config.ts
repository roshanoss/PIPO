import path from "node:path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  // Hide the dev-mode badge so it never shows in the demo recording.
  devIndicators: false,
  partialPrefetching: true,
  turbopack: {
    // Repo root, so `@shared/*` (../shared, read-only team contract) resolves.
    root: path.join(__dirname, ".."),
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
