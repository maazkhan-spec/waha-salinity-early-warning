# WAHA — salt and water early warning for Al Dhafra's farms

**Tatweer Hackathon Edition 2 · Track 1: Environment**

> In Liwa’s historical satellite replay, WAHA flagged some blocks years before they met the canopy-collapse threshold. Others were first flagged in the same observation or later.
> WAHA pairs the map with sample voice guidance people can forward in the worker’s language.

**Satellite map:** https://maazkhan-spec.github.io/waha-salinity-early-warning/ ·
**Backtest proof:** [proof.html](https://maazkhan-spec.github.io/waha-salinity-early-warning/proof.html) ·
**Hear the alert in 7 languages:** [alert.html](https://maazkhan-spec.github.io/waha-salinity-early-warning/alert.html) ·
**Pitch deck:** [pitch.html](https://maazkhan-spec.github.io/waha-salinity-early-warning/pitch.html) ([PDF](docs/deck.pdf)) ·
**Archived demo video:** [video/demo.mp4](video/demo.mp4) (2:56, captions: [video/demo.srt](video/demo.srt))

In the archived narration, “today” refers to the **256 alerts in the Q4 2026 satellite snapshot**, not current conditions. The WhatsApp scenes illustrate manual sharing, not verified delivery. Three online participants, none of them farm workers, tried the voice note; no retest or on-farm outcome has been verified.

[![A Liwa farm block that WAHA flagged in April 2022, 48 months before it collapsed](docs/img/hero.jpg)](https://maazkhan-spec.github.io/waha-salinity-early-warning/#b413)

![Change map, the alert to owner and worker, and the visit-first list](docs/img/screens.jpg)

## Results at a glance (backtest, 2017–2026)

| | |
|---|---|
| Farm blocks watched | **1,563** blocks, 8,779 ha of 2017–18 farmland, 40 quarterly Sentinel-2 mosaics |
| Satellite-defined collapses (below half their own baseline through the remaining observations) | **102** blocks, 200 ha |
| Collapses warned **3+ months** ahead | **84%** (86 of 102) |
| Collapses warned **6+ months** / **12+ months** ahead | **77%** / **70%** |
| Median warning | **21 months** before collapse |
| Blocks that ended the record healthy and ever raised an alert | **10%** (97 of 980) |
| Flagged **3+ months** ahead, by collapse classification | **85 of 93 gradual** (91%); **1 of 9 sudden** |
| Blocks on alert in the Q4 2026 satellite snapshot | **256** — ranked on the satellite map's [visit-first list](https://maazkhan-spec.github.io/waha-salinity-early-warning/#visit) |

The visit-first list ranks blocks flagged in the shipped satellite snapshot. “First replay alert” shows the first historical flag, not how long the block stayed on alert. The CSV column `alert_since` keeps its existing name and contains that first date.

The list and owner cards use the 12-month median canopy vigour relative to the 2017–18 baseline: the median of available quarterly values in the 365-day window ending at the shipped satellite snapshot. The chart shows individual observations. The legacy CSV column `vigour_now` is that median ratio, not a single-image measurement. The ranking score is area × the median shortfall below baseline (zero if there is no shortfall or no median), not a prediction of hectares lost.

The sudden classification means the last available canopy observation before collapse was at or above the alert threshold. An earlier flag does not identify what caused the loss.

The rule was written into [`pipeline/config.py`](pipeline/config.py) before the test ran; at each date WAHA saw only the past. The [proof page](https://maazkhan-spec.github.io/waha-salinity-early-warning/proof.html) shows all 18 settings tested, the lead-time distribution and what became of every alerted block.

![Collapsed blocks fall below WAHA's alert level years before they lose half their cover](proof/backtest/vigour_paths.png)

---

## 1. What we protect

The farms of the Liwa crescent and the Liwa aquifer under them. Date palms here are heritage, food and income, and they live or die on groundwater.

## 2. What threatens it

- **Salinity.** An Environment Agency – Abu Dhabi (EAD) presentation to the FAO (GSOWA 2023) reports **about 8,000 farms abandoned in Abu Dhabi because of high salinity**, and **date palm yields falling by about half** under high soil salinity.
- **Falling groundwater.** As the water table drops, the water left is saltier. Studies of Liwa groundwater find most samples too saline for irrigation.
- **The information gap.** Owners see the problem late. Farm workers, who make the daily irrigation decisions, mostly speak Urdu, Hindi, Malayalam, Bengali or Pashto and rarely get advice in a form they can use.

Sources: [docs/PRIOR_ART.md](docs/PRIOR_ART.md).

## 3. What WAHA does

| Step | What happens | How |
|---|---|---|
| 1. Watch | Free Sentinel-2 images of the whole Liwa crescent (53.30–54.32°E, 22.92–23.22°N) on one fixed 20 m grid. | `pipeline/fetch.py`: public Earth Search catalogue, no account; cloud-masked mosaics |
| 2. Measure | From available images for each mapped block: palm vigour (NDVI), canopy water (NDMI), salt brightness of bare soil (SI = √(green·red)). | `pipeline/analyze.py` |
| 3. Compare | Each block against **its own same-season 2017–18 level**, divided by a **region-wide factor** that removes haze, season and sensor changes. | Robust percentile normalisation |
| 4. Flag and prepare | The decline rule looks for two successive available quarterly observations below 75% of baseline. Users can open prepared Arabic and English owner text in WhatsApp and separately forward a generic worker voice note in Urdu, Hindi, Malayalam, Bengali, Pashto, Arabic or English. The demo does not send either automatically. | `pipeline/voice.py`, `site/index.html`, `site/alert.html` |
| 5. Review | Later observations in the replay show whether canopy vigour rebounded or declined further. They do not show whether anyone received a message or acted on it. | Historical map and backtest |

Actions in the voice note are deliberately safe: walk the marked block, check every dripper, look for white salt, send a photo, do not add water before checking. WAHA does not prescribe agronomy.

## 4. Proof

1. **Backtest on historical satellite imagery.** The replay covers 1,563 mapped farm blocks in the Liwa crescent from 2017 to 2026, using quarterly snapshots. The mapping excludes units smaller than 10 grid cells (about 0.4 ha). At each date the rule sees only the past. The alert thresholds were fixed in [`pipeline/config.py`](pipeline/config.py) **before** the test ran. Results, charts and a sensitivity sweep over all 18 settings tested: [proof/backtest/](proof/backtest/) and the [proof page](https://maazkhan-spec.github.io/waha-salinity-early-warning/proof.html).
2. **Real people.** Three people tested the voice note online, each in their first language (English, Arabic, Bengali), with consent and without names, using the [test page](https://maazkhan-spec.github.io/waha-salinity-early-warning/test.html). All three named the three actions it asks for and rated it 5/5 for clarity. All three also thought it said to add water straight away, and two stopped listening before the end, where the "no extra water before you check" line was. We now say that line before the actions as well. Log: [proof/user-tests/](proof/user-tests/).
3. **Ground truth (not yet measured).** The public [field check page](https://maazkhan-spec.github.io/waha-salinity-early-warning/field.html) demonstrates logging but can reveal block status. For real matched, blinded inspections, use the [offline pilot kit](pilot/blind-field/README.md): keep the coordinator's key separate, collect only consented coded measurements, and lock the assessor sheet before unblinding. No pilot measurements are included; do not put private keys or completed sheets in GitHub.

**Honest limits.** A satellite sees decline, not its cause: salinity is a major documented driver in Liwa, but some farms were left for economic reasons. Blocks under 0.4 ha are skipped. The satellite salt index did not separate collapsed from healthy blocks clearly, so cause per farm has to come from blind soil EC checks on the ground, during the pilot. Whether early warning *saves* a farm needs a season of field use; that is the pilot we propose.

### Outreach status

One reply said the project owner's details were forwarded to the relevant division at Environment Agency – Abu Dhabi (EAD). A separate reply said the WAHA proposal would be assessed and that a detailed study might be requested if the proposal fits the authority's needs. Neither reply confirms a partnership, endorsement or approved pilot. [Read the outreach replies](proof/outreach/README.md).

## 5. Where WAHA fits

Satellite crop monitoring, in-soil sensors, and agricultural extension already exist. WAHA combines a historical canopy-decline replay for mapped Liwa date-palm blocks, a visit-priority list for the shipped snapshot, and owner text plus worker audio that users can share manually. The replay does not diagnose salinity or establish that alerts were delivered or acted on.

[Related work, sources, and what WAHA has tested](docs/PRIOR_ART.md).

## 6. Intended impact and how to test it

WAHA is meant to help extension teams decide where to inspect first and give workers guidance in their preferred language before they change irrigation. Those benefits have not been measured on farms.

- **Inspection priority:** The [blinded field pilot](pilot/blind-field/README.md) would compare measured soil electrical conductivity (EC) in consented pairs of similar flagged and unflagged blocks. It would report complete pairs and missing visits. This checks feasibility; it would not establish what caused canopy decline.
- **Worker comprehension:** The [worker retest guide](proof/user-tests/worker-retest-guide.md) asks workers to explain the revised voice note in their own words, including whether it tells them to add water immediately. No retest of the revised recording with farm workers has been verified.

Whether using WAHA saves water, protects yield or preserves land value would require a separate outcome study. The satellite replay did not measure those effects, and no agency adoption has been verified.

## 7. Sustainability

The prototype uses public Sentinel-2 imagery and a static GitHub Pages site. The shipped data are quarterly historical snapshots through Q4 2026, not a live feed. The demo prepares text and sample audio for manual sharing; it does not send messages or verify receipt.

A pilot would require compute to refresh the imagery and staff time for consented field checks, soil EC measurements, and worker tests. The effort depends on the area covered, refresh frequency, and number of visits. Processing time and costs per farm have not been measured. MIT licensed.

## 8. Run it yourself

```powershell
pip install -r requirements.txt
python pipeline/fetch.py      # quarterly Sentinel-2 mosaics 2017-2026 (about 1.5 GB cache)
python pipeline/analyze.py    # farm blocks, alert rule, backtest, charts, web data
python pipeline/audit.py      # visual spot-check of a random sample of collapsed and healthy blocks
python pipeline/voice.py      # worker voice notes in 7 languages
python -m http.server 8412 --directory site
```

The `site/` folder is published to GitHub Pages from the `gh-pages` branch (`scripts/deploy.ps1`).
For a read-only check of a reviewed commit and an optional local Pages commit, see the [Pages preflight](docs/PAGES_PREFLIGHT.md).

## 9. Repository map

```
waha/
  README.md            this file
  pipeline/            fetch.py, analyze.py, voice.py, config.py (pre-registered thresholds), messages.json
  site/                satellite map, proof page, alert page, field check, method, pitch deck (GitHub Pages)
  proof/backtest/      summary.json, charts
  proof/user-tests/    voice-note comprehension tests (no names)
  proof/ground-truth/  unfilled field log; no measured soil EC results
  proof/outreach/      referral and prospective review, no partnership or pilot approval
  proof/partnership/   unsigned letter template only
  docs/                plan, prior art, pitch outline, AI tools, Check-in 2 text
  video/               demo video and how it is built
```

Contains modified Copernicus Sentinel-2 data (2017–2026). Basemap imagery on the satellite map © Esri.

## Team

Names removed for submission, per hackathon rules. Every commit comes from a registered team member.
