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

Measured in a box limited to the memory and processor of each host, Vercel with the real voice, the others with the
model's own structure:

| Where | Result |
|---|---|
| Railway, 0.5 GB | the backend alone takes 138 MB; with the voice in it, a sentence of 120 letters kills the server |
| A Space of our own on Hugging Face | no longer free for a program that must stay up |
| The author's demo Space | not ours: it may be asleep, change or stop, and every visitor's text would go to a third party |
| **Vercel**, a function with 2 GB | the first sentence after 2.9 s, loading included; a second of speech costs 0.8 s of work; 408 MB for a card, 519 MB for a letter |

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

**A word before every short sentence, which nobody hears.** See the next part.

## What listening showed
Two Bangla speech recognisers wrote down the first 172 recordings. Sentences over 20 letters were understood: the better of
the two had 3% of the letters wrong. Of the eight with at most 12 letters, five were not: "বিপদ কী", the title of the most
important card, became "এই তোস কি". The sound showed why. A sentence that starts from nothing loses its first sound, and in a
short one that is half a word.

Nineteen ways to ask for it were tried, on 34 short sentences (four times each) and up to 152 longer ones. The main ones:

| | Short: letters wrong | Short: not understood | Long: letters wrong |
|---|---|---|---|
| as published | 18% | 39% | 3.0% |
| slower, or calmer | 15–18% | 38–43% | not tried on all |
| calmer, after a comma | 9% | 18% | 1.6% |
| **calmer, after the word "শুনুন।", which is cut off again** | **2%** | **3%** | 1.7% |

So a sentence under 30 characters follows the word and a longer one the comma, which costs no time. The model works out how
long every character lasts. `export.py` makes it tell, so the cut is exact. "Calmer" means that voice and rhythm vary less
than the author's settings let them.

## Traps on Vercel, found by running only the files it would ship
- Next leaves the runtime's own library (`libonnxruntime.so`) out of the function. The build is green and every sentence
  fails. It is named in `next.config.ts`, as is the model.
- On Linux the runtime's install script also downloads the libraries for graphics cards, hundreds of MB that a function
  can neither use nor carry. `web/.npmrc` turns that off, and the build leaves such files out as well.

## Decisions
- **The model is in git** (58 MB, under GitHub's limit of 100). A download during the build would tie every deploy to
  another site being up. Its weights are stored with 16 bits; an 8-bit copy was smaller but slower.
- **The author's own speed.** Loudness and pauses follow measurements of his published samples, 0.3 s of rest at a comma.
- **Made on GitHub, not on a PC.** Nobody has to download 2 GB, and the next person runs it with one button:
  `.github/workflows/bangla-voice.yml` makes the voice file, asks the live site for its sentences, records them, and puts
  all of it on the branch.
- **`Cache-Control: no-store` for live speech**, as for the result it comes from. A deleted result goes silent within ten
  minutes, a phone keeps no copy.
- **English stays with the device's voice.** Every phone has one.

## The files
The job made them on 24 December. The voice file differs from the original by 0.39%, and made twice it is the same to the last
byte. 172 sentences are recorded: 12 and a half minutes, 4.4 MB. The two recognisers listened to each. What they did not get
word for word was said again, up to five times, and the best stayed. All 172 are understood, 164 of them word for word. In
the other eight a sound differs ("রিঙ্গিত" was heard as "সিঙ্গিত"). Of the first takes one was not understood ("বিনীত,"), which is
what to expect of sentences spoken live. The listening is not part of the job.

## Left open
- The pay figures and the to-do list have no Listen button today. The voice can already say them.
- A person has to listen: a recogniser can't say whether a voice is pleasant. And on real phones, an iPhone above all.
- The sentences came from the site as it is deployed today. After the next deploy the job should run once more.

## Verification
- `npm test` 31 passed (18 before), types and lint clean; `python -m pytest -q` 917 passed (914 before).
- Only the files that Vercel would ship, in a box of 2 GB and one processor, with the real voice: the first sentence after
  2.9 s with loading, a whole result with nothing recorded 112 s of work for 144 s of sound, at most 519 MB. No cookie,
  another visitor's result or a made-up key: 404.
- In a browser with the real voice and the real recordings, on a phone and a desktop, light and dark: recorded and live
  sentences, stop, another card, leaving and hiding the page, the voice down, busy and offline, with and without a voice on
  the device, and English. Recorded sentences start at once and follow without a gap. A live letter starts after about 3 s
  and may wait a second or two after its first sentences. 0 axe violations.
- Not run: anything on Vercel.
