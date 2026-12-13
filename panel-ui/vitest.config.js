import { defineConfig } from "vitest/config";
import { svelte } from "@sveltejs/vite-plugin-svelte";

export default defineConfig({
  plugins: [svelte()],
  resolve: { conditions: ["browser"] },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.js"],

    coverage: {
      provider: "v8",
      include: ["src/**/*.js"],
      reporter: ["text-summary"],
      thresholds: { lines: 80, statements: 80 },
    },
  },
});
