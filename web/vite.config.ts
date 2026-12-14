import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The API port is 8010 by default; override with API_PORT=... npm run dev
const apiPort = process.env.API_PORT ?? "8010";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": `http://127.0.0.1:${apiPort}` } },
});
