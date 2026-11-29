import { defineConfig } from "vite";
import { resolve } from "path";

export default defineConfig({
  root: ".",
  publicDir: "public",
  build: {
    outDir:     "dist",
    emptyOutDir: true,
    sourcemap:  true,
  },
  server: {
    port: 3000,
    proxy: {
      "/api": {
        target:    "http://localhost:8000",
        changeOrigin: true,
      },
      "/ws": {
        target:    "ws://localhost:8000",
        ws:        true,
        changeOrigin: true,
      },
    },
  },
});
