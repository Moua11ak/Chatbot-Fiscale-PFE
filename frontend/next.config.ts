import type { NextConfig } from "next";
// Next.js 15 compatible config

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: "http://localhost:8003/api/:path*",
      },
    ];
  },
};

export default nextConfig;
