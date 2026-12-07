# AI tools used

The hackathon encourages AI tools and asks us to list them.

| Tool | Used for |
|---|---|
| Claude (Anthropic), in Claude Code | Planning, the satellite pipeline and dashboard code, documentation, first drafts of the worker voice-note scripts in Arabic, Urdu, Hindi, Malayalam, Bengali and Pashto |
| Microsoft neural text-to-speech (via the open-source `edge-tts` package) | Turning the fixed voice-note scripts into MP3 voice notes. Only the fixed scripts are sent, never farm or personal data |
| Claude in-app browser | Testing the dashboard pages during development |

No AI model decides the alerts: the alert rule is a fixed, transparent threshold rule in `pipeline/config.py`.
Every commit was made by a registered team member from their own GitHub account.
Translations drafted with AI are checked by native speakers during field tests.
