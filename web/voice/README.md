# The Bangla voice

What the শুনুন (Listen) buttons speak with. How it is built in and why: `docs/specs/2026-12-24-39-bangla-voice.md`.

**`bn-vits.onnx`** is [bangladeshi-bangla-tts-vits](https://huggingface.co/EMTIAZZ/bangladeshi-bangla-tts-vits) by Emtiaz
Uddin Ahmed: one female voice of Bangladesh, Apache License 2.0 (`LICENSE`). Changed by `export.py`: exported to ONNX without
the parts that only training needs, and its numbers stored with 16 bits instead of 32 (998 MB → 58 MB). What it says is
synthetic speech, and the screen says so.

**`lines.json`** lists the sentences that Jukti knows before anyone asks. They are recorded once, as
`public/voice/<key>.mp3`, so they play at once and cost the server nothing. `src/lib/voice/recorded.json` tells the page
which ones there are. Everything else is spoken live by `src/app/speak/`.

## Make or update it

On GitHub: **Actions → Bangla voice → Run workflow**, on the branch with the change. It runs the three steps below and puts
the result on that branch (`.github/workflows/bangla-voice.yml`). Nothing has to be installed.

Or by hand. Each step is needed only when what it reads has changed. A skipped step 2 or 3 breaks nothing: a sentence without
a recording is spoken live.

1. The voice itself, once. Python 3.11 to 3.13 in a virtual environment of its own; it downloads about 2 GB. From `web/`:
   ```bash
   pip install -r voice/requirements.txt
   python voice/export.py
   ```
2. The sentences, after a change to the playbook, a country's figures or a sample's answer. From `backend/`, against the
   running site (it runs each sample of Citizen once, as a visitor would):
   ```bash
   python -m scripts.voice_lines https://jukti-bd.vercel.app
   ```
3. The recordings: only the new ones are made. From `web/`:
   ```bash
   npm run voice
   ```
   Then open `voice/listen.html` in a browser and listen to them. How the first set was checked: spec 39.

How a text is turned into words the voice can say (it knows no Latin letters, no ৭ and no ৯) is in `src/lib/voice/bangla.ts`,
tested in `scripts/check/voice.test.mjs`. A foreign word that comes out wrong is put right there, in `WORDS`; then step 3
records its sentence again.
