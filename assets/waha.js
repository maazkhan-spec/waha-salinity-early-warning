/* WAHA shared code: page shell, data loading, the farm chart and the owner alert card. */
(function () {
  "use strict";
  const REPO = "https://github.com/maazkhan-spec/waha-salinity-early-warning";
  const STATUS = {
    healthy: { en: "Healthy", ar: "سليمة", col: "var(--palm)", hex: "#2e9e62" },
    declining: { en: "Declining", ar: "تتراجع", col: "var(--amber)", hex: "#e0921c" },
    alert: { en: "Alert in snapshot", ar: "تنبيه في آخر رصد", col: "var(--amber)", hex: "#ffb020" },
    collapsed: { en: "Collapsed", ar: "انهارت", col: "var(--red)", hex: "#e2392d" }
  };
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  async function json(p) { const r = await fetch(p, { cache: "no-cache" }); if (!r.ok) throw new Error(p + " " + r.status); return r.json(); }
  function pct(x) { return x == null ? "–" : Math.round(x * 100) + "%"; }
  function num(x) { return x == null ? "–" : Number(x).toLocaleString("en-GB"); }
  function mon(iso) { if (!iso) return "–"; const d = new Date(iso + "T12:00:00"); return d.toLocaleDateString("en-GB", { month: "short", year: "numeric" }); }
  function monAr(iso) { if (!iso) return "–"; return new Date(iso + "T12:00:00").toLocaleDateString("ar-AE", { month: "long", year: "numeric" }); }
  // The series date labels quarterly mosaics, not the date of an individual observation.
  function snapshotQuarter(iso) {
    if (typeof iso !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return null;
    const d = new Date(iso + "T00:00:00Z");
    if (!Number.isFinite(d.getTime()) || d.toISOString().slice(0, 10) !== iso) return null;
    return "Q" + (Math.floor(d.getUTCMonth() / 3) + 1) + " " + iso.slice(0, 4);
  }
  function statusOf(p) { return p.active ? "alert" : p.status; }
  function firstAlertTiming(p) {
    const {alert, collapse, lead} = p;
    if (!snapshotQuarter(alert) || !snapshotQuarter(collapse) || !Number.isSafeInteger(lead)) return null;
    const month = date => Number(date.slice(0, 4)) * 12 + Number(date.slice(5, 7));
    if (month(collapse) - month(alert) !== lead) return null;
    if (lead === 0) {
      return alert === collapse
        ? {en:"First replay alert and collapse threshold in the same satellite observation.",
           ar:"ظهر أول تنبيه وبلوغ عتبة انهيار الغطاء النباتي في الرصد نفسه بالأقمار الصناعية."}
        : {en:"First replay alert and collapse threshold in the same calendar month.",
           ar:"ظهر أول تنبيه وبلوغ عتبة انهيار الغطاء النباتي في الشهر التقويمي نفسه."};
    }
    const n = Math.abs(lead);
    const arN = String(n).replace(/\d/g, d => "٠١٢٣٤٥٦٧٨٩"[Number(d)]);
    const arMonths = n === 1 ? "شهر واحد" : n === 2 ? "شهرين" : arN + (n <= 10 ? " أشهر" : " شهرًا");
    return {
      en: `First replay alert ${n} ${n === 1 ? "month" : "months"} ${lead > 0 ? "before" : "after"} the collapse threshold.`,
      ar: `ظهر أول تنبيه ${lead > 0 ? "قبل" : "بعد"} بلوغ عتبة انهيار الغطاء النباتي بـ${arMonths}.`
    };
  }

  function shell() {
    const here = location.pathname.split("/").pop() || "index.html";
    const nav = [["index.html", "Satellite map"], ["proof.html", "Backtest proof"], ["alert.html", "The alert"], ["method.html", "How it works"], ["field.html", "Field check"], ["pitch.html", "Pitch"]];
    const h = document.createElement("header");
    h.innerHTML = `<div class="top"><a class="brand" href="index.html"><svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#1f6b4a"/><path d="M16 27V14" stroke="#efe3c8" stroke-width="2.4" stroke-linecap="round"/><path d="M16 14c-3-4-7-4-10-2 4-.5 7 .5 10 2zm0 0c3-4 7-4 10-2-4-.5-7 .5-10 2zm0 0c-1-4-4-7-8-7 3 1.5 6 4 8 7zm0 0c1-4 4-7 8-7-3 1.5-6 4-8 7z" fill="#efe3c8"/><circle cx="25" cy="7" r="2.5" fill="#f0a63a"/></svg>WAHA <small>واحة · Liwa farm watch</small></a>
      <nav aria-label="Main">${nav.map(([u, t]) => `<a href="${u}"${u === here ? ' aria-current="page"' : ""}>${t}</a>`).join("")}</nav></div>`;
    document.body.prepend(h);
    const f = document.createElement("footer");
    f.innerHTML = `<div class="in"><span>WAHA · Tatweer Hackathon Edition 2 · Track 1 Environment. Contains modified Copernicus Sentinel-2 data (2017–2026).</span><a href="${REPO}">Open source code</a></div>`;
    document.body.append(f);
  }

  /* Farm chart: vigour vs own baseline, with alert level, alert and collapse markers. */
  function chart(el, dates, row, props, opts) {
    opts = opts || {};
    const draw = () => {
      const W = el.clientWidth, H = el.clientHeight || 240;
      const m = { l: 40, r: 12, t: 14, b: 26 };
      const t0 = Date.parse(dates[0]), t1 = Date.parse(dates[dates.length - 1]);
      const X = d => m.l + (Date.parse(d) - t0) / (t1 - t0) * (W - m.l - m.r);
      const ymax = 1.4, Y = v => m.t + (1 - Math.min(v, ymax) / ymax) * (H - m.t - m.b);
      let path = "", pen = false;
      row.v.forEach((v, i) => { if (v == null) { pen = false; return; } path += (pen ? "L" : "M") + X(dates[i]).toFixed(1) + " " + Y(v).toFixed(1); pen = true; });
      const dots = row.v.map((v, i) => v == null ? "" : `<circle cx="${X(dates[i]).toFixed(1)}" cy="${Y(v).toFixed(1)}" r="2.6" fill="${v < 0.5 ? "var(--red)" : v < 0.75 ? "var(--amber)" : "var(--palm)"}"/>`).join("");
      const years = []; for (let y = new Date(t0).getFullYear() + 1; y <= new Date(t1).getFullYear(); y++) years.push(y);
      const yt = W < 520 ? years.filter(y => y % 2 === 0) : years;
      const mk = (iso, col, lab, up) => { if (!iso) return ""; const x = X(iso), right = x > W - m.r - 70;
        return `<line x1="${x}" x2="${x}" y1="${m.t}" y2="${H - m.b}" stroke="${col}" stroke-width="2" stroke-dasharray="4 3"/><text x="${right ? x - 4 : x + 4}" y="${up ? m.t + 12 : m.t + 28}" text-anchor="${right ? "end" : "start"}" style="fill:${col}">${lab}</text>`; };
      el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Farm canopy vigour at individual satellite observations, 2017 to 2026">
        <rect x="${m.l}" y="${Y(0.5)}" width="${W - m.l - m.r}" height="${Y(0) - Y(0.5)}" fill="var(--red)" opacity=".07"/>
        ${[0, 0.5, 1].map(v => `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${m.l - 6}" y="${Y(v) + 4}" text-anchor="end">${Math.round(v * 100)}%</text>`).join("")}
        <line x1="${m.l}" x2="${W - m.r}" y1="${Y(0.75)}" y2="${Y(0.75)}" stroke="var(--amber)" stroke-dasharray="5 4"/>
        <text x="${W - m.r}" y="${Y(0.75) - 5}" text-anchor="end" style="fill:var(--amber)">alert level</text>
        ${yt.map(y => { const x = X(y + "-01-01"); return `<line x1="${x}" x2="${x}" y1="${H - m.b}" y2="${H - m.b + 4}" stroke="var(--mute)"/><text x="${x}" y="${H - 8}" text-anchor="middle">${W < 520 ? "’" + String(y).slice(2) : y}</text>`; }).join("")}
        ${mk(props.alert, "var(--amber)", "WAHA alert", true)}
        ${mk(props.collapse, "var(--red)", "collapse", false)}
        <path d="${path}" fill="none" stroke="var(--ink)" stroke-width="2"/>${dots}</svg>`;
    };
    draw();
    if (el._ro) el._ro.disconnect();
    el._ro = new ResizeObserver(draw); el._ro.observe(el);
  }

  /* The owner's WhatsApp card, in Arabic and English. */
  function ownerCard(p, {trailingMedian = false} = {}) {
    const st = statusOf(p);
    const where = `${p.lat.toFixed(4)}, ${p.lon.toFixed(4)}`;
    const vig = p.recent == null ? "–" : Math.round(p.recent * 100) + "%";
    const enMedian = `Canopy vigour, 12-month median ending at the snapshot: ${vig} of its 2017–18 baseline (available quarterly satellite observations).`;
    const arMedian = `وسيط حيوية غطاء النخيل خلال الاثني عشر شهرًا المنتهية عند اللقطة: ${vig} من المستوى المرجعي ٢٠١٧–٢٠١٨ (أرصاد الأقمار الصناعية الفصلية المتاحة).`;
    if (st === "alert" || st === "declining") {
      return {
        ar: `🌴 واحة · تنبيه مزرعة\nالموقع: ${where} (${p.ha} هكتار)\n${trailingMedian ? arMedian : `قوة النخيل: ${vig} من مستواها في ٢٠١٧–٢٠١٨، وأضعف من المزارع المجاورة.`}\nالإجراء: تفقّد النقاطات وابحث عن الملح الأبيض في الجزء المحدد. تتوفر رسالة صوتية بلغة العامل يمكن مشاركتها معه.\nإن احتجت مساعدة: مركز الإرشاد الزراعي في أبوظبي (أدافسا).`,
        en: `🌴 WAHA · farm alert\nLocation: ${where} (${p.ha} ha)\n${trailingMedian ? enMedian : `Palm vigour: ${vig} of its 2017–18 level, weaker than neighbouring farms.`}\nAction: check drippers and look for white salt in the marked block. A voice note in your worker's language is available to share.\nNeed help: ADAFSA agricultural extension.`
      };
    }
    if (st === "collapsed") {
      return { ar: `واحة · هذه الكتلة فقدت معظم غطائها الأخضر منذ ${monAr(p.collapse)}.`, en: `WAHA · this block lost most of its green cover from ${mon(p.collapse)}.` };
    }
    return {
      ar: `🌴 واحة · مزرعتك سليمة. ${trailingMedian ? arMedian : `قوة النخيل ${vig} من مستواها في ٢٠١٧–٢٠١٨.`}`,
      en: `🌴 WAHA · your farm looks healthy. ${trailingMedian ? enMedian : `Palm vigour ${vig} of its 2017–18 level.`}`
    };
  }

  // Map cards can leave the dashboard. Keep their date context in the actual shareable text.
  function withOwnerSnapshot(card, date) {
    const quarter = snapshotQuarter(date);
    let en = "Historical satellite record; snapshot date unavailable. Not a live alert.";
    let ar = "سجل تاريخي من الأقمار الصناعية؛ تاريخ اللقطة غير متاح. ليس تنبيهًا مباشرًا.";
    if (quarter) {
      const arQuarters = ["الأول", "الثاني", "الثالث", "الرابع"];
      const year = quarter.slice(3).replace(/\d/g, d => "٠١٢٣٤٥٦٧٨٩"[Number(d)]);
      en = `Historical satellite snapshot: ${quarter}. Not a live alert.`;
      ar = `لقطة تاريخية من الأقمار الصناعية: الربع ${arQuarters[Number(quarter[1]) - 1]} ${year}. ليست تنبيهًا مباشرًا.`;
    }
    return {ar: ar + "\n\n" + card.ar, en: en + "\n\n" + card.en};
  }

  window.WAHA = { STATUS, esc, json, pct, num, mon, monAr, snapshotQuarter, statusOf, firstAlertTiming, shell, chart, ownerCard, withOwnerSnapshot, REPO };
})();
