// Records the sentences of voice/lines.json with the Bangla voice (spec 39), so that they play at once and cost the server
// nothing: public/voice/<key>.mp3, and the list of keys that the page looks in. Makes only what is missing and deletes what
// is no longer said; after a change to the voice itself, empty public/voice first. Run it from web/:  npm run voice

import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { STRINGS } from "../../src/lib/citizen/i18n.ts";
import { pauseAfter, toIds, toPieces } from "../../src/lib/voice/bangla.ts";
import { speak } from "../../src/lib/voice/engine.ts";

const OUT = "public/voice";
const { cards, letters } = JSON.parse(readFileSync("voice/lines.json", "utf8"));
const all = [...toPieces([STRINGS.home.howToScript.bn]), ...toPieces(cards), ...letters.flatMap((letter) => toPieces([letter], true))];
const pieces = new Map(all.map((p) => [p.key, p.spoken]));

mkdirSync(OUT, { recursive: true });
for (const file of readdirSync(OUT)) if (!pieces.has(file.replace(".mp3", ""))) rmSync(`${OUT}/${file}`);

let made = 0;
for (const [key, spoken] of pieces) {
  if (existsSync(`${OUT}/${key}.mp3`)) continue;
  writeFileSync(`${OUT}/${key}.mp3`, await speak(toIds(spoken), pauseAfter(spoken)));
  if (++made % 25 === 0) console.log(`${made} recorded`);
}
writeFileSync("src/lib/voice/recorded.json", `${JSON.stringify([...pieces.keys()].sort())}\n`);
const rows = [...pieces].map(([key, spoken]) => `<p><audio controls preload="none" src="../${OUT}/${key}.mp3"></audio><br>${spoken}</p>`);
writeFileSync("voice/listen.html", `<!doctype html><meta charset="utf-8"><title>Every recorded sentence</title>\n${rows.join("\n")}\n`);
console.log(`${pieces.size} sentences in ${OUT}, ${made} of them new. Listen to them all: voice/listen.html`);
