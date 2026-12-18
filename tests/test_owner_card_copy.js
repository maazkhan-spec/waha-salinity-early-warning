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
for (const status of [
  {status:"declining", active:true}, {status:"declining", active:false},
  {status:"healthy", active:false}, {status:"collapsed", active:false, collapse:"2025-10-15"},
]) {
  const original = window.WAHA.ownerCard({...block, ...status});
  const dated = window.WAHA.withOwnerSnapshot(original, "2026-10-15");
  assert.match(dated.en, /^Historical satellite snapshot: Q4 2026\. Not a live alert\./);
  assert.match(dated.ar, /الربع الرابع ٢٠٢٦\. ليست تنبيهًا مباشرًا/);
  assert.ok(dated.en.endsWith(original.en) && dated.ar.endsWith(original.ar));
  assert.doesNotMatch(original.en, /Historical satellite snapshot/); // generic demos remain unchanged
  for (const unavailable of [undefined, null, "2026-02-31", "bad"]) {
    const noDate = window.WAHA.withOwnerSnapshot(original, unavailable);
    assert.match(noDate.en, /^Historical satellite record; snapshot date unavailable\. Not a live alert\./);
    assert.match(noDate.ar, /تاريخ اللقطة غير متاح/);
    assert.doesNotMatch(noDate.en, /Q\d \d{4}/); // no invented date
  }
}
for (const [recent, percent] of [[.676,68],[.693,69]]) {
  for (const status of [{status:"declining",active:true},{status:"healthy",active:false}]) {
    const props={...block,...status,recent};
    const demo=window.WAHA.ownerCard(props);
    assert.doesNotMatch(demo.en,/median|quarterly/);
    const map=window.WAHA.ownerCard(props,{trailingMedian:true});
    assert.match(map.en,new RegExp("12-month median ending at the snapshot: "+percent+"%"));
    assert.match(map.ar,/وسيط حيوية غطاء النخيل/);
    assert.match(map.ar,/أرصاد الأقمار الصناعية الفصلية المتاحة/);
  }
}
assert.equal(calls.length, 0);

const index = read("index.html");
assert.match(index, /content="[^"]*with shareable voice guidance[^"]*"/);
const datedMapCall = "const card = Wh.ownerCard(p, {trailingMedian: true});";
assert.ok(index.indexOf(datedMapCall) >= 0);
assert.ok(index.indexOf(datedMapCall) < index.indexOf('$("#send").href ='));
assert.match(index, /Wh\.withOwnerSnapshot\(card, summary\?\.last\)/);
assert.match(index, /encodeURIComponent\(datedCard\.ar .* datedCard\.en/);
const preview = read("alert.html");
assert.match(preview, /The demo prepares both; it does not send them automatically/);
assert.match(preview, /<b>Recovery example:<\/b>/);

console.log("Owner-card EN/AR, dated shared text, invalid date and generic previews pass.");
