import type { NextConfig } from "next";

const apiTarget = process.env.INTERNAL_API_URL || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // Enable standalone output on Linux/Docker builds; Windows non-admin lacks symlink privileges.
  output: process.env.NEXT_STANDALONE === "1" || process.platform !== "win32" ? "standalone" : undefined,
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${apiTarget}/api/:path*` },
      { source: "/healthz", destination: `${apiTarget}/healthz` },
    ];
  },
};

export default nextConfig;
