import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// Content-Security-Policy injected into the production HTML only (the Vite
// dev server needs inline scripts for hot reload). GitHub Pages cannot send
// response headers, so the policy is delivered as a <meta> tag; the
// Cloudflare transform rule in SECURITY.md adds the header-only protections.
function cspPlugin(apiUrl) {
  const api = new URL(apiUrl).origin;
  const policy = [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "font-src 'self' data:",
    `connect-src 'self' ${api} https://cloudflare-dns.com https://api.pwnedpasswords.com`,
    "form-action 'self'",
    "base-uri 'self'",
    "object-src 'none'",
    "upgrade-insecure-requests",
  ].join("; ");
  return {
    name: "tcl-csp",
    apply: "build",
    transformIndexHtml(html) {
      return html.replace(
        "<head>",
        `<head>\n    <meta http-equiv="Content-Security-Policy" content="${policy}" />`
      );
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const apiUrl = env.VITE_API_URL || "https://api.thuemancokelimited.com";
  return {
    plugins: [react(), cspPlugin(apiUrl)],
    base: "./",
    build: {
      outDir: "dist",
      sourcemap: false,
    },
  };
});
