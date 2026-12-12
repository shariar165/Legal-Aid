// The Case Room's pure functions (spec 34.7), run straight from the TypeScript source:
//   node --experimental-strip-types --test scripts/check/case_room.test.mjs     (npm test)
// Fake mode never sends `rate_wait`, so the queue chip is proven here instead of in a Gate 3 state.

import { test } from "node:test";
import assert from "node:assert/strict";
import {
  benchCard, cacheChip, claimRows, clauseMarks, counts, heldBack, latest, pieces, queueChip, queueText, summaryLine,
} from "../../src/lib/caseRoom.ts";

const ev = (t, type, data = {}, agent = null, message = "") => ({ t, type, agent, message, data });
const wait = (t, seconds, model = "openai/gpt-oss-120b", provider = "groq") => ev(t, "rate_wait", { seconds, provider, model }, "Risk Analyst");
const queued = (t, ...ids) =>
  ev(t, "claims_queued", { claims: ids.map(([claim_id, citation_id, label]) => ({ claim_id, risk_id: claim_id.split(".")[0], citation_id, label })) }, "Citation Verifier");
const verdict = (t, type, claim_id, citation_id, gates) =>
  ev(t, type, { claim_id, risk_id: claim_id.split(".")[0], citation_id, gates }, "Citation Verifier", `${citation_id}: x`);
const PASS = { existence: "pass", fidelity: "pass", entailment: "pass", currency: "pass" };

test("queue chip: one wait counts down to the next call, then disappears", () => {
  const events = [wait(10, 18)];
  assert.deepEqual(queueChip(events, 10), { kind: "next", provider: "Groq", seconds: 18 });
  assert.equal(queueText(queueChip(events, 21.5)), "Free-tier queue · next Groq call in 7 s");
  assert.equal(queueChip(events, 28), null);
  assert.equal(queueChip([], 5), null);
});

test("queue chip: several open waits on one model read as a queue, with the model's short name", () => {
  const events = [wait(10, 20), wait(11, 20), wait(12, 20), wait(12, 5, "qwen/qwen3.8-27b")];
  assert.deepEqual(queueChip(events, 13), { kind: "waiting", count: 3, model: "gpt-oss-120b" });
  assert.equal(queueText(queueChip(events, 13)), "3 calls waiting on gpt-oss-120b");
  // OpenRouter is named as such
  assert.equal(queueChip([wait(0, 9, "x/y", "openrouter")], 1).provider, "OpenRouter");
});

test("cache chip: only when answers came from the cache", () => {
  const call = (cached) => ev(1, "llm_call", { cached }, "Risk Analyst", "groq/openai/gpt-oss-120b");
  assert.equal(cacheChip([call(false), call(false)]), null);
  assert.deepEqual(cacheChip([call(true), call(true), call(false)]), { cached: 2, total: 3 });
});

test("claim rows: queued, benched, verified; a Critic re-check replaces a dropped row", () => {
  const q = queued(5, ["R1.1", "BD-LA-2006-s27", "Labour Act 2006 · s.27"], ["R2.1", "BD-CA-1872-s27", "Contract Act 1872 · s.27"]);
  let rows = claimRows([q]);
  assert.deepEqual(rows.map((r) => [r.claimId, r.state, r.label]), [["R1.1", "checking", "Labour Act 2006 · s.27"], ["R2.1", "checking", "Contract Act 1872 · s.27"]]);
  assert.ok(Object.values(rows[0].gates).every((g) => g === "pending"));

  const bench = ev(6, "bench_opinion", { persona: "happy", verdict: "supports", severity: "medium", model: "m", claim_id: "R2.1", round: 1 }, "Virtual Bench");
  const drop = verdict(7, "claim_dropped", "R1.1", "BD-LA-2006-s27", { existence: "fail", fidelity: "skip", entailment: "skip", currency: "skip" });
  rows = claimRows([q, bench, drop]);
  assert.equal(rows[1].state, "bench");
  assert.equal(rows[0].state, "dropped");
  assert.equal(rows[0].failedGate, "existence");

  const healed = verdict(9, "claim_verified", "R1.1", "BD-LA-2006-s27", PASS);
  const ok = verdict(8, "claim_verified", "R2.1", "BD-CA-1872-s27", PASS);
  rows = claimRows([q, bench, drop, ok, healed]);
  assert.deepEqual(rows.map((r) => r.state), ["verified", "verified"]);
  assert.equal(rows.length, 2);
  // the procedural claims send claim events under risk "P" and never get a row
  const proc = ev(1, "claim_verified", { claim_id: "P1", risk_id: "P", citation_id: "BD-OEMA-2013-s20", gates: PASS }, "Citation Verifier");
  assert.equal(claimRows([proc]).length, 0);
});

test("held back: a dropped claim with its gate, and an invented citation", () => {
  const events = [
    queued(1, ["R1.1", "BD-LA-2006-s176", "Labour Act 2006 · s.176"]),
    verdict(2, "claim_dropped", "R1.1", "BD-LA-2006-s176", { existence: "fail" }),
    ev(3, "citation_rejected", { risk: "x", citation_id: "BD-EPZLA-2019-s94", label: "EPZ Labour Act 2019 · s.94", reason: "not returned by retrieval - cannot be cited" }, "Adversarial Counsel"),
    ev(4, "citation_rejected", { risk: "y", citation_id: "XX-MADE-UP-9", reason: "not returned by retrieval - cannot be cited" }, "Adversarial Counsel"),
  ];
  assert.deepEqual(heldBack(events), [
    { kind: "gate", gate: "existence", label: "Labour Act 2006 · s.176", reason: "not found, or does not apply to this contract" },
    { kind: "blocked", label: "EPZ Labour Act 2019 · s.94", reason: "cited from memory, not found by search" },
    // an older trace without a label (or an id naming cannot read) shows the id itself
    { kind: "blocked", label: "XX-MADE-UP-9", reason: "cited from memory, not found by search" },
  ]);
  assert.equal(counts(events).invented, 2);
});

test("bench card: the latest claim, round 2 replacing round 1, done at the ruling", () => {
  const op = (t, persona, verdict, severity, round = 1) =>
    ev(t, "bench_opinion", { persona, verdict, severity, model: "m", claim_id: "R2.1", round }, "Virtual Bench");
  const events = [queued(1, ["R2.1", "C", "Contract Act 1872 · s.27"]), op(2, "happy", "supports", "medium"), op(3, "proud", "neutral", "high"), op(4, "proud", "supports", "high", 2)];
  const card = benchCard(events);
  assert.equal(card.label, "Contract Act 1872 · s.27");
  assert.deepEqual(card.votes.proud, { verdict: "supports", severity: "high" });
  assert.equal(card.votes.gloomy, undefined);
  assert.equal(card.done, false);
  assert.equal(benchCard([...events, ev(5, "bench_ruling", { claim_id: "R2.1" }, "Virtual Bench")]).done, true);
});

test("counts, clause marks and placeholders", () => {
  const events = [
    ev(0, "start", { corpus_sections: 1157, filename: "rmg_epz.txt" }),
    ev(1, "agent_done", { clauses: 18 }, "Ingestion"),
    ev(2, "document", { clauses: [], identifiers: 5 }, "PII Shield"),
    ev(3, "risk_found", { risk_id: "R1", severity: "high", clause_ids: ["C2", "C5"] }, "Risk Analyst", "t"),
    ev(4, "risk_found", { risk_id: "R2", severity: "critical", clause_ids: ["C2"] }, "Risk Analyst", "t"),
  ];
  assert.deepEqual(counts(events), { clauses: 18, identifiers: 5, sections: 1157, risks: 2, claimsDone: 0, claimsTotal: 0, invented: 0 });
  assert.deepEqual(clauseMarks(events), { C2: "critical", C5: "high" });
  assert.deepEqual(pieces("NID No: [NID_1] and [PHONE_2]."), [{ text: "NID No: " }, { kind: "NID" }, { text: " and " }, { kind: "PHONE" }, { text: "." }]);
  assert.equal(summaryLine(events), "18 clauses read · 2 risks found");
});

test("latest: newest first, never a model id and never an Adversary's own words", () => {
  const events = [
    ev(1, "llm_call", { cached: false }, "Adversarial Counsel", "groq/openai/gpt-oss-120b"),
    ev(2, "risk_found", { risk_id: "R9", severity: "high", clause_ids: [] }, "Adversarial Counsel", "A MODEL-WRITTEN TITLE"),
    wait(3, 18),
    ev(4, "bench_opinion", { persona: "happy", verdict: "supports", severity: "medium", model: "openai/gpt-oss-120b", claim_id: "R9.1", round: 1 }, "Virtual Bench"),
    ev(5, "agent_done", { counts: { NID: 1, PHONE: 4 } }, "PII Shield", "5 identifiers redacted"),
  ];
  const lines = latest(events);
  assert.deepEqual(lines.map((l) => l.t), [5, 4, 3, 2]);
  assert.equal(lines[0].what, "5 identifiers hidden");
  assert.equal(lines[1].what, "Sunny supports, rates it medium");
  assert.equal(lines[3].what, "found a high risk");
  const text = JSON.stringify(lines);
  assert.ok(!/gpt|openai|qwen|llama|MODEL-WRITTEN/i.test(text), text);
});
