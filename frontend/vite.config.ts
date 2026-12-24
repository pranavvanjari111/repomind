import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The dev server forwards /api to the backend, so the browser never needs CORS in development.
const target = process.env.VITE_PROXY_TARGET ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"], css: false },
  build: { chunkSizeWarningLimit: 900 },   // Mermaid is large, but is only loaded on pages with a diagram
  server: { port: 5173, strictPort: true, proxy: { "/api": target } },   // strictPort: fail clearly if another program uses the port
});
