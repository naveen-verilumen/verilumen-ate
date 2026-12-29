import fs from "node:fs";
import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const repoUi = path.resolve(__dirname, "../../../packages/verilumen_ui");
const verilumenUi = fs.existsSync(repoUi) ? repoUi : path.resolve(__dirname, "src/verilumen-ui-fallback");

function readPort(name: string, fallback: number): number {
  const raw = process.env[name]?.trim();
  if (!raw) return fallback;
  const port = Number(raw);
  if (!/^\d+$/.test(raw) || port < 1024 || port > 65535) {
    throw new Error(`${name} must be an integer port between 1024 and 65535.`);
  }
  return port;
}

const vitePort = readPort("MBIST_VITE_PORT", 5188);
const apiTarget = `http://127.0.0.1:${readPort("MBIST_PORT", 8088)}`;
const proxy = {
  "/api": { target: apiTarget, changeOrigin: true },
  "/health": { target: apiTarget, changeOrigin: true },
};

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@verilumen/ui": verilumenUi,
    },
  },
  server: {
    host: "127.0.0.1",
    port: vitePort,
    strictPort: true,
    fs: { allow: [__dirname, verilumenUi] },
    proxy,
  },
  preview: {
    host: "127.0.0.1",
    port: vitePort,
    strictPort: true,
    proxy,
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: {
      output: {
        manualChunks: {
          "charts-vendor": ["recharts"],
        },
      },
    },
  },
});
