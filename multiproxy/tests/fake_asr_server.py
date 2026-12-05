"""A stand-in for the audio.cpp engine's speech-to-text server (tests only). `--config <json>` like the real program; it listens on the config's port on 127.0.0.1,
answers /health, and answers POST /v1/audio/transcriptions the way the real one was seen to: 500 `unknown model id` for any id but the configured one, 500 for an Ogg file,
else {"text", "timing"}. What it received is written to `<config>.seen.json`."""
import argparse
import json
import sys

from aiohttp import web

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
args, _ = ap.parse_known_args()
cfg = json.load(open(args.config, encoding="utf-8"))
model = cfg["models"][0]
seen_path = args.config + ".seen.json"
SLOW = "--slow" in sys.argv


async def health(_):
    return web.json_response({"status": "ok"})


async def transcribe(request: web.Request):
    form = await request.post()
    f = form.get("file")
    data = f.file.read() if f is not None else b""
    rec = {"fields": sorted(k for k in form.keys()), "model": form.get("model"), "language": form.get("language"), "prompt": form.get("prompt"),
           "bytes": len(data), "riff": data[:4].decode("latin-1"), "mode": model.get("mode"), "family": model.get("family"), "path": model.get("path")}
    with open(seen_path, "w", encoding="utf-8") as out:
        json.dump(rec, out)
    if form.get("model") != model["id"]:
        return web.json_response({"error": f"unknown model id: {form.get('model')}"}, status=500)
    if data[:4] == b"OggS":
        return web.json_response({"error": "input is Ogg"}, status=500)
    return web.json_response({"text": f"heard {len(data)} bytes in {form.get('language') or 'any language'}", "timing": {"total_ms": 5}})


app = web.Application(client_max_size=64 * 1024 * 1024)
app.router.add_get("/health", health)
app.router.add_post("/v1/audio/transcriptions", transcribe)
web.run_app(app, host="127.0.0.1", port=cfg["port"], print=None)
