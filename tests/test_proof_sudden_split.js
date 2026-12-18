// Run: node tests/test_proof_sudden_split.js
// Uses actual shipped summary in an offline DOM/fetch fixture.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.join(__dirname, "..", "site");
const read = name => fs.readFileSync(path.join(root, name), "utf8");
const source = read("proof.html").match(/<script>([\s\S]*?)<\/script>/)[1];
const shipped = JSON.parse(read("data/summary.json"));
async function proof(summary) {
  const nodes = new Map();
  const doc = {querySelector(k) {
    if (!nodes.has(k)) nodes.set(k,{innerHTML:"",textContent:""});
    return nodes.get(k);
  }, querySelectorAll() { return []; }};
  const Wh = {
    shell() {},
    async json(url) {
      if (url === "data/summary.json" && summary !== null) return summary;
      throw new Error("fixture unavailable");
    },
    num(n) { return n == null ? "–" : n.toLocaleString("en-GB"); },
    pct(n) { return n == null ? "–" : Math.round(n * 100) + "%"; },
  };
  vm.runInNewContext(source, {window:{WAHA:Wh},document:doc});
  await new Promise(r => setImmediate(r));
  return nodes.get("#find");
}
(async () => {
  const ok = (await proof(shipped)).innerHTML;
  assert.match(ok, /102<\/b> blocks .*86 \(84%\)/);
  assert.match(ok, /97 of 980 \(10%\)/);
  assert.match(ok, /21 months/);
  assert.match(ok, /85 of 93<\/b> classified as gradual \(91%\)/);
  assert.match(ok, /1 of 9<\/b> classified as sudden at least three months/);
  assert.match(ok, /last available canopy reading before collapse was at or above the alert threshold/);
  assert.match(ok, /earlier flag does not identify the cause/);
  assert.doesNotMatch(ok, /no quarterly system|gone the next/);
  for (const edits of [
    {gradual_early_3m: undefined},
    {gradual_early_3m:"85"},
    {gradual_early_3m:85.5},
    {collapsed_sudden:-9},
    {collapsed_sudden:8},
    {gradual_early_3m:94},
    {early_3m:84},     // A negative implied numerator is not a result.
    {early_3m:96},     // The implied numerator cannot exceed the sudden subgroup.
    {early_3m:103},
  ]) {
    const html = (await proof({...shipped,...edits})).innerHTML;
    assert.doesNotMatch(html,/Secondary split|classified as sudden|classified as gradual/);
  }
  const onlyGradual = (await proof({...shipped,collapsed:93,early_3m:85,collapsed_sudden:0})).innerHTML;
  assert.match(onlyGradual,/85 of 93<\/b> classified as gradual/);
  assert.doesNotMatch(onlyGradual,/0 of 0|classified as sudden/);
  const noLoad = await proof(null);
  assert.match(noLoad.textContent,/Historical replay results could not load/);
  assert.equal(noLoad.innerHTML,"");
  console.log("Historical proof: correct subgroup counts, cautious wording, and malformed/outage handling.");
})().catch(error=>{ console.error(error); process.exitCode=1; });
