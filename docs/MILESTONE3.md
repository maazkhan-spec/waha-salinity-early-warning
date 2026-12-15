# Milestone 3 (15 December) — text to paste

**Project:** WAHA — salt and water early warning for Al Dhafra's farms (Track 1: Environment)

**Working core**
The full loop works end to end: free Sentinel-2 images → every Liwa farm block scored each quarter against its own past and its neighbours → blocks that keep weakening are flagged → the owner gets an Arabic WhatsApp card and the worker gets a voice note of under a minute in their own language (7 languages).
- Live map and visit-first list: https://maazkhan-spec.github.io/waha-salinity-early-warning/
- The alert (WhatsApp card + voice notes): https://maazkhan-spec.github.io/waha-salinity-early-warning/alert.html
- Backtest, 1,563 blocks, 2017–2026, rule fixed in advance: 84% of the 102 collapsed blocks warned at least 3 months ahead (median 21 months), 10% of healthy blocks ever alerted: https://maazkhan-spec.github.io/waha-salinity-early-warning/proof.html

**Tested with real people**
1 person has tested the voice note online so far, in two languages (English and Arabic, their first language), with consent and without a name. Both times they recalled all three actions (check the drippers, look for white salt, send a photo) and rated it 5/5 for clarity and natural sound. They also ticked two actions the message does not ask for ("add more water straight away", "cut down the weak palms"), so we are making the "do not add water before you check" line stronger. Test page: https://maazkhan-spec.github.io/waha-salinity-early-warning/test.html · Log: https://github.com/maazkhan-spec/waha-salinity-early-warning/blob/main/proof/user-tests/test_log.csv

**Next (to 19 Dec):** more testers per language, fix any wording testers flagged, final video and deck.
