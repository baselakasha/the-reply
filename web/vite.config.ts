import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The API port is 8010 by default; override with API_PORT=... npm run dev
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
  server: { proxy: { "/api": `http://127.0.0.1:${apiPort}` } },
});
