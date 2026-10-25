import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

const projectRoot = path.resolve(fileURLToPath(new URL("..", import.meta.url)));

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, projectRoot, "");
  const backendPort = Number(env.CHRONOSMATCH_PORT || 8000);
  if (!Number.isInteger(backendPort) || backendPort < 1 || backendPort > 65535) {
    throw new Error("CHRONOSMATCH_PORT must be an integer between 1 and 65535.");
  }

  const backend = `http://127.0.0.1:${backendPort}`;
  return {
    plugins: [react()],
    server: {
      host: "127.0.0.1",
      port: 5173,
      strictPort: true,
      proxy: {
        "/api": { target: backend, changeOrigin: false },
        "/docs": { target: backend, changeOrigin: false },
        "/openapi.json": { target: backend, changeOrigin: false },
      },
    },
  };
});
