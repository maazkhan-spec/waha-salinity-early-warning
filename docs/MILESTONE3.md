# Milestone 3 (15 December) — text to paste

**Project:** WAHA — salt and water early warning for Al Dhafra's farms (Track 1: Environment)

**Working core**
The full loop works end to end: free Sentinel-2 images → every Liwa farm block scored each quarter against its own past and its neighbours → blocks that keep weakening are flagged → the owner gets an Arabic WhatsApp card and the worker gets a voice note of under a minute in their own language (7 languages).
- Live map and visit-first list: https://maazkhan-spec.github.io/waha-salinity-early-warning/
- The alert (WhatsApp card + voice notes): https://maazkhan-spec.github.io/waha-salinity-early-warning/alert.html
- Backtest, 1,563 blocks, 2017–2026, rule fixed in advance: 84% of the 102 collapsed blocks warned at least 3 months ahead (median 21 months), 10% of healthy blocks ever alerted: https://maazkhan-spec.github.io/waha-salinity-early-warning/proof.html

**Tested with real people**
3 people tested the voice note online, each in their first language (English, Arabic, Bengali), with consent and without names. All 3 recalled all three actions (check the drippers, look for white salt, send a photo), rated it 5/5 for clarity and natural sound, and said they would act the same day. All 3 also ticked two actions the message does not ask for ("add more water straight away", "cut down the weak palms"), and 2 of 3 stopped listening before the end, where the "do not add extra water before you check" line was. Already fixed: all 7 voice notes now say it before the actions as well, and the test page now runs in all 7 languages and asks directly what the note said about water. Test page: https://maazkhan-spec.github.io/waha-salinity-early-warning/test.html · Log: https://github.com/maazkhan-spec/waha-salinity-early-warning/blob/main/proof/user-tests/test_log.csv

**Demo video and deck:** https://github.com/maazkhan-spec/waha-salinity-early-warning/blob/main/video/demo.mp4 · https://maazkhan-spec.github.io/waha-salinity-early-warning/pitch.html

**Next (to 19 Dec):** farm workers testing the new voice note in Urdu, Hindi, Malayalam and Pashto, and a native-speaker check of those translations.
