import path from "node:path";

const projectRoot = import.meta.dirname;

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,

  // Emits .next/standalone with a self-contained server.js and only the
  // node_modules actually reached at runtime. That is what the container image
  // copies, which keeps it small. Harmless for `next start`, which ignores it.
  //
  // Skipped on Vercel, which builds its own output format and does not want a
  // standalone server. Vercel sets VERCEL=1 during the build.
  output: process.env.VERCEL ? undefined : "standalone",

  // Unrelated lockfiles higher up the filesystem would otherwise be picked as
  // the workspace root.
  outputFileTracingRoot: projectRoot,

  // The "@/..." alias is declared in tsconfig for the editor and for Vitest.
  // Declaring it here too keeps the webpack and Turbopack builds independent of
  // tsconfig path inference.
  webpack: (config) => {
    config.resolve.alias = {
      ...config.resolve.alias,
      "@": path.resolve(projectRoot, "src"),
    };
    return config;
  },

  turbopack: {
    resolveAlias: {
      "@/*": "./src/*",
    },
  },

  images: {
    remotePatterns: [
      // Product images uploaded through the admin console live on Cloudinary.
      { protocol: "https", hostname: "res.cloudinary.com" },
    ],
    // Seeded products use local SVG placeholders. The CSP below neutralises
    // scripts and external references inside any SVG the optimiser serves.
    dangerouslyAllowSVG: true,
    contentDispositionType: "attachment",
    contentSecurityPolicy: "default-src 'self'; script-src 'none'; sandbox;",
  },

  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Frame-Options", value: "DENY" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=(self)",
          },
        ],
      },
    ];
  },
};

export default nextConfig;
