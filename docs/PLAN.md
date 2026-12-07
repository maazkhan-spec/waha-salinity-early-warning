# WAHA — build and proof plan

All deadlines close 23:59 UAE time. We aim to submit by **noon** on each deadline day.

## Milestones

| Date | Milestone | What we submit |
|---|---|---|
| 5 Dec | Check-in 1 | Team, Track 1, problem: farm salinity decline in Liwa (**check this was submitted**) |
| 10 Dec | Check-in 2 | Plan (this file) + first piece of work: NDVI / salt-index time series for 20 real Liwa farms, with the first abandoned-farm chart |
| 15 Dec | Milestone 3 (pass/fail) | Working core: farm → satellite pass → alert → WhatsApp card + voice note. Tested with **at least 2 real people** (aim 5+) |
| 19 Dec | Final (pass/fail) | Working MVP, backtest results, user-test logs, demo video ≤3 min, deck ≤8 slides, prior art, AI tools, partnership proof |

## Day by day

| Day | Build | Proof / people |
|---|---|---|
| Mon 7 | Repo, stack, pick farms on imagery | List 5 farms / owners to contact; ask family and friends in Liwa, Madinat Zayed, Ghayathi |
| Tue 8 | Satellite pipeline: fetch Sentinel-2 2017–2026 for 20 farms (10 abandoned, 10 healthy) | Message the ADAFSA Al Dhafra extension office and a date cooperative |
| Wed 9 | Indices + trend detection; first charts | Book 2 farm visits for 12–13 Dec |
| Thu 10 | **Check-in 2** | Submit plan + first charts |
| Fri 11 | WhatsApp card + voice notes (Arabic, Urdu, Hindi, Malayalam, Bengali) | Translate-check each voice note with a native speaker |
| Sat 12 – Sun 13 | Dashboard map | **Field days:** 2+ farms, play voice notes to workers, comprehension test, EC meter readings, ask for partnership letter |
| Mon 14 | Fix from feedback | Write user-test log |
| Tue 15 | **Milestone 3** | Submit working core + logs |
| Wed 16 – Thu 17 | Scale backtest to 50+ farms; compute lead time and false alarm rate | 3+ more testers via WhatsApp |
| Fri 18 | Demo video, deck | Final partnership proof |
| Sat 19 | **Final submission** by noon | |

## Proof metrics we will report (no number is claimed until computed)

- Backtest: share of abandoned farms flagged before abandonment; median lead time in months; false alarm rate on healthy farms.
- Users: number tested; % who understood the voice note; % who could repeat the action; % who said they would act.
- Ground truth: EC reading on flagged vs healthy blocks.

## Check-in 2 draft (10 Dec)

**Plan:** WAHA watches every farm block in the Liwa crescent from Sentinel-2 (quarterly cloud-free mosaics; the satellite passes every 5 days), compares each block to its own past and to healthy neighbours, and sends an early decline alert to the owner (Arabic card) and the worker (voice note in their language). We prove it by backtesting on farms that were abandoned between 2017 and 2026 and by testing the messages with real owners and workers.

**First piece of work:** satellite time series for 20 real Liwa farms (10 abandoned, 10 healthy), with the chart showing the decline signal before abandonment. Link to repo folder `proof/backtest/`.

## Risks and fallbacks

| Risk | Fallback |
|---|---|
| Salt index noisy on sand | Lead with vigour + canopy water trend; salt index as support only |
| No farm visit possible | Test by WhatsApp video call with owners/workers in the team's network |
| WhatsApp Business API approval slow | Demo with Twilio WhatsApp sandbox; real tests send the voice note directly from a team phone |
| Agronomic advice questioned | Actions limited to inspection and "call the extension office"; reviewed by an agronomist if one replies |
