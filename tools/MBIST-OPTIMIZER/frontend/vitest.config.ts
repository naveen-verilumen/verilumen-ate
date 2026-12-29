import fs from "node:fs";
import path from "node:path";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

const repoUi = path.resolve(__dirname, "../../../packages/verilumen_ui");
const verilumenUi = fs.existsSync(repoUi) ? repoUi : path.resolve(__dirname, "src/verilumen-ui-fallback");

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@verilumen/ui": verilumenUi,
    },
  },
  server: {
    fs: { allow: [__dirname, verilumenUi] },
  },
  test: {
    environment: "jsdom",
    globals: true,
    include: ["tests/**/*.test.{ts,tsx}"],
    setupFiles: ["./tests/setup.ts"],
  },
});
