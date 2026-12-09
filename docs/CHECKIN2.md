# Check-in 2 (10 December) — text to paste

**Project:** WAHA — salt and water early warning for Al Dhafra's farms (Track 1: Environment)

**Plan**
WAHA watches every farm block in the Liwa crescent with free Sentinel-2 satellite images. It compares each block with its own past and with its neighbours, and when a block keeps getting weaker it sends an early alert: an Arabic WhatsApp card to the owner and a voice note of under a minute to the worker in their own language (Urdu, Hindi, Malayalam, Bengali, Pashto, Arabic). We prove it two ways: (1) a backtest over 2017–2026 that shows how early WAHA would have warned the farms that later collapsed, and (2) field tests with owners and workers in Liwa (12–14 December), measuring whether they understand the voice note and would act on it, plus soil salt readings on flagged and healthy blocks.

**First piece of work**
- Working satellite pipeline over the whole Liwa crescent, 2017–2026, quarterly: https://github.com/maazkhan-spec/waha-salinity-early-warning/tree/main/pipeline
- Live map of every farm block and its status: https://maazkhan-spec.github.io/waha-salinity-early-warning/
- Backtest results and charts: https://maazkhan-spec.github.io/waha-salinity-early-warning/proof.html — 1,563 farm blocks, 40 quarterly mosaics 2017–2026, rule fixed in advance: of 102 blocks that collapsed, WAHA warned 84% at least 3 months ahead (median 21 months); 10% of healthy blocks ever alerted. A random spot-check of 12 collapsed blocks confirms all 12 lost their green cover. 256 blocks on alert today, ranked in a visit-first list for extension officers.
- Blind field check tool for soil EC on flagged vs healthy blocks: https://maazkhan-spec.github.io/waha-salinity-early-warning/field.html
- Voice notes in 7 languages: https://maazkhan-spec.github.io/waha-salinity-early-warning/alert.html

**Next:** field tests with farm workers and owners, and blind soil salt checks on flagged and healthy blocks. Demo video (2:51) and 8-slide deck are done: https://github.com/maazkhan-spec/waha-salinity-early-warning/blob/main/video/demo.mp4 · https://maazkhan-spec.github.io/waha-salinity-early-warning/pitch.html
