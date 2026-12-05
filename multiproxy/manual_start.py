"""The Settings switch "Start local models myself" (2026-11-22): with it on, MultiProxy never starts a local model or engine on this PC by itself.

Saved as `start_models_myself` in the settings file (off by default, so nothing changes for anyone who does not touch it). Read live at every automatic start, so no restart is
needed. What it stops: the models that start when MultiProxy opens, the keep-warm of a local Ollama model, the restart of a model after a crash, the graphics-memory guard
starting a model again, and the quick-decision / voice / speech-to-text engines starting on their own. What it never stops: a person pressing Start, Restart, a test or a
benchmark. Every word of the switch lives here, in one place (the Settings page gets them from `/config/settings`).
"""

KEY = "start_models_myself"

WORDS = {
    "title": "Start local models myself",
    "hint": "On: local models wait until you press Start. Off: they start on their own when MultiProxy opens.",
    "refused": "Model not started · Press Start on the Models page, or turn off Start local models myself.",          # Gemini's words (2026-12-04); no **bold** marks: this also goes to SkyrimNet as the error text
}


def is_on(cfg: dict) -> bool:
    return bool((cfg or {}).get(KEY))
