import { defineConfig, loadEnv } from "vite";
import { readFileSync } from "node:fs";
import react from "@vitejs/plugin-react";

// Content-Security-Policy injected into the production HTML only (the Vite
// dev server needs inline scripts for hot reload). GitHub Pages cannot send
// response headers, so the policy is delivered as a <meta> tag; the
// Cloudflare transform rule in SECURITY.md adds the header-only protections.
function cspPlugin(apiOrigins) {
  const policy = [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "font-src 'self' data:",
    `connect-src 'self' ${[...new Set(apiOrigins)].join(" ")} https://cloudflare-dns.com https://api.pwnedpasswords.com`,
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
        `<head>
    <meta http-equiv="Content-Security-Policy" content="${policy}" />`
      );
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_');
  const configured = env.VITE_SOFTWARE_API_URL;
  if (mode === 'staging' && !configured) throw new Error('Staging requires VITE_SOFTWARE_API_URL');
  const api = new URL(configured || 'https://api.thuemancokelimited.com');
  if (api.protocol !== 'https:' || api.username || api.password || api.search || api.hash || api.pathname !== '/') {
    throw new Error('Software API must be an HTTPS origin without credentials or path');
  }
  if (mode === 'staging' && api.hostname === 'api.thuemancokelimited.com') {
    throw new Error('Staging must not use production software intake');
  }
  // Origin the React contact form and Security Lab call (matches the define below).
  const contactApi = mode === 'staging'
    ? api.origin
    : new URL(env.VITE_API_URL || 'https://api.thuemancokelimited.com').origin;
  return {
  // Isolate the existing contact form as well as software/CRM pages in staging.
  define: mode === 'staging' ? { 'import.meta.env.VITE_API_URL': JSON.stringify(api.origin) } : {},
  plugins: [react(), cspPlugin([contactApi, api.origin]), {
    name: 'software-api-config',
    generateBundle() {
      if (mode === 'staging') {
        for (const name of ['software-register.html', 'privacy-software.html']) {
          this.emitFile({ type: 'asset', fileName: name,
            source: readFileSync(new URL('./staging/' + name, import.meta.url), 'utf8') });
        }
      }
      this.emitFile({ type: 'asset', fileName: 'software-config.js',
        source: `window.TCL_SOFTWARE_API = ${JSON.stringify(api.origin)};
` });
    },
  }],
  base: "./",
  build: {
    outDir: "dist",
    sourcemap: false,
  },
  };
});
