import type { NextConfig } from "next";
// Next.js 15 compatible config

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.BACKEND_URL ?? "http://localhost:8003"}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
