/** @type {import('next').NextConfig} */

// On Vercel, /api/* never reaches Next.js: vercel.json routes it to the
// Python service on the same domain. Anywhere else (`next dev`, `next start`),
// Next.js proxies /api/* to the backend at BACKEND_URL.
const backend = (process.env.BACKEND_URL || "http://localhost:8000").replace(/\/$/, "");

const nextConfig = {
  agentRules: false,
  // Polymarket's own pictures, made small once and kept: Vercel's free plan
  // counts each new one. Past its limit the page asks Polymarket directly.
  images: {
    remotePatterns: [{ protocol: "https", hostname: "polymarket-upload.s3.us-east-2.amazonaws.com" }],
    imageSizes: [256],
    deviceSizes: [640],
    minimumCacheTTL: 31 * 86_400,
  },
  async rewrites() {
    if (process.env.VERCEL) return [];
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};

module.exports = nextConfig;
