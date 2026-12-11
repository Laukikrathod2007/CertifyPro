import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The FastAPI app serves app/static/index.html on its SPA routes and mounts app/static/assets
// at /assets. The build writes exactly there and leaves app/static/landing alone.
const backend = process.env.CERTIFYPRO_API ?? "http://127.0.0.1:8000";

// SPA routes share paths with API routes (GET /participants is the page, DELETE /participants
// is the API). Browser navigations ask for text/html; those stay with Vite.
const spaRoutes = ["/", "/setup", "/editor", "/upload", "/participants", "/email-queue", "/certificates", "/settings"];
const apiPrefixes = [
  "/auth", "/organizations", "/builtin-templates", "/upload-template", "/template-preview", "/template",
  "/layout", "/preview", "/preview-live", "/preview-import", "/generate-certificates", "/generate-pending",
  "/send-emails", "/job", "/retry-failed", "/reset-status", "/download-certificates", "/participants",
  "/status", "/analytics", "/health", "/ready", "/email-quota", "/api", "/verify", "/claim",
  "/certificate", "/generated", "/integration-assets", "/docs", "/openapi.json", "/landing",
];

const proxy = Object.fromEntries(
  apiPrefixes.map((prefix) => [
    prefix,
    {
      target: backend,
      changeOrigin: true,
      bypass(req: { headers: Record<string, string | string[] | undefined>; url?: string; method?: string }) {
        const path = (req.url ?? "").split("?")[0];
        const wantsHtml = String(req.headers.accept ?? "").includes("text/html");
        if (req.method === "GET" && wantsHtml && spaRoutes.includes(path)) return "/index.html";
        return undefined;
      },
    },
  ]),
);

export default defineConfig({
  plugins: [react()],
  base: "/",
  build: {
    outDir: "../app/static",
    emptyOutDir: false,
    assetsDir: "assets",
    sourcemap: false,
  },
  server: { port: 5173, proxy },
});
