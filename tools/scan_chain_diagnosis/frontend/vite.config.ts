import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const frontendDir = fileURLToPath(new URL(".", import.meta.url));
const verilumenUi = path.resolve(frontendDir, "../../../packages/verilumen_ui");

export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(frontendDir, "src"),
      ...(fs.existsSync(verilumenUi) ? { "@verilumen/ui": verilumenUi } : {}),
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5182,
    strictPort: true,
    fs: {
      allow: [frontendDir, ...(fs.existsSync(verilumenUi) ? [verilumenUi] : [])],
    },
    proxy: { "/api": "http://127.0.0.1:8013" },
  },
});
