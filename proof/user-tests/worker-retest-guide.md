# WAHA worker voice-note retest

Use this guide to check whether workers understand the revised recording. This is a comprehension test, not a field trial or irrigation instruction.

## Before a session

1. Ask which language the participant is most comfortable using. For an independent language review, ask a native speaker to check the recording and the test questions separately: wording, pronunciation and whether the warning is unmistakable. Do not use an unchecked recording as an operational farm alert.
2. Send only the link for the chosen language from the table after the language-link update is deployed. Until then, open the [test page](https://maazkhan-spec.github.io/waha-salinity-early-warning/test.html) and pick the language at the top. Check that the participant sees their chosen language; they can override the link using the picker.
3. Explain that participation is optional and that an anonymous result is shared only if they choose to send it. Get consent before playing the note or collecting answers. If consent is declined or withdrawn, stop without recording a result. Use a fresh page for each participant, especially on a shared phone.

| Preferred language | Test link |
| --- | --- |
| Urdu | [Open in Urdu](https://maazkhan-spec.github.io/waha-salinity-early-warning/test.html?lang=ur) |
| Hindi | [Open in Hindi](https://maazkhan-spec.github.io/waha-salinity-early-warning/test.html?lang=hi) |
| Malayalam | [Open in Malayalam](https://maazkhan-spec.github.io/waha-salinity-early-warning/test.html?lang=ml) |
| Pashto | [Open in Pashto](https://maazkhan-spec.github.io/waha-salinity-early-warning/test.html?lang=ps) |

## During the session

Use a neutral introduction: “Imagine this voice note arrived while you were working on a date farm. Listen as you normally would, then answer the questions about what you heard. It’s OK if you’re not sure.” Do not mention the answer to the water question, list the actions in advance, or correct an answer before the participant finishes. If they need a replay or help using the controls, let them continue and note that help was given. Do not replace a participant’s answer with your interpretation.

## After the session

- The participant chooses whether to generate and send the result. Before recording or publishing, remove names, phone numbers, photos and identifying farm details from any free text. Do not copy WhatsApp or email contact details into the test log.
- Record only consented, actual sessions in [the existing test log](test_log.csv). Keep the role and language explicit; do not count language reviewers or non-workers as farm-worker testers. In `what_they_tried`, identify the revised recording and whether playback reached the end, the unique-audio percentage, any starts/resumes, and assistance if observed. Playback coverage is not proof the person listened or understood.
- Preserve the participant’s water response verbatim in the `repeat_actions` field alongside the action answers. Keep blank, wrong and “don’t remember” answers distinct. Review answers only after collection; highlight continued confusion about adding water without quietly changing the voice script or declaring the warning validated.
- Keep software QA, synthetic audio, and language review out of participant totals. This guide does not claim any new tests were completed.
