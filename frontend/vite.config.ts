import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const backendProxy = {
  target: process.env.RELAY_API_TARGET || "http://127.0.0.1:8000",
  bypass(req: { headers: { accept?: string } }) {
    // Browser navigation must reach the SPA; JSON requests still reach FastAPI.
    if (req.headers.accept?.includes("text/html")) return "/index.html";
  },
};

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": backendProxy,
      "/leads": backendProxy,
      "/webhooks": backendProxy,
      "/reviews": backendProxy,
      "/errors": backendProxy,
      "/analytics": backendProxy,
      "/health": backendProxy
    }
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/test/setup.ts"
  }
});
