import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import { createServer as createViteServer } from "vite";

const frontendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const repoUi = path.resolve(frontendDir, "../../../packages/verilumen_ui");
const verilumenUi = fs.existsSync(repoUi) ? repoUi : path.resolve(frontendDir, "src/verilumen-ui-fallback");

let puppeteer;
try {
  ({ default: puppeteer } = await import("puppeteer"));
} catch (error) {
  throw new Error("Install the UI harness first: npm ci --prefix tests/ui-harness", { cause: error });
}

export function createServer(config) {
  return createViteServer({
    ...config,
    resolve: { alias: { "@verilumen/ui": verilumenUi } },
    server: { ...config.server, fs: { allow: [frontendDir, verilumenUi, config.cacheDir] } },
    plugins: [tailwindcss(), ...(config.plugins ?? [])],
  });
}

// Puppeteer 24 returns the executable path synchronously; the UI tests expect a promise.
export default {
  launch: (options) => puppeteer.launch(options),
  executablePath: async () => puppeteer.executablePath(),
};
