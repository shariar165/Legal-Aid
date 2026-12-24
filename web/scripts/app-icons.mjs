// The home-screen icons of app/manifest.ts, from the one logo (spec 36). Usage: node scripts/app-icons.mjs
// Android cuts a "maskable" icon to its own shape, so that one is square to the edge with the mark drawn smaller.
import { mkdirSync, readFileSync } from "node:fs";
import sharp from "sharp";

const svg = readFileSync("src/app/icon.svg", "utf8");
const mark = svg.replace(/^[\s\S]*?<rect[^>]*\/>/, "").replace("</svg>", "");
const maskable = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" fill="#1f3d2b"/><g transform="translate(256 256) scale(0.8) translate(-256 -256)">${mark}</g></svg>`;

mkdirSync("public/icons", { recursive: true });
const png = (source, size, name) => sharp(Buffer.from(source), { density: 300 }).resize(size, size).png({ palette: true }).toFile(`public/icons/${name}.png`);
await Promise.all([png(svg, 192, "icon-192"), png(svg, 512, "icon-512"), png(maskable, 512, "maskable-512")]);
