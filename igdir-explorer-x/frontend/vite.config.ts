import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const backend = process.env.IGDIR_BACKEND ?? "http://127.0.0.1:8000";

/** `--mode web`: sunucunun kendisi tarayıcıda çalışır (`src/web/`), derlemesi `web/build.mjs` */
export default defineConfig(({ mode }) => ({
  define: { __WEB__: JSON.stringify(mode === "web") },
  worker: { format: "es" },
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
      // Rover ölçüleri ve parça bilgileri backend ile ortak dosyadan okunur
      "@data": fileURLToPath(new URL("../backend/igdir/data", import.meta.url)),
    },
  },
  test: { include: ["test/**/*.test.{ts,tsx}"] },
  server: {
    port: 5173,
    fs: { allow: [".."] },
    proxy: { "/api": { target: backend }, "/ws": { target: backend, ws: true } },
  },
  build: {
    target: "es2022",
    chunkSizeWarningLimit: 1400,
    rollupOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: "three", test: /node_modules[\\/](three|postprocessing|@react-three|camera-controls|maath|three-stdlib|troika)/ },
            { name: "charts", test: /node_modules[\\/](recharts|d3-|victory-vendor)/ },
            { name: "editor", test: /node_modules[\\/](@codemirror|codemirror|@lezer)/ },
          ],
        },
      },
    },
  },
}));
