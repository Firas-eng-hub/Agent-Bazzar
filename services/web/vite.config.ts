import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Dev server: /api/* goes to the gateway (REST and the /live WebSocket).
const gateway = process.env.GATEWAY_URL ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: gateway, ws: true, rewrite: (p) => p.replace(/^\/api/, "") },
    },
  },
});
