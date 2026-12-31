import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { defineConfig } from "@playwright/test";

const port = 8431;
// Workers load this file again, so the folder is chosen once and passed on.
process.env.ENGINE_DATA_DIR ??= mkdtempSync(join(tmpdir(), "engine-e2e-"));

export default defineConfig({
  testDir: "e2e",
  // All tests share one server, so those that need the whole library or change its settings run
  // on their own, before and after the rest.
  fullyParallel: true,
  workers: process.env.CI ? 3 : 6,
  timeout: 30_000,
  expect: { timeout: 10_000 },
  projects: [
    { name: "empty", grep: /@empty/ },
    { name: "play", grepInvert: /@empty|@settings/, dependencies: ["empty"] },
    { name: "settings", grep: /@settings/, dependencies: ["play"], workers: 1 },
  ],
  use: { baseURL: `http://127.0.0.1:${port}`, trace: "retain-on-failure" },
  webServer: {
    command: `uv run --no-sync play --no-browser --port ${port}`,
    cwd: "..",
    url: `http://127.0.0.1:${port}/api/worlds`,
    env: { ENGINE_DATA_DIR: process.env.ENGINE_DATA_DIR, ENGINE_OFFLINE: "1", ENGINE_PACE: "0.4" },
  },
});
