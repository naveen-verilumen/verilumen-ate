import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";

const API = "http://127.0.0.1:8014";

export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@verilumen/ui": path.resolve(__dirname, "../../../packages/verilumen_ui") } },
  server: { host: "127.0.0.1", port: 5183, proxy: { "/api": API, "/health": API } },
});
