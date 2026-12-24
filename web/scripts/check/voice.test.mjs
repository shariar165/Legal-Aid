// What the Bangla voice is given to say (spec 39), run straight from the TypeScript source, as case_room.test.mjs does.

import { test } from "node:test";
import assert from "node:assert/strict";
import { ALPHABET, numberWords, pieces, speakable, toIds, toPieces, voiceKey } from "../../src/lib/voice/bangla.ts";
import { polish, withoutLead } from "../../src/lib/voice/engine.ts";

const nfc = (s) => s.normalize("NFC"); // the voice's text keeps ড় ঢ় য় as one character; compare them as normal text
const say = (text) => nfc(speakable(text));

test("numbers: every one below a hundred has its own word, and the big ones are lakh and crore", () => {
  assert.equal(new Set(Array.from({ length: 100 }, (_, n) => numberWords(n))).size, 100);
  for (const [n, words] of [[7, "সাত"], [79, "ঊনআশি"], [100, "একশো"], [120, "একশো বিশ"], [1700, "এক হাজার সাতশো"], [2012, "দুই হাজার বারো"], [100000, "এক লাখ"], [12345678, "এক কোটি তেইশ লাখ পঁয়তাল্লিশ হাজার ছয়শো আটাত্তর"]])
    assert.equal(nfc(numberWords(n)), nfc(words));
});

test("money: the amount, then what a worker calls the currency", () => {
  assert.equal(say("আইনে ন্যূনতম বেতন: RM 1,700"), nfc("আইনে ন্যূনতম বেতন, এক হাজার সাতশো রিঙ্গিত।"));
  assert.equal(say("RM 550 / মাস"), nfc("মাসে পাঁচশো পঞ্চাশ রিঙ্গিত।"));
  assert.equal(say("প্রতি মাসে কাটা হবে: SAR 650 (৬৫%)"), nfc("প্রতি মাসে কাটা হবে, ছয়শো পঞ্চাশ রিয়াল, পঁয়ষট্টি শতাংশ।"));
  assert.equal(say("OMR 20.000"), "বিশ রিয়াল।"); // three decimals: twenty, not twenty thousand
  assert.equal(say("OMR 20.500"), nfc("বিশ দশমিক পাঁচ রিয়াল।"));
  assert.equal(say("25,000 টাকা"), "পঁচিশ হাজার টাকা।");
  assert.equal(say("BD 120"), "একশো বিশ দিনার।");
  assert.equal(say("US$4.10 ও S$ 90"), "চার দশমিক এক ডলার ও নব্বই সিঙ্গাপুর ডলার।");
});

test("percent, ranges, dates, ordinals, sections and phone numbers", () => {
  assert.equal(say("বেতনের ৫০%-এর বেশি"), "বেতনের পঞ্চাশ শতাংশের বেশি।");
  assert.equal(say("৮-১০ ঘণ্টা"), "আট থেকে দশ ঘণ্টা।");
  assert.equal(say("2026-12-24"), "চব্বিশ ডিসেম্বর দুই হাজার ছাব্বিশ।");
  assert.equal(say("১৫/০৩/২০২৬"), "পনেরো মার্চ দুই হাজার ছাব্বিশ।");
  assert.equal(say("৩য় ধারা"), nfc("তৃতীয় ধারা।"));
  assert.equal(say("ধারা ১৪১(২)"), "ধারা একশো একচল্লিশ এর দুই।");
  assert.equal(say("হটলাইন ১৬১৩৫"), "হটলাইন এক ছয় এক তিন পাঁচ।".normalize("NFC"));
  assert.equal(say("Employment Act 1955"), "এমপ্লয়মেন্ট অ্যাক্ট উনিশশো পঞ্চান্ন।".normalize("NFC"));
  assert.equal(say("নোটিশ ১২০ দিন"), "নোটিশ একশো বিশ দিন।");
  assert.ok(say(`নম্বর ${"1,".repeat(500)}1`).startsWith("নম্বর এক এক এক")); // no number is too long to read
});

test("the names of laws: a year is a year, 14/2004 is no choice and 75-1 no range", () => {
  assert.equal(say("কাতারের শ্রম আইন (আইন ১৪/২০০৪) · অনুচ্ছেদ ৫৭"), "কাতারের শ্রম আইন, আইন চৌদ্দ বাই দুই হাজার চার, অনুচ্ছেদ সাতান্ন।");
  assert.equal(say("ধারা ৭৫-১"), "ধারা পঁচাত্তর এর এক।");
  assert.equal(say("অভিবাসী শ্রমিক কনভেনশন ১৯৯০"), "অভিবাসী শ্রমিক কনভেনশন উনিশশো নব্বই।");
  assert.equal(say("শ্রম প্রটোকল ২০১৪"), "শ্রম প্রটোকল দুই হাজার চৌদ্দ।"); // "প্রটোকল" ends in "কল", but 2014 is no phone number
  assert.equal(say("অনুচ্ছেদ ৬(a) · অংশ A.১"), "অনুচ্ছেদ ছয় এর এ, অংশ এ এক।".normalize("NFC"));
});

test("short forms are said in full, and only where they are short forms", () => {
  assert.equal(say("মো. রহিম, বেঙ্গল নিটওয়্যার লি."), nfc("মোহাম্মদ রহিম, বেঙ্গল নিটওয়্যার লিমিটেড।"));
  assert.equal(say("শর্তগুলি. রোড."), nfc("শর্তগুলি. রোড।"));
  assert.equal(pieces("Sinar Plastik Sdn. Bhd. এর কাছে।").length, 1); // no sentence ends at "Sdn."
  assert.equal(say("পাসপোর্ট নং [PASSPORT_1]"), "পাসপোর্ট নম্বর।");
});

test("Latin words are said, never skipped", () => {
  assert.equal(say("BMET ছাড়পত্র নিন"), nfc("বিএমইটি ছাড়পত্র নিন।"));
  assert.equal(say("GDPR মানদণ্ড"), "জিডিপিআর মানদণ্ড।");
  assert.equal(say("WhatsApp-এ পাঠান"), nfc("হোয়াটসঅ্যাপ এ পাঠান।"));
  assert.equal(say("[NAME_1] সই করবেন"), "নাম সই করবেন।"); // what the privacy shield left
  assert.ok(say("Jalan Ampang").length > 8);
});

test("only the voice's own characters come out, and every text ends", () => {
  const known = new Set(ALPHABET);
  for (const t of ["মূল্য ৭৯% — “ঠিক” আছে… (হ্যাঁ)", "র‍্যাব; পুলিশ/আদালত", "ঢ় ড় য় ৎ ঃ ঁ", "Ünïcode ☎ 📄 বাংলা", "a/b বা ক+খ = গ"]) {
    const out = speakable(t);
    assert.ok([...out].every((c) => known.has(c)), out);
    assert.match(out, /[।?!,]$/);
    assert.ok(!/ {2}|,,|^[ ,]| [,।]/.test(out), out);
    assert.ok(toIds(out).ids.every((n) => Number.isInteger(n) && n >= 0 && n < 86));
  }
  for (const nothing of ["", " ", "...", "—", "৷", "()", "📄"]) assert.equal(speakable(nothing), "", nothing);
  assert.equal(ALPHABET.length, 86);
  const { ids, lead } = toIds("আমি");
  assert.deepEqual(ids.slice(lead), [3, 8, 3, 42, 3, 52, 3]); // what comes before is the lead-in: a word here, a comma before a long sentence
  assert.deepEqual([lead, toIds("আমি ".repeat(10)).lead], [14, 4]);
});

const LETTER =
  "প্রিয় বিক্রেতা, আমাদের চুক্তির নিম্নলিখিত ধারা গুলো সংশোধনের অনুরোধ করছি: (১) পোস্ট‑টার্মিনেশন নন‑কম্পিট ধারা বাতিল করে গোপনীয়তা ও গ্রাহক ডেটা নন‑সোলিসিটেশন ধারা যুক্ত করুন; " +
  "(২) স্থায়ী কর্মীর জন্য নোটিশ সময় ১২০ দিন করুন; (৩) মাতৃত্বকালীন ছুটি ১১২ দিন করুন। আপনার সহযোগিতার জন্য ধন্যবাদ। বিনীত, [সাপ্লায়ার প্রতিনিধির নাম]";

test("pieces: a numbered letter is read item by item, and starts with something short", () => {
  assert.deepEqual(pieces(LETTER, true).map(say), [
    "প্রিয় বিক্রেতা,", "আমাদের চুক্তির নিম্নলিখিত ধারা গুলো সংশোধনের অনুরোধ করছি।",
    "এক, পোস্ট টার্মিনেশন নন কম্পিট ধারা বাতিল করে গোপনীয়তা ও গ্রাহক ডেটা নন সোলিসিটেশন ধারা যুক্ত করুন।",
    "দুই, স্থায়ী কর্মীর জন্য নোটিশ সময় একশো বিশ দিন করুন।", "তিন, মাতৃত্বকালীন ছুটি একশো বারো দিন করুন।",
    "আপনার সহযোগিতার জন্য ধন্যবাদ।", "বিনীত, সাপ্লায়ার প্রতিনিধির নাম।",
  ].map(nfc));
});

test("pieces: a long sentence is cut into even parts, nothing lost and no word alone", () => {
  const long = `${"পাসপোর্ট হস্তান্তর ও রিক্রুটমেন্ট ফি কাটা এবং অভিযোগের অধিকার সীমাবদ্ধ করা ".repeat(6).trim()} বাদ দিন।`;
  const out = pieces(long);
  assert.ok(out.length > 2);
  assert.ok(out.every((p) => p.length <= 141 && p.length > 30), out.map((p) => p.length).join());
  assert.equal(out.join(" ").replace(/,/g, ""), long);
  const oneWord = "ক".repeat(400); // no space to cut at
  assert.equal(pieces(oneWord).join("").replace(/,/g, ""), oneWord);
  assert.deepEqual(pieces("RM 4.10 দিন। মূল্য 1.5 গুণ"), ["RM 4.10 দিন।", "মূল্য 1.5 গুণ"]); // a decimal point ends nothing
});

test("keys: the same text has the same name, a changed one another", () => {
  assert.equal(voiceKey(speakable("BMET ছাড়পত্র")), voiceKey(speakable("BMET ছাড়পত্র".normalize("NFD"))));
  assert.notEqual(voiceKey("ক।"), voiceKey("খ।"));
  assert.match(voiceKey("ক।"), /^[a-z0-9]{14}$/);
  const many = new Set(Array.from({ length: 20000 }, (_, n) => voiceKey(speakable(`বেতন RM ${n}`))));
  assert.equal(many.size, 20000);
});

test("a sentence as sound: silence cut, one loudness, no click, and a pause after it", () => {
  const rate = 22050;
  const wave = (volume) => Float32Array.from({ length: rate * 2 }, (_, i) => (i > rate / 2 && i < rate * 1.5 ? volume * Math.sin(i / 9) : 0)); // 1 s of sound between two silences
  const [soft, loud] = [polish(wave(0.05), 0.5), polish(wave(0.9), 0.5)];
  assert.ok(Math.abs(soft.length / rate - 1.58) < 0.01); // the sound, a little air on both sides, the pause
  assert.ok(soft.every((v, i) => Math.abs(v - loud[i]) < 40));
  assert.ok(Math.max(...loud) < 32000);
  assert.ok(Math.abs(loud[0]) < 100 && loud.subarray(-rate / 2).every((v) => v === 0));
  assert.throws(() => polish(new Float32Array(rate), 0.5));
});

test("the lead-in is never heard, and the sentence after it is whole", () => {
  const lengths = Float32Array.of(30, 10, 20, 60); // frames: a word and the rest after it, a comma, and the sentence
  const wave = Float32Array.from({ length: 120 * 256 }, (_, i) => (i < 40 * 256 || i >= 60 * 256 ? 0.5 : 0.001) * Math.sin(i / 9));
  const rest = withoutLead(wave, lengths, 3);
  assert.ok(rest.length >= 60 * 256 && rest.length <= 60 * 256 + 2205, `${rest.length}`);
  assert.ok(rest.subarray(0, rest.length - 60 * 256).every((x) => Math.abs(x) <= 0.001));
});

test("a card is read line by line, a letter starts soon", () => {
  assert.deepEqual(toPieces(["বিপদ কী", "RM 550 / মাস"]).map((p) => nfc(p.spoken)), ["বিপদ কী।", "মাসে পাঁচশো পঞ্চাশ রিঙ্গিত।"].map(nfc));
  assert.ok(toPieces([LETTER], true)[0].spoken.length < 60);
});
