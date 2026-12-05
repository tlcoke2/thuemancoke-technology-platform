// Client build, SSR build and pre-render, passing --mode to every step so
// `npm run build -- --mode staging` behaves exactly like `vite build --mode staging`.
import { build } from "vite";

const i = process.argv.indexOf("--mode");
const mode = i > -1 ? process.argv[i + 1] : "production";

await build({ mode });
await build({ mode, logLevel: "warn", build: { ssr: "src/entry-server.jsx", outDir: "dist-ssr", emptyOutDir: true } });
await import("./prerender.mjs");
