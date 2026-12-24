# Spec 39: a Bangla voice of our own

## Context
The শুনুন buttons read with whatever voice the phone or browser has. Chrome on Windows has none for Bangla, in-app browsers
(Facebook, Messenger) have no speech at all, and the worker who cannot read is the one who then gets a line of text saying
that nobody can read it to him. The user picked a voice from the
[Bangladeshi Bangla TTS Hub](https://huggingface.co/spaces/EMTIAZZ/bangladeshi-bangla-tts-hub) and asked whether Railway
can carry it.

## Which voice, and where it can run
The hub lists nine models by Emtiaz Uddin Ahmed. **VITS** is the only one made for a processor: one female voice, 22 kHz,
Apache-2.0. The others need a graphics card or have a licence that does not fit.

Measured with the model's own structure, in a box limited to the memory and processor of each host:

| Where | Result |
|---|---|
| Railway, 0.5 GB | the backend alone takes 138 MB; with the voice in it, a sentence of 120 letters kills the server |
| A Space of our own on Hugging Face | no longer free for a program that must stay up |
| The author's demo Space | not ours: it may be asleep, change or stop, and every visitor's text would go to a third party |
| **Vercel**, a function with 2 GB | ready in 1 s; a second of speech costs 0.5–0.65 s; 385 MB for normal sentences, 726 MB at 200 letters |

So Vercel speaks. Its free plan has 4 hours of computing a month, and when they are used up functions stop for 30 days.
That shaped the rest.

## What changed

**Say it from a recording whenever possible.** Almost everything on a worker's cards is a fixed sentence of the playbook.
`backend/scripts/voice_lines.py` lists them for every country, with what the samples say; `npm run voice` records them once
as `public/voice/<key>.mp3`. A key is made from the words themselves, so a changed sentence simply has no recording yet.

**Speak the rest live, and only what is the visitor's.** `GET /speak/<job>/<key>` names a result and one of its sentences.
The route fetches that result from the backend with the visitor's own cookie, cuts it the way the page does, and says the
sentence with that key. A text cannot be sent, so nobody can use the site as a free voice service. One sentence is made at
a time, each is kept in memory, and there is a limit an hour. Nothing is written down, no text leaves our servers, and
results hold only placeholders where the shield took something out.

**Words the voice can say.** Its alphabet has 86 characters: no Latin letters, no ৭, no ৯, and what it does not know it
skips in silence. "RM 1,700" would have been a pause. `web/src/lib/voice/bangla.ts` writes amounts, percentages, ranges,
dates, years, law numbers ("১৪/২০০৪"), section numbers ("60E(3)"), hotlines, acronyms and English words as Bangla words, and
cuts long sentences where clauses join. All 1,240 names of law sections and every playbook title were read through it.

**The player.** The next two sentences are fetched while one plays, so there is no gap. A phone lets a page make sound only
inside the tap, and the first sentence arrives a moment later, so the player starts with a tenth of a second of silence in
the tap. If our voice can't be reached, the device's voice reads on from that sentence; if there is none, the screen says
so. A line under the button says when a sentence is being made, and that the voice is a computer's (the author asks for it).

## Traps on Vercel, found by running only the files it would ship
- Next leaves the runtime's own library (`libonnxruntime.so`) out of the function. The build is green and every sentence
  fails. It is named in `next.config.ts`, as is the model.
- On Linux the runtime's install script also downloads the libraries for graphics cards, hundreds of MB that a function
  can neither use nor carry. `web/.npmrc` turns that off, and the build leaves such files out as well.

## Decisions
- **The model is in git** (58 MB, under GitHub's limit of 100). A download during the build would tie every deploy to
  another site being up. Its weights are stored with 16 bits; an 8-bit copy was smaller but slower.
- **The author's own settings** for liveliness and speed. Loudness and pauses follow measurements of his published samples:
  72 ms a letter, 0.3 s of rest at a comma.
- **`Cache-Control: no-store` for live speech**, as for the result it comes from. A deleted result goes silent within ten
  minutes, a phone keeps no copy.
- **English stays with the device's voice.** Every phone has one.

## Before it is merged
The voice file is not in the branch yet: the machine this was written on cannot reach Hugging Face. Steps 1 to 3 of
`web/voice/README.md` make it, the list of sentences and the recordings. Until then শুনুন works as before, with the device's
own voice or the honest line.

## Left open
- The pay figures and the to-do list have no Listen button today. The voice can already say them.
- Somebody has to listen: to the pronunciation of every recording, and on real phones, an iPhone above all.

## Verification
- `npm test` 29 passed (17 before), types and lint clean; `python -m pytest -q` 863 passed (861 before).
- The export ran on a stand-in: the model's own structure with random numbers. Its output equals the original's, 58 MB.
- Only the files that Vercel would ship, in a box of 2 GB and one processor: the first sentence after 1.9 s, with loading,
  at most 385 MB. No cookie, another visitor's result or a made-up key: 404.
- In a browser with that stand-in, on a phone and a desktop, light and dark: recorded and live sentences, stop, another card,
  leaving and hiding the page, the voice down, busy and offline, with and without a voice on the device, and English. No
  gaps between sentences, 0 axe violations.
- Loudness, cut edges and MP3 quality on the author's own published samples of this voice.
- Not run: the real voice, and anything on Vercel.
