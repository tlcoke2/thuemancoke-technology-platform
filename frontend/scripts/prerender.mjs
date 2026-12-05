// Injects server-rendered HTML and FAQ structured data into dist/index.html
// so search engines and link previews see the full page without running JS.
import { readFile, writeFile, rm } from "node:fs/promises";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const indexPath = path.join(root, "dist", "index.html");
const ssrDir = path.join(root, "dist-ssr");
const { render, faqs } = await import(pathToFileURL(path.join(ssrDir, "entry-server.js")).href);

const faqLd = {
  "@context": "https://schema.org",
  "@type": "FAQPage",
  mainEntity: faqs.map(({ q, a }) => ({ "@type": "Question", name: q, acceptedAnswer: { "@type": "Answer", text: a } })),
};

let html = await readFile(indexPath, "utf8");
if (!html.includes('<div id="root"></div>')) throw new Error("root placeholder not found");
html = html
  .replace('<div id="root"></div>', `<div id="root">${render()}</div>`)
  .replace("</head>", `  <script type="application/ld+json">${JSON.stringify(faqLd).replace(/</g, "\\u003c")}</script>\n  </head>`);
await writeFile(indexPath, html);
await rm(ssrDir, { recursive: true, force: true });
console.log("Pre-rendered dist/index.html");
