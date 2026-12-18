// Run with Node 18+: node tests/test_snapshot_labels.js
// Exercises the app's inline render and shared helpers against the shipped summary.
// Everything runs in a DOM/fetch fixture; no browser account, network or field activity.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { URLSearchParams } = require("node:url");

const read = name => fs.readFileSync(path.join(__dirname, "..", "site", name), "utf8");
const source = read("assets/waha.js");
const shipped = JSON.parse(read("data/summary.json"));
const feature = id => ({ properties: { id, active: true, status: "declining", recent: .55, ha: 2,
  lat: 23, lon: 54, alert: "2026-01-15" } });

async function render(page, summary) {
  const nodes = new Map();
  const makeNode = () => ({ innerHTML:"", textContent:"", style:{}, setAttribute() {}, removeAttribute() {}, addEventListener() {} });
  function node(key) {
    if (!nodes.has(key)) nodes.set(key, makeNode());
    return nodes.get(key);
  }
  const scripts = [...read(page).matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
  const requests = [];
  let doc = { querySelector:node, querySelectorAll:()=>[], createElement:makeNode,
    addEventListener() {}, body:{prepend() {}, append() {}} };
  const window = {};
  const ctx = vm.createContext({window, document:doc, URLSearchParams, location:{pathname:"/project/"+page, search:"", hash:""},
    async fetch(url) {
      requests.push(url);
      const data = url === "data/summary.json" ? summary : url === "data/units.geojson" ? {features:[feature(90002), feature(90003)]} : null;
      return data === null ? {ok:false,status:503} : {ok:true,json:async()=>data};
    }});
  vm.runInContext(source, ctx);
  scripts.forEach(script => vm.runInContext(script,ctx));
  await new Promise(resolve => setImmediate(resolve));
  return {nodes, Wh:window.WAHA, requests};
}

(async () => {
  let r = await render("index.html", shipped);
  const {Wh} = r;
  const expectedQuarter = Wh.snapshotQuarter(shipped.last);
  assert.ok(expectedQuarter, "the shipped summary must have a real snapshot date");
  assert.equal(Wh.snapshotQuarter("2026-10-15"), "Q4 2026");
  assert.equal(Wh.snapshotQuarter("2028-02-29"), "Q1 2028");
  for (const date of [null, "", "2026-02-31", "2026-04-31", "2025-02-29", "2026-10", "2026-13-01", "2026-10-15T00:00:00Z"])
    assert.equal(Wh.snapshotQuarter(date), null, String(date));
  assert.equal(Wh.STATUS.alert.en, "Alert in snapshot");
  assert.equal(Wh.STATUS.alert.ar, "تنبيه في آخر رصد");
  assert.match(r.nodes.get("#snapshot").textContent, new RegExp(expectedQuarter + " satellite snapshot"));
  let html = r.nodes.get("#kpis").innerHTML;
  assert.ok(html.includes("<b>"+Wh.num(shipped.active_alerts_now)+"</b>"));
  assert.ok(html.includes("blocks on alert · " + expectedQuarter + " snapshot"));
  assert.match(r.nodes.get("#vmore").textContent, /2 blocks flagged in the snapshot/);
  assert.match(r.nodes.get("#vt tbody").innerHTML, /#90002/);
  assert.match(read("index.html"), /"rank", "block", "ha", "vigour_now", "alert_since", "at_stake_ha", "lat", "lon"/);
  assert.equal(r.requests.length, 2);

  r = await render("pitch.html", shipped);
  assert.ok(r.nodes.get("#nums").innerHTML.includes("blocks on alert · " + expectedQuarter + " satellite snapshot"));
  assert.equal(r.nodes.get("#pdfSnapshot").textContent, "Site snapshot · " + expectedQuarter);
  assert.match(read("pitch.html"), /href="deck\.pdf" download[^>]*>Static PDF</);
  assert.match(read("pitch.html"), /@media print[^\n]+\.nav\{display:none\}/);
  for (const page of ["index.html","pitch.html"]) {
    r = await render(page, {...shipped, last:"2026-02-31"});
    const home = page === "index.html";
    const label = r.nodes.get(home ? "#snapshot" : "#pdfSnapshot").textContent;
    html = r.nodes.get(home ? "#kpis" : "#nums").innerHTML;
    assert.match(label, /date unavailable/);
    assert.match(html, /blocks on alert in this snapshot/);
    assert.doesNotMatch(html, /on alert today|Q1 2026|Q4 2026/);

    r = await render(page, null);
    const failed = r.nodes.get(home ? "#snapshot" : "#pdfSnapshot").textContent;
    assert.match(failed, /unavailable/);
    assert.doesNotMatch(failed, /\bQ\d\b|today/);
    assert.ok(!r.nodes.get(home ? "#kpis" : "#nums")?.innerHTML);
  }
  console.log("Snapshot dates, historical KPI/labels, fixed PDF route and safe failure paths pass.");
})().catch(error=>{ console.error(error); process.exitCode=1; });
