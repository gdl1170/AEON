/** @type {import('next').NextConfig} */
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

const nextConfig = {
  reactStrictMode: true,
  compress: false,
  // A large upload answers after more than the default 30 s.
  experimental: { proxyTimeout: 30 * 60 * 1000 },
  async rewrites() {
    return [
      { source: "/api/v1/:path*", destination: `${BACKEND_URL}/api/v1/:path*` },
      { source: "/health", destination: `${BACKEND_URL}/health` },
      { source: "/metrics", destination: `${BACKEND_URL}/metrics` },
      { source: "/docs", destination: `${BACKEND_URL}/docs` },
      { source: "/openapi.json", destination: `${BACKEND_URL}/openapi.json` },
    ];
  },
};

module.exports = nextConfig;
