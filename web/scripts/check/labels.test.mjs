// The label helpers (spec 36), run straight from the TypeScript source, as case_room.test.mjs does (npm test).

import { test } from "node:test";
import assert from "node:assert/strict";
import {
  amountChars, benchAgrees, benchWords, bnDigits, clauseName, clauseRefs, clauseShort, disputes, latinDigits, memoCitations, memoCitationsLine, parseAmount,
} from "../../src/lib/labels.ts";

const doc = (...texts) => texts.map((text, i) => ({ id: `C${i + 1}`, index: i, text }));
const names = (clauses, lang) => [...clauseRefs(clauses).values()].map((r) => clauseShort(r, lang));

test("digits: both scripts in, one number out", () => {
  assert.equal(bnDigits("RM 1,250"), "RM ১,২৫০");
  assert.equal(latinDigits("২৫০০"), "2500");
  assert.equal(amountChars("২,৫০০ টাকা/-"), "২,৫০০");
  assert.equal(amountChars("abc"), "");
  assert.equal(parseAmount("২,৫০০"), 2500);
  assert.equal(parseAmount(" 1200.50 "), 1200.5);
  assert.equal(parseAmount("০"), 0);
  for (const bad of ["", " ", ".", "1.2.3", "12a"]) assert.equal(parseAmount(bad), null, bad);
});

test("clauses: the contract's own number, never the position in the list", () => {
  const c = doc("EMPLOYMENT CONTRACT\n\nBetween A and B", "1. Position and Term. x", "2. Salary. x", "৩. কর্মী", "৪। কর্মী");
  assert.deepEqual(names(c), ["opening", "1", "2", "3", "4"]);
  assert.deepEqual(names(c, "bn"), ["শুরুর অংশ", "১", "২", "৩", "৪"]);
  assert.equal(clauseName(clauseRefs(c).get("C2")), "Clause 1");
  assert.equal(clauseName(clauseRefs(c).get("C3"), "bn"), "ধারা ২");
  assert.equal(clauseName(clauseRefs(c).get("C1")), "Opening part");
  assert.equal(clauseShort(undefined), "opening");
});

test("clauses: a number used in two parts names its part, any other stays short", () => {
  const c = doc("PART A - SUPPLY AGREEMENT\n\nBetween", "1. Products. x", "7. Non-Compete. x", "PART B - APPOINTMENT LETTER", "1. Appointment. x", "2. Hours. x");
  assert.deepEqual(names(c), ["Part A", "Part A · 1", "7", "Part B", "Part B · 1", "2"]);
  assert.equal(clauseName(clauseRefs(c).get("C5")), "Clause 1 · Part B");
  assert.equal(clauseName(clauseRefs(c).get("C5"), "bn"), "ধারা ১ · অংশ B");
});

test("clauses: sub-clauses, schedules, and the rest of a clause that was cut", () => {
  const c = doc("PART 4 - PAY", "4.4 Deductions. x", "and a second piece of the same clause", "SCHEDULE 4 - CODE", "4.4 Smoking. x", "4.10 Drugs. x");
  assert.deepEqual(names(c), ["Part 4", "Part 4 · 4.4", "Part 4 · 4.4", "Schedule 4", "Schedule 4 · 4.4", "4.10"]);
});

test("clauses: a paper with no numbers falls back to the position", () => {
  assert.deepEqual(names(doc("Dear Mr Karim", "Your salary is", "Yours")), ["1", "2", "3"]);
});

const op = (verdict, severity) => ({ verdict, severity, persona: "happy" });
const bench = (opinions, more = {}) => ({ opinions, majority_severity: "high", vote: "1–2", agreement: "unanimous", human_review: true, ...more });

test("bench: the tally counts verdicts only", () => {
  const b = bench([op("supports", "critical"), op("supports", "medium"), op("supports", "high")]);
  assert.deepEqual(benchWords(b), { verdict: "Supports 3–0", severity: "High", votes: "Medium, High, Critical" });
  assert.deepEqual(benchWords(b, "bn"), { verdict: "৩–০ ভোটে সমর্থিত", severity: "উচ্চ", votes: "মাঝারি, উচ্চ, সংকটজনক" });
  assert.equal(benchWords(bench([op("supports", "high"), op("neutral", "high"), op("supports", "high")])).verdict, "Supports 2–1");
  assert.equal(benchWords(bench([op("supports", "high"), op("supports", "high")], { no_opinion: ["Sunny"] })).verdict, "Supports 2–0 (1 no opinion)");
  assert.deepEqual(benchWords(bench([op("supports", "high"), op("neutral", "high"), op("contradicts", "high")])), { verdict: "Split 1–1–1", severity: "not supported", votes: null });
  assert.equal(benchWords(bench([op("supports", "high")], { quorum: false })).severity, null);
  assert.deepEqual(benchAgrees(b), { law: true, severity: false });
  assert.deepEqual(benchAgrees(bench([op("supports", "high")], { quorum: false })), { law: false, severity: false });
});

test("disputes: only risks still in the memo, the law before the severity", () => {
  const risk = (id, b, status = "confirmed") => ({ id, status, bench: b });
  const list = disputes([
    risk("R1", bench([op("supports", "high"), op("supports", "medium"), op("supports", "high")])),
    risk("R2", bench([op("supports", "high"), op("neutral", "high"), op("supports", "high")])),
    risk("R3", bench([op("supports", "high"), op("supports", "medium"), op("supports", "high")]), "dropped"),
    risk("R4", bench([op("supports", "high"), op("supports", "high"), op("supports", "high")], { human_review: false })),
    risk("R5", null),
    risk("R6", bench([op("supports", "high"), op("supports", "high")], { no_opinion: ["Grey"] })),
  ]);
  assert.deepEqual(list.map((d) => [d.risk.id, d.about, d.how]), [
    ["R2", "law", "2–1 on the law"],
    ["R1", "severity", "Medium · High · High"],
    ["R6", "other", "a judge gave no opinion"],
  ]);
});

test("memo citations: counted from the ledger, warnings named", () => {
  const row = (risk_id, citation_id, verdict) => ({ claim: { risk_id, citation_id }, verdict });
  const result = {
    memo: { issues: [{ risk_id: "R1", citation_ids: ["A", "B"] }, { risk_id: "R2", citation_ids: ["A"] }] },
    ledger: [row("R1", "A", "verified"), row("R1", "B", "partial"), row("R2", "A", "dropped"), row("R2", "A", "verified")],
  };
  assert.deepEqual(memoCitations(result), { cited: 3, passed: 2, warned: 1, pct: 100 });
  assert.equal(memoCitationsLine(memoCitations(result)), "3 of 3 citations hold up, 1 with a warning");
  // a citation no kept claim stands behind is never counted as holding up
  assert.equal(memoCitations({ ...result, ledger: result.ledger.slice(0, 1) }).pct, 33);
  assert.equal(memoCitations({ memo: { issues: [] }, ledger: [] }).pct, null);
});
