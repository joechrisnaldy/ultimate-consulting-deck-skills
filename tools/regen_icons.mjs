// Render Lucide icons to white-on-transparent PNG masks for the skill.
// Usage: node tools/regen_icons.mjs <node_modules dir holding lucide-static and sharp> <skill assets/icons dir>
// Small icons: 256 px, stroke 1.8, <out>/<key>.png. Big icons: 1024 px, stroke 0.9, <out>/big/<key>.png.
// The node_modules folder is passed in because ESM resolution only looks above the script itself.
import { createRequire } from "node:module";
import { readFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const [modulesArg, outArg] = process.argv.slice(2);
if (!modulesArg || !outArg) {
  console.error("usage: node regen_icons.mjs <node_modules dir> <assets/icons dir>");
  process.exit(2);
}
const modules = resolve(modulesArg);
const out = resolve(outArg);
const requireFrom = createRequire(join(modules, "noop.js"));
const sharp = requireFrom("sharp");
const iconsDir = join(modules, "lucide-static", "icons");
const spec = JSON.parse(readFileSync(join(here, "icons.json"), "utf8"));

function svg(lucideName, px, stroke) {
  const src = readFileSync(join(iconsDir, lucideName + ".svg"), "utf8");
  const inner = src.slice(src.indexOf(">", src.indexOf("<svg")) + 1, src.lastIndexOf("</svg>"));
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${px}" height="${px}" viewBox="0 0 24 24" fill="none" color="white" stroke="white" stroke-width="${stroke}" stroke-linecap="round" stroke-linejoin="round">${inner}</svg>`;
}

async function render(lucideName, px, stroke, file) {
  await sharp(Buffer.from(svg(lucideName, px, stroke)))
    .resize(px, px)
    .png()
    .toFile(file);
}

mkdirSync(join(out, "big"), { recursive: true });
let count = 0;
for (const [key, lucideName] of Object.entries(spec.small)) {
  await render(lucideName, 256, 1.8, join(out, key + ".png"));
  count += 1;
}
for (const key of spec.big) {
  await render(spec.small[key], 1024, 0.9, join(out, "big", key + ".png"));
  count += 1;
}
console.log("icons rendered:", count);
