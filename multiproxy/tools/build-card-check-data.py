"""Writes tools/card-check-data.json: every download the "does it work on my card" kit makes, with its pinned size and checksum, copied from MultiProxy's own tables
(so the kit cannot drift from what MultiProxy installs). Run it from the repo root after any change to the engine or model tables:  py tools/build-card-check-data.py
`tests/test_card_check.py` fails when the file is out of date."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import decision_engine as de          # noqa: E402
import local_models as lm             # noqa: E402
import stt_local                      # noqa: E402
import voice_engine as ve             # noqa: E402

HF = "https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/e36610ac69b5262e914a52635324050bee8f1ad2/"      # the commit the voices use (voice_engine.ASR_FILE)
# Not in MultiProxy's tables yet (listening-test candidates, verified against the publisher's listing in docs/experiments/2026-11-21-cpu-voices.md)
MOSS = {"name": "moss-tts-nano-100m-q8_0.gguf", "url": HF + "MOSS-TTS-Nano-100M-GGUF/moss-tts-nano-100m-q8_0.gguf", "size": 193337984,
        "sha256": "3b9c138ce4093514b6493b77abaf3e62f4d2ac58412616d2f7ee89cca28be388"}
POCKET = {"name": "pocket-tts-english-q8_0.gguf", "url": HF + "PocketTTS-GGUF/english/pocket-tts-english-q8_0.gguf", "size": 127856704,
          "sha256": "0315406421d515d9ffbde49ed998832ff2962562ef8abde440c85fa0a27d8b2a"}
POCKET_VOICE = {"name": "alba.safetensors", "url": HF + "PocketTTS-GGUF/english/embeddings/alba.safetensors", "size": 6194424,
                "sha256": "69c32db63ca56843d994f81f343f62e0bf2d73f7e4c9bc73e44bb1110b1d8845"}
LINES = ["Hail, friend! Come in out of the cold and warm yourself by the fire.", "One more step and I will cut you down where you stand.",
         "Keep your voice down. The guards are listening, and they are not our friends.", "The mountain pass is closed by snow, so you must take the long road around.",
         "A dragon! There is a dragon circling the tower, run for your lives!"]


def f(name, size, sha, url):
    return {"name": name, "size": size, "sha256": sha, "url": url}


def llama(table):
    return {kind: [f(n, s, h, lm.engine_url(lm.LLAMA_CPP_BUILD, n)) for n, s, h in files] for kind, files in table.items()}


def audio(b):
    return {"label": b.label, "backend": b.backend, "system": b.system, "needs_speed_check": b.needs_speed_check,
            "files": [f(x.name, x.size, x.sha256, x.url) for x in b.files]}


def build() -> dict:
    laya = de.MODELS["laya"]
    scenario = next(s for s in __import__("decision_test").SCENARIOS if s[0] == "combat")
    dt = __import__("decision_test")
    return {
        "version": 1,
        "llama": {"build": lm.LLAMA_CPP_BUILD, "windows": llama(lm.ENGINE_FILES), "linux": llama(lm.ENGINE_FILES_LINUX)},
        "audio": {"engine_version": ve.ENGINE_VERSION, "builds": {k: audio(b) for k, b in ve.BUILDS.items()}},
        "models": {
            "laya": {"file": f(laya.model.name, laya.model.size, laya.model.sha256, laya.model.url), "extra_args": list(laya.extra_args)},
            "moss": {"file": MOSS, "family": "moss_tts_nano"},
            "pocket": {"file": POCKET, "voice": POCKET_VOICE, "family": "pocket_tts"},
            "moonshine": {"file": {"name": stt_local.MODELS["moonshine"].file.name, "url": stt_local.MODELS["moonshine"].file.url, "size": stt_local.MODELS["moonshine"].file.size,
                                   "sha256": stt_local.MODELS["moonshine"].file.sha256}, "family": stt_local.MODELS["moonshine"].family},
        },
        "rules": {"speed_limit_rtf": ve.SPEED_LIMIT_RTF, "driver_min_cuda13": ve.DRIVER_MIN_CUDA13, "driver_min_cuda12": ve.DRIVER_MIN_CUDA12, "driver_min_cuda12_linux": ve.DRIVER_MIN_CUDA12_LINUX,
                  "linux_vulkan_measured": ve.LINUX_VULKAN_MEASURED, "cuda_needs": {k: list(v) for k, v in lm._CUDA_NEEDS.items()}},
        "lines": LINES,
        "decision": {"state": scenario[2], "questions": {q[0]: dt.typed_question(*q) for q in scenario[3]}},
    }


if __name__ == "__main__":
    out = ROOT / "tools" / "card-check-data.json"
    out.write_text(json.dumps(build(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("written", out)
