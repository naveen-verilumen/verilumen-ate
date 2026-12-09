import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const verilumenUi = path.resolve(__dirname, "../../../packages/verilumen_ui");

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@verilumen/ui": verilumenUi,
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5178,
    strictPort: true,
    fs: {
      allow: [__dirname, verilumenUi],
    },
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8005",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
