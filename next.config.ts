import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Standalone server bundle for Docker (BUILD_STANDALONE=1); plain `next start` otherwise.
  output: process.env.BUILD_STANDALONE ? "standalone" : undefined,
  // Lets a second instance (e.g. tests) build into its own folder.
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
  outputFileTracingRoot: process.cwd(),
  serverExternalPackages: ["@electric-sql/pglite", "pg"],
  experimental: {
    // Re-use already-visited pages in the browser for 30 s, so going back and forth is instant.
    // Any save (server action) still refreshes them immediately.
    staleTimes: { dynamic: 30, static: 300 },
    optimizePackageImports: ["lucide-react", "recharts"],
  },
};

export default nextConfig;
