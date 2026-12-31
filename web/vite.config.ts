import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  build: {
    emptyOutDir: true,
    // The first versions with light-dark(). For older ones the build rewrites it in a way that
    // follows only the computer's setting and ignores the one in the app.
    cssTarget: ["chrome123", "edge123", "firefox120", "safari17.5"],
  },
  // For `npm run dev`, with `uv run play --no-browser` running beside it.
  server: { host: "127.0.0.1", fs: { allow: [".."] }, proxy: { "/api": "http://127.0.0.1:8420" } },
  test: { include: ["src/**/*.test.ts"] },
});
