import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import fs from "node:fs";
import path from "node:path";

// In the repo, @verilumen/ui lives in packages/verilumen_ui (tools/load_board_configurator/frontend -> ../../../packages).
// The alias is only added when that folder exists, so the build also works standalone.
const ui = path.resolve(__dirname, "../../../packages/verilumen_ui");
const API = process.env.LBC_API ?? "http://127.0.0.1:8010";

export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(__dirname, "src"), ...(fs.existsSync(ui) ? { "@verilumen/ui": ui } : {}) } },
  server: { host: "127.0.0.1", port: 5180, proxy: { "/api": API, "/health": API } },
  build: { outDir: "dist", sourcemap: false },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/__tests__/setup.ts"] },
});
