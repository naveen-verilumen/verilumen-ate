import path from "node:path";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vitest/config";

const verilumenUi = path.resolve(__dirname, "../../../../packages/verilumen_ui");

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@verilumen/ui": verilumenUi,
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5177,
    fs: {
      allow: [__dirname, verilumenUi],
    },
    proxy: {
      "/api": "http://127.0.0.1:8004",
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
  },
});
