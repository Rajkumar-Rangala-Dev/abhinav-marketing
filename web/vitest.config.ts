import path from "node:path";

import { defineConfig } from "vitest/config";

export default defineConfig({
  // No @vitejs/plugin-react here on purpose: Vitest's built-in esbuild handles
  // the automatic JSX runtime, and skipping the plugin keeps us free of the
  // Vite major-version coupling between Next, Vitest and the plugin.
  esbuild: {
    jsx: "automatic",
    jsxImportSource: "react",
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./vitest.setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    exclude: ["e2e/**", "node_modules/**", ".next/**"],
    css: false,
    restoreMocks: true,
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
});
