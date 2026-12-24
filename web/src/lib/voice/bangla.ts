/**
 * Text the Bangla voice can say (spec 39). Its alphabet has no Latin letters, no ৭ and no ৯, and it skips what it does not
 * know without a word, so "RM 1,700" would be read as nothing at all. Everything here is a pure function: the browser, the
 * speaking route and the recorder must cut and spell a text the same way, or a recorded sentence is never found again.
 */

/** The voice's own alphabet, in its order: the place in this list is the number the model takes. */
export const ALPHABET = [
  "<PAD>", "।", "<BOS>", "<BLNK>",
  ..."ঁংঃঅআইঈউঊঋএঐওঔকখগঘঙচছজঝঞটঠডঢণতথদধনপফবভমযরলশষসহ",
  "\u09bc", "\u09be", "\u09bf", "\u09c0", "\u09c1", "\u09c2", "\u09c3", "\u09c7", "\u09c8", "\u09cb", "\u09cc", "\u09cd", "\u09ce", "\u09d7",
  "\u09dc", "\u09dd", "\u09df", // ড় ঢ় য় as one character each
  ..."০১২৩৪৫৬৮", "\u200c", "—", "‘", "’",
  ..."।.?-!|, ".slice(1),
];
const BLANK = 3;
const ID = new Map(ALPHABET.map((c, i) => [c, i]));

const UNDER_100 = (
  "শূন্য এক দুই তিন চার পাঁচ ছয় সাত আট নয় দশ এগারো বারো তেরো চৌদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ বিশ একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আটাশ ঊনত্রিশ " +
  "ত্রিশ একত্রিশ বত্রিশ তেত্রিশ চৌত্রিশ পঁয়ত্রিশ ছত্রিশ সাঁইত্রিশ আটত্রিশ ঊনচল্লিশ চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ ছেচল্লিশ সাতচল্লিশ আটচল্লিশ ঊনপঞ্চাশ " +
  "পঞ্চাশ একান্ন বায়ান্ন তিপ্পান্ন চুয়ান্ন পঞ্চান্ন ছাপ্পান্ন সাতান্ন আটান্ন ঊনষাট ষাট একষট্টি বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি আটষট্টি ঊনসত্তর " +
  "সত্তর একাত্তর বাহাত্তর তিয়াত্তর চুয়াত্তর পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর ঊনআশি আশি একাশি বিরাশি তিরাশি চুরাশি পঁচাশি ছিয়াশি সাতাশি অষ্টাশি ঊননব্বই " +
  "নব্বই একানব্বই বিরানব্বই তিরানব্বই চুরানব্বই পঁচানব্বই ছিয়ানব্বই সাতানব্বই আটানব্বই নিরানব্বই"
).split(" ");

const ORDINALS: Record<string, string> = {
  "1ম": "প্রথম", "2য়": "দ্বিতীয়", "3য়": "তৃতীয়", "4র্থ": "চতুর্থ", "5ম": "পঞ্চম", "6ষ্ঠ": "ষষ্ঠ", "7ম": "সপ্তম", "8ম": "অষ্টম", "9ম": "নবম", "10ম": "দশম",
};
const MONTHS = "জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর".split(" ");

/** How contracts write money, and what a worker calls it. Longer signs first, so "US$" is not read as "$". */
const MONEY: [string, string][] = [
  ["US\\$|USD|\\$", "ডলার"], ["S\\$|SGD", "সিঙ্গাপুর ডলার"], ["MYR|RM", "রিঙ্গিত"], ["SAR|S\\.R\\.?|SR|QAR|QR|OMR|RO", "রিয়াল"], ["AED|DHS?|Dhs?", "দিরহাম"],
  ["KWD|KD|BHD|B\\.D\\.?|BD|JOD|JD", "দিনার"], ["MVR|Rf", "রুফিয়া"], ["BDT|T[Kk]\\.?|৳", "টাকা"], ["EUR|€", "ইউরো"], ["GBP|£", "পাউন্ড"], ["INR|₹", "রুপি"],
];

/** Latin words Jukti's Bangla texts really use. An acronym that is not here is spelled letter by letter. */
const WORDS: Record<string, string> = {
  whatsapp: "হোয়াটসঅ্যাপ", imo: "ইমো", email: "ইমেইল", online: "অনলাইন", website: "ওয়েবসাইট", app: "অ্যাপ", photo: "ছবি", word: "ওয়ার্ড", visa: "ভিসা", iqama: "ইকামা", passport: "পাসপোর্ট",
  agency: "এজেন্সি", agent: "এজেন্ট", company: "কোম্পানি", employer: "নিয়োগকর্তা", worker: "কর্মী", contract: "চুক্তি", salary: "বেতন", overtime: "ওভারটাইম", basic: "বেসিক",
  ticket: "টিকিট", levy: "লেভি", permit: "পারমিট", work: "ওয়ার্ক", labour: "লেবার", labor: "লেবার", law: "ল", act: "অ্যাক্ট", employment: "এমপ্লয়মেন্ট", section: "ধারা", article: "ধারা",
  art: "ধারা", clause: "ধারা", regulation: "রেগুলেশন", order: "অর্ডার", rules: "রুলস", no: "নম্বর", and: "ও", or: "বা", of: "অব", the: "", month: "মাস", day: "দিন", year: "বছর",
  bond: "বন্ড", bank: "ব্যাংক", force: "ফোর্স", majeure: "মেজার", malaysia: "মালয়েশিয়া", saudi: "সৌদি", arabia: "আরব", qatar: "কাতার", oman: "ওমান", kuwait: "কুয়েত",
  bahrain: "বাহরাইন", singapore: "সিঙ্গাপুর", maldives: "মালদ্বীপ", uae: "আমিরাত", bangladesh: "বাংলাদেশ", dhaka: "ঢাকা", jukti: "যুক্তি",
  forced: "ফোর্সড", practices: "প্র্যাকটিসেস", right: "রাইট", to: "টু", in: "ইন", organise: "অর্গানাইজ", protection: "প্রোটেকশন", against: "এগেইনস্ট", anti: "অ্যান্টি", union: "ইউনিয়ন",
  discrimination: "ডিসক্রিমিনেশন", export: "এক্সপোর্ট", processing: "প্রসেসিং", zones: "জোনস", due: "ডিউ", diligence: "ডিলিজেন্স", top: "টপ", glove: "গ্লাভ", corporation: "করপোরেশন",
  ltd: "লিমিটেড", limited: "লিমিটেড", pvt: "প্রাইভেট", private: "প্রাইভেট", sdn: "সেন্ডিরিয়ান", bhd: "বেরহাদ", berhad: "বেরহাদ", overseas: "ওভারসিজ", international: "ইন্টারন্যাশনাল", al: "আল",
};
const LETTERS = Object.fromEntries(
  "এ বি সি ডি ই এফ জি এইচ আই জে কে এল এম এন ও পি কিউ আর এস টি ইউ ভি ডব্লিউ এক্স ওয়াই জেড".split(" ").map((name, i) => [String.fromCharCode(65 + i), name]),
);
/** Written short, said in full; and a point that ends no sentence, as in "Sdn. Bhd.", goes. */
const SHORT: Record<string, string> = { "মো.": "মোহাম্মদ", "মোঃ": "মোহাম্মদ", "ড.": "ডক্টর", "লি.": "লিমিটেড", "লিঃ": "লিমিটেড", "নং": "নম্বর" };
const unshorten = (text: string) =>
  text
    .replace(/(?<![\u0980-\u09ff])(?:মো\.|মোঃ|ড\.|লি\.|লিঃ|নং)(?![\u0980-\u09ff])/g, (w) => SHORT[w])
    .replace(/\b(Sdn|Bhd|Ltd|Pvt|Co|Inc|No|Art|Mr|Mrs|Ms|Md)\.(?=[ ,])/g, "$1");
/** What stands in a result where the privacy shield took something out, e.g. [PASSPORT_1]. */
const HIDDEN: Record<string, string> = { NAME: "নাম", PASSPORT: "পাসপোর্ট নম্বর", PHONE: "ফোন নম্বর", EMAIL: "ইমেইল", ADDRESS: "ঠিকানা", NID: "পরিচয়পত্র নম্বর", ACCOUNT: "অ্যাকাউন্ট নম্বর" };

/** 1700 -> "এক হাজার সাতশো" */
export function numberWords(n: number): string {
  if (n < 100) return UNDER_100[n];
  const out: string[] = [];
  let rest = n;
  for (const [size, name] of [[10_000_000, "কোটি"], [100_000, "লাখ"], [1_000, "হাজার"]] as const) {
    if (rest >= size) out.push(numberWords(Math.floor(rest / size)), name);
    rest %= size;
  }
  if (rest >= 100) out.push(`${UNDER_100[Math.floor(rest / 100)]}শো`);
  if (rest % 100) out.push(UNDER_100[rest % 100]);
  return out.join(" ");
}

/** A written number ("1,200", "4.10", "20.000") in words. A long number without commas is a phone number: digit by digit. */
function written(raw: string): string {
  const [whole, part = ""] = raw.replace(/,/g, "").split(".");
  if (whole.length > 12 || (!raw.includes(",") && (whole.length > 6 || (whole.length > 1 && whole[0] === "0")))) return digits(whole);
  const cents = part.replace(/0+$/, "");
  return numberWords(+whole) + (cents ? ` দশমিক ${digits(cents)}` : "");
}

const value = (raw: string) => +raw.replace(/,/g, "");
const digits = (n: string) => [...n].map((d) => UNDER_100[+d]).join(" ");

/** 1955 is said "উনিশশো পঞ্চান্ন", not "এক হাজার নয়শো পঞ্চান্ন". */
function year(raw: string): string {
  const n = +raw;
  if (n < 1100 || n > 1999) return numberWords(n);
  return `${UNDER_100[Math.floor(n / 100)]}শো${n % 100 ? ` ${UNDER_100[n % 100]}` : ""}`;
}

/** A Latin word: from the list, spelled out when it is an acronym, else sounded out roughly. */
function latin(word: string): string {
  const known = WORDS[word.toLowerCase()];
  if (known !== undefined) return known;
  if (word.length === 1 || (word === word.toUpperCase() && word.length <= 6)) return [...word.toUpperCase()].map((c) => LETTERS[c]).join("");
  return soundOut(word.toLowerCase().replace(/c(?=[eiy])/g, "s").replace(/ight/g, "ait").replace(/y(?![aeiou])/g, "i").replace(/([b-df-hj-np-tv-z])\1/g, "$1"));
}

const CONSONANTS: [string, string][] = [
  ["tion", "শন"], ["sh", "শ"], ["ch", "চ"], ["th", "থ"], ["ph", "ফ"], ["kh", "খ"], ["gh", "ঘ"], ["ck", "ক"], ["ng", "ং"], ["b", "ব"], ["c", "ক"], ["d", "ড"], ["f", "ফ"], ["g", "গ"], ["h", "হ"], ["j", "জ"],
  ["k", "ক"], ["l", "ল"], ["m", "ম"], ["n", "ন"], ["p", "প"], ["q", "ক"], ["r", "র"], ["s", "স"], ["t", "ট"], ["v", "ভ"], ["w", "ওয়"], ["x", "ক্স"], ["y", "ইয়"], ["z", "জ"],
];
const VOWELS: [string, string, string][] = [
  ["ee", "ই", "\u09bf"], ["oo", "উ", "\u09c1"], ["ai", "এ", "\u09c7"], ["ou", "আউ", "\u09be\u0989"], ["a", "আ", "\u09be"], ["e", "এ", "\u09c7"], ["i", "ই", "\u09bf"], ["o", "ও", "\u09cb"], ["u", "আ", "\u09be"],
];
function soundOut(word: string): string {
  let out = "";
  let afterConsonant = false;
  for (let i = 0; i < word.length; ) {
    const c = CONSONANTS.find(([k]) => word.startsWith(k, i));
    const v = VOWELS.find(([k]) => word.startsWith(k, i));
    if (v && !(c && c[0].length > v[0].length)) {
      if (!(v[0] === "e" && i === word.length - 1 && out)) out += afterConsonant ? v[2] : v[1]; // a last "e" is silent
      afterConsonant = false;
      i += v[0].length;
    } else if (c) {
      out += (afterConsonant && /^[rl]/.test(c[0]) ? "\u09cd" : "") + c[1]; // "pr", "gl": one sound
      afterConsonant = c[1] !== "ং";
      i += c[0].length;
    } else i++;
  }
  return out;
}

const NUM = "\\d+(?:,\\d+)*(?:\\.\\d+)?";
const amount = new RegExp(`(?<![A-Za-z])(${MONEY.map(([k]) => k).join("|")})[ ]?(${NUM})(?![\\d%])`, "g");
const amountAfter = new RegExp(`(${NUM})[ ]?(${MONEY.map(([k]) => k).join("|")})(?![A-Za-z])`, "g");
const moneyName = (sign: string) => MONEY.find(([k]) => new RegExp(`^(?:${k})$`).test(sign))![1];
const money = (n: string, sign: string) => `${written(n)} ${moneyName(sign)}`;

/** The text as the voice takes it: Bangla words, spaces and . ? ! , । only. Empty when nothing in it can be said. */
export function speakable(text: string): string {
  let t = unshorten(text.normalize("NFC"))
    .replace(/[\u200b-\u200d\u2060\ufeff]/g, "")
    .replace(/[\u2010-\u2012\u2212]/g, "-")
    .replace(/[০-৯]/g, (d) => String(d.charCodeAt(0) - 0x9e6))
    .replace(/((?:নাম|নম্বর|ঠিকানা|ইমেইল|ফোন) ?:? ?)?\[([A-Z]+)_\d+\]/g, (_, named: string | undefined, kind: string) => named ?? HIDDEN[kind] ?? "")
    .replace(/["“”„'‘’`«»*_#[\]]/g, "");

  // money first, while the sign still stands beside its number; "RM 550 / মাস" is said "মাসে … রিঙ্গিত"
  t = t
    .replace(amount, (_, sign: string, n: string) => money(n, sign))
    .replace(amountAfter, (_, n: string, sign: string) => money(n, sign))
    .replace(/([^.,;।:]+?) ?\/ ?(মাস|দিন|সপ্তাহ|বছর|ঘণ্টা)(?![\u0980-\u09ff])/g, (_, what: string, per: string) => `${per}${per === "ঘণ্টা" ? "য়" : "ে"} ${what.trim()}`);

  t = t
    .replace(/(\d{4})-(\d{2})-(\d{2})/g, (all, y: string, m: string, d: string) => (MONTHS[+m - 1] ? `${numberWords(+d)} ${MONTHS[+m - 1]} ${year(y)}` : all))
    .replace(/\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b/g, (all, d: string, m: string, y: string) => (MONTHS[+m - 1] ? `${numberWords(+d)} ${MONTHS[+m - 1]} ${year(y)}` : all))
    .replace(/(\d+)(ম|য়|র্থ|ষ্ঠ)(?![\u0980-\u09ff])/g, (all, n: string, end: string) => ORDINALS[n + end] ?? all)
    .replace(new RegExp(`(${NUM}) ?%(?:-?(এর|র|এ)(?![\u0980-\u09ff]))?`, "g"), (_, n: string, end?: string) => `${written(n)} শতাংশ${end === "এ" ? "ে" : end ? "ের" : ""}`)
    .replace(new RegExp(`(${NUM}) ?[-–—] ?(?=(${NUM}))`, "g"), (_, a: string, b: string) => `${a} ${/^0\d/.test(a) ? "" : value(a) < value(b) ? "থেকে" : "এর"} `) // 8-10 hours, but section 75-1 and phone 02-…
    .replace(/(\d) ?\/ ?(?=\d)/g, "$1 বাই ") // Law 14/2004
    .replace(/(?<![\u0980-\u09ff])((?:হটলাইন|হেল্পলাইন|ফোন|মোবাইল|কল(?![\u0980-\u09ff]))[^\d.।]{0,12})\+?(\d{3,})/g, (_, before: string, n: string) => before + digits(n))
    .replace(/\+(?=\d)/g, "")
    .replace(/(\d)(?=[A-Za-z])/g, "$1 ")
    .replace(/([\dA-Z])\((\d+|[a-z])\)/g, "$1 এর $2") // section 141(2)
    .replace(/([A-Za-z])\.(?=\d)/g, "$1 ") // part A.1
    .replace(/(^|[\s;:।])\(?([\dক-হ]{1,2})[).](?=\s)/g, "$1$2, ") // the "(১)" or "১." an item starts with
    .replace(/(?<![\d.,])1[1-9]\d\d(?![.,]?\d)/g, year) // four digits that neither a comma nor a currency makes an amount
    .replace(new RegExp(NUM, "g"), (n) => written(n))
    .replace(/[A-Za-z]+/g, latin);

  t = t
    .replace(/[&+]/g, " ও ")
    .replace(/ ?\/ ?/g, " বা ")
    .replace(/(?<=[\u0980-\u09ff])-(?=[\u0980-\u09ff])/g, " ")
    .replace(/…/g, ".")
    .replace(/[)\s]+$/, "") // a bracket that closes the text is no pause
    .replace(/[():;·•→|–—-]/g, ",")
    .replace(/\s+/g, " ")
    // the voice knows ড় ঢ় য় as one character; normal text stores each as two
    .replace(/\u09a1\u09bc/g, "\u09dc").replace(/\u09a2\u09bc/g, "\u09dd").replace(/\u09af\u09bc/g, "\u09df");
  t = [...t].filter((c) => ID.has(c)).join("");
  t = t
    .replace(/ +/g, " ")
    .replace(/ (?=[,.?!।])/g, "")
    .replace(/,+(?=[.?!।])|(?<=[.?!।,]),+/g, "")
    .replace(/^[ ,.?!।]+| +$/g, "")
    .replace(/,(?=[^ ])/g, ", ")
    .replace(/\.$/, "।")
    .replace(/(?<![।?!,])$/, "।"); // without an end mark the voice swallows the last sound
  return /[\u0985-\u09b9\u09dc-\u09df]/.test(t) ? t : "";
}

/**
 * What is said before a sentence and cut off again (engine.ts). From a standing start the voice swallows the first sound:
 * speech recognisers wrote "বিপদ কী" down as "এই তোস কি". A long sentence comes out whole after a comma, a short one only
 * after a word.
 */
const leadIn = (spoken: string) => (spoken.length < 30 ? "শুনুন। " : ", ");

/** The numbers the model takes: each character's place in the alphabet, with a blank around every one. The first `lead` are the lead-in. */
export function toIds(spoken: string): { ids: number[]; lead: number } {
  const lead = leadIn(spoken);
  const ids = [BLANK];
  for (const c of lead + spoken) ids.push(ID.get(c)!, BLANK);
  return { ids, lead: lead.length * 2 };
}

const LONGEST = 140; // letters: about 10 seconds of speech, and 6 seconds of work for the server
const QUICK = [60, 90];

/**
 * A text as the pieces that are spoken one after another: its sentences, and the parts of a sentence too long to make in
 * one go, cut at a comma or a joining word. `quickStart` keeps the first two short: a long letter then starts soon, and
 * the server has each next piece ready in time.
 */
export function pieces(text: string, quickStart = false): string[] {
  const sentences = unshorten(text)
    .replace(/\s*;\s*|:\s+(?=\(?[\d০-৯]{1,2}[).])/g, "।\n") // a numbered list written as one sentence
    .split(/(?<=[।?!])\s*|(?<=[^\d০-৯\s]\.)\s+|\n+/)
    .map((s) => s.trim())
    .filter((s) => /[\u0980-\u09ffA-Za-z\d]/.test(s));
  const out: string[] = [];
  for (const sentence of sentences) {
    let rest = sentence;
    const limit = () => (quickStart && QUICK[out.length]) || LONGEST;
    while (rest.length > limit()) {
      const at = cut(rest, limit());
      out.push(rest.slice(0, at).trim().replace(/(?<!,)$/, ",")); // the comma keeps the voice up: more is coming
      rest = rest.slice(at).trim();
    }
    if (rest) out.push(rest);
  }
  return out;
}

/** Where to cut a long sentence: a comma, else a word that joins clauses, else a space, near equal parts so no word ends up alone. */
function cut(s: string, limit: number): number {
  const goal = limit === QUICK[0] ? limit : s.length / Math.ceil(s.length / limit);
  const least = limit === QUICK[0] ? 10 : goal / 2;
  for (const where of [/, ?/g, / (?=(?:এবং|কিন্তু|অথবা|যাতে|কারণ|তাই) )/g, / /g]) {
    const at = [...s.matchAll(where)].map((m) => m.index + (m[0][0] === "," ? 1 : 0)).filter((i) => i >= least && i <= limit);
    if (at.length) return at.reduce((best, i) => (Math.abs(i - goal) < Math.abs(best - goal) ? i : best));
  }
  return limit;
}

/** Seconds of silence after a piece. The voice itself rests 0.3 s at a comma, so where a sentence was cut it does the same. */
export const pauseAfter = (spoken: string) => (spoken.endsWith(",") ? 0.25 : 0.5);

/** A short name for a piece of speech, the same in the browser and on the server: what a recording is filed under. */
export function voiceKey(spoken: string): string {
  let a = 0x811c9dc5; // FNV-1a, twice with different starts: 64 bits are plenty for a few thousand sentences
  let b = 0x01000193;
  for (const c of spoken) {
    const n = c.codePointAt(0)!;
    a = Math.imul(a ^ n, 0x01000193);
    b = Math.imul(b ^ n, 0x5bd1e995);
    b ^= b >>> 13;
  }
  return (a >>> 0).toString(36).padStart(7, "0") + (b >>> 0).toString(36).padStart(7, "0");
}

export interface Piece {
  /** the name a recording of it is filed under, and what the speaking route is asked for */
  key: string;
  spoken: string;
}

/** The lines of a text as what is really said, piece by piece. */
export const toPieces = (lines: string[], quickStart = false): Piece[] =>
  lines
    .flatMap((line, i) => pieces(line, quickStart && i === 0))
    .map(speakable)
    .filter(Boolean)
    .map((spoken) => ({ key: voiceKey(spoken), spoken }));
