import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The API port is 8010 by default; override with API_PORT=... npm run dev (or API_URL=... for another host)
const apiPort = process.env.API_PORT ?? "8010";

// The release tag and commit are set by the deploy workflow; local builds report "dev".
const appVersion = process.env.APP_VERSION ?? "dev";
const appCommit = process.env.APP_COMMIT ?? "local";

export default defineConfig({
  plugins: [react()],
  define: {
    __APP_VERSION__: JSON.stringify(appVersion),
    __APP_COMMIT__: JSON.stringify(appCommit),
  },
  // Unit tests (npm test): a simulated browser, so the DOM, localStorage and history exist. Nothing hits the network.
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    restoreMocks: true,
    unstubGlobals: true,
  },
  server: {
    watch: process.env.CHOKIDAR_USEPOLLING ? { usePolling: true } : undefined,
    proxy: { "/api": process.env.API_URL ?? `http://127.0.0.1:${apiPort}` },
  },
});
