// Run: node tests/test_owner_card_copy.js
// Read-only synthetic QA: no browser account, network, contact or message sends.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const read = file => fs.readFileSync(path.join(__dirname, "..", "site", file), "utf8");
const window = {};
const calls = [];
const original = read("assets/waha.js");
vm.runInNewContext(original, {
  window,
  fetch(...args) { calls.push(args); throw new Error("the preview must not fetch or send"); }
});

const block = { lat: 23, lon: 54, ha: 1, recent: .62 };
for (const status of [{status:"declining", active:true},{status:"declining", active:false}]) {
  const card = window.WAHA.ownerCard({...block, ...status});
  assert.match(card.en, /voice note in your worker's language is available to share/);
  assert.match(card.ar, /تتوفر رسالة صوتية بلغة العامل يمكن مشاركتها معه/);
  assert.doesNotMatch(card.en, /went to your worker|was sent/i);
  assert.doesNotMatch(card.ar, /أُرسلت رسالة صوتية/);
}
assert.equal(calls.length, 0);

const index = read("index.html");
assert.match(index, /content="[^"]*with shareable voice guidance[^"]*"/);
assert.ok(index.indexOf("const card = Wh.ownerCard(p);") >= 0);
assert.ok(index.indexOf("const card = Wh.ownerCard(p);") < index.indexOf('$("#send").href ='));
const preview = read("alert.html");
assert.match(preview, /The demo prepares both; it does not send them automatically/);
assert.match(preview, /<b>Recovery example:<\/b>/);

console.log("Owner-card EN/AR, share metadata and alert preview wording pass.");
