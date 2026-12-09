import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const verilumenUi = path.resolve(__dirname, "../../../packages/verilumen_ui");

const retestApi = {
  "/api": {
    target: "http://127.0.0.1:8002",
    changeOrigin: true,
  },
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
    port: 5175,
    strictPort: true,
    fs: {
      allow: [__dirname, verilumenUi],
    },
    proxy: retestApi,
  },
  preview: {
    host: "127.0.0.1",
    port: 5175,
    strictPort: true,
    proxy: retestApi,
  },
});
