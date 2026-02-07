import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Output standalone build for Docker deployment
  output: 'standalone',
  
  // Disable telemetry
  telemetry: false,
  
  // Enable React strict mode for development
  reactStrictMode: true,
  
  // Proxy non-auth API requests to the backend
  // 
  // ARCHITECTURE:
  // - Auth endpoints (/api/v1/auth/*) are handled by Next.js API routes
  //   (see app/api/v1/auth/[...path]/route.ts) because they need proper
  //   cookie handling that rewrites can't provide
  // - Other API endpoints use rewrites for simpler proxying
  async rewrites() {
    return [
      // Legacy data endpoints (tables, sync, etc.)
      {
        source: '/api/tables',
        destination: 'http://localhost:3001/api/tables',
      },
      {
        source: '/api/snowflake/tables',
        destination: 'http://localhost:3001/api/snowflake/tables',
      },
      {
        source: '/api/sync',
        destination: 'http://localhost:3001/api/sync',
      },
      {
        source: '/api/connection/test',
        destination: 'http://localhost:3001/api/connection/test',
      },
      // V1 API endpoints (except auth - handled by API routes)
      {
        source: '/api/v1/credentials/:path*',
        destination: 'http://localhost:3001/api/v1/credentials/:path*',
      },
      {
        source: '/api/v1/tables',
        destination: 'http://localhost:3001/api/v1/tables',
      },
      {
        source: '/api/v1/snowflake/tables',
        destination: 'http://localhost:3001/api/v1/snowflake/tables',
      },
      {
        source: '/api/v1/connection/test',
        destination: 'http://localhost:3001/api/v1/connection/test',
      },
      {
        source: '/api/v1/sync/:path*',
        destination: 'http://localhost:3001/api/v1/sync/:path*',
      },
      // Health and metrics
      {
        source: '/health',
        destination: 'http://localhost:3001/health',
      },
      {
        source: '/metrics',
        destination: 'http://localhost:3001/metrics',
      },
    ];
  },
};

export default nextConfig;
