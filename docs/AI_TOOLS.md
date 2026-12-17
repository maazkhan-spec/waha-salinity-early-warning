# AI tools used

The hackathon encourages AI tools and asks us to list them.

| Tool | Used for |
|---|---|
| OpenAI GPT-6.2 Astra | Assisted with the browser playback-coverage fix and offline regression test. Synthetic audio is used for software QA only, not participant evidence. |
| Claude (Anthropic), in Claude Code | Planning, the satellite pipeline and dashboard code, documentation, first drafts of the worker voice-note scripts in Arabic, Urdu, Hindi, Malayalam, Bengali and Pashto |
| Microsoft neural text-to-speech (via the open-source `edge-tts` package) | Turning the fixed voice-note scripts into MP3 voice notes. Only the fixed scripts are sent, never farm or personal data |
| Claude in-app browser | Testing the dashboard pages during development |
| Microsoft neural text-to-speech (`edge-tts`, voice en-GB-RyanNeural) | The English narration of the demo video |
| HyperFrames (open-source HTML-to-video tool), with Claude writing the animation code | The animated scenes in the demo video (`video/motion/`): title, problem, crescent and block time-lapses from the real Sentinel-2 mosaics, alert phones, results and end card. Every number shown comes from the project's own data files |

No AI model decides the alerts: the alert rule is a fixed, transparent threshold rule in `pipeline/config.py`.
Every commit was made by a registered team member from their own GitHub account.
Translations drafted with AI: English, Arabic and Bengali were rated 5/5 for natural sound by native speakers in our online tests; Urdu, Hindi, Malayalam and Pashto are not yet checked by a native speaker. The test page questions ([site/data/test_ui.json](../site/data/test_ui.json)) are also drafted with AI in all seven languages; answers always reach the team in English.
