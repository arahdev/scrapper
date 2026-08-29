import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import fs from "fs";
import path from "path";

const apiProxyTarget = process.env.PORTAL_DEV_API_PROXY_TARGET || "https://api.socialintelligence.my.id";
const envConfigPath = path.resolve(__dirname, "env-config.js");

export default defineConfig({
  plugins: [
    react(),
    {
      name: "portal-runtime-env-config",
      configureServer(server) {
        server.middlewares.use("/env-config.js", (_request, response) => {
          response.setHeader("Content-Type", "application/javascript; charset=utf-8");
          response.setHeader("Cache-Control", "no-store");
          response.end(fs.readFileSync(envConfigPath, "utf-8"));
        });
      },
    },
  ],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    host: "0.0.0.0",
    port: 3000,
    proxy: {
      "/api": {
        target: apiProxyTarget,
        changeOrigin: true,
        secure: true,
        rewrite: (requestPath) => requestPath.replace(/^\/api/, ""),
      },
    },
  },
});
