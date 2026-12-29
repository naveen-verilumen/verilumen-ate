import fs from "node:fs";
import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const repoUi = path.resolve(__dirname, "../../../packages/verilumen_ui");
const verilumenUi = fs.existsSync(repoUi)
  ? repoUi
  : path.resolve(__dirname, "src/verilumen-ui-fallback");

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@verilumen/ui": verilumenUi,
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5181,
    strictPort: true,
    fs: {
      allow: [__dirname, verilumenUi],
    },
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8011",
        changeOrigin: true,
      },
      "/health": {
        target: "http://127.0.0.1:8011",
        changeOrigin: true,
      },
    },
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
