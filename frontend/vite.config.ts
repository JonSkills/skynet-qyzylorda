import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// SKYNET QYZYLORDA — Vite config
// Dev server proxies /api and /ws to the FastAPI backend (default :8000)
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const target = env.VITE_API_TARGET || "http://localhost:8000";
  const wsTarget = target.replace(/^http/, "ws");
  return {
    plugins: [react(), tailwindcss()],
    server: {
      port: 5173,
      // Разрешаем любые Host-заголовки в dev — нужно для публичного
      // Cloudflare-туннеля (домен *.trycloudflare.com приходит как Host).
      allowedHosts: true,
      proxy: {
        "/api": { target, changeOrigin: true },
        "/ws": { target: wsTarget, ws: true },
      },
    },
  };
});
