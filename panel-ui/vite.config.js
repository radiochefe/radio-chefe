import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import { viteSingleFile } from "vite-plugin-singlefile";
import { trava } from "./trava.js";

export default defineConfig({
  plugins: [svelte(), viteSingleFile(), trava()],
  base: "./",
  build: {
    outDir: "../radiochefe/panel/web",
    emptyOutDir: false,
    chunkSizeWarningLimit: 4000,
  },
});
