"""A stand-in for the second Breeze engine (breeze-server), for tests: its command line, its /health shape, its multipart speech request answered with chunked raw 24 kHz 16-bit PCM,
its slots (`--parallel N`; a line with `cfg_scale` above 1 takes two; no free slot: 409 {"error":"busy"}), and the start-up lines it prints about the graphics card. Knobs (environment):

  FAKE_B_CHUNKS       pieces per line (default 6), each 0.1 s of sound; every other piece is cut at an ODD byte so a split sample has to be carried
  FAKE_B_DELAY        seconds between pieces (default 0.05)
  FAKE_B_CARD         "discrete" (default: Vulkan0 is the separate card) or "igpu" (Vulkan0 is the integrated one while a separate card is present) or "silent" (prints no device lines)
  FAKE_B_EXIT         exit at once, printing this text (a bind failure, a blocked start)
  FAKE_B_DIE_AFTER    the Nth piece of the Mth request: "M:N" (e.g. "2:3") kills the program in the middle of a line; "1:0" kills it before any sound
  FAKE_B_BUSY_FIRST   the first N speech requests are answered 409
  FAKE_B_LOG          a file: one JSON line per speech request (field NAMES, text length, the slots in use then); the program's own output never carries a line's text
  FAKE_B_HEALTH       "wrong": /health answers a different shape (another service)
"""
import asyncio
import json
import os
import sys

from aiohttp import web


def main():
    a = sys.argv[1:]
    if "--help" in a:
        print("usage: breeze-server <model.gguf> [--host H] [--port P] [--parallel N] [--ws-port P] [--voices-dir PATH]")
        return
    if os.environ.get("FAKE_B_EXIT"):
        print(os.environ["FAKE_B_EXIT"], flush=True)
        sys.exit(1)
    opt = {k: a[i + 1] for i, k in enumerate(a[:-1]) if k.startswith("--")}
    host, port, par = opt.get("--host", "127.0.0.1"), int(opt.get("--port", 8080)), int(opt.get("--parallel", 1))
    card = os.environ.get("FAKE_B_CARD", "discrete")
    if card != "silent":
        print("ggml_vulkan: Found 2 Vulkan devices:", flush=True)
        names = [("NVIDIA GeForce RTX 5090", "NVIDIA", 0), ("Intel(R) Graphics", "Intel Corporation", 1)]
        if card == "igpu":
            names = names[::-1]
        for i, (n, v, u) in enumerate(names):
            print(f"ggml_vulkan: {i} = {n} ({v}) | uma: {u} | fp16: 1", flush=True)
        print("loading model ...\nbackend: Vulkan0, sample rate: 24000", flush=True)
    state = {"used": 0, "requests": 0}
    due = os.environ.get("FAKE_B_DIE_AFTER", "")
    die_req, die_piece = (int(x) for x in due.split(":")) if due else (0, 0)
    busy_first = int(os.environ.get("FAKE_B_BUSY_FIRST", "0"))

    async def health(_):
        if os.environ.get("FAKE_B_HEALTH") == "wrong":
            return web.json_response({"hello": "I am a different service"})
        body = {"status": "ok", "sample_rate": 24000, "ws_port": 0}                      # (the v0.1.7 release's own shape: no `loaded`, no `busy`)
        if os.environ.get("FAKE_B_LOADED"):
            body["loaded"] = os.environ["FAKE_B_LOADED"] == "true"
        return web.json_response(body)

    async def speech(request):
        form = await request.post()
        state["requests"] += 1
        n = state["requests"]
        text = str(form.get("text") or "")
        weight = 2 if float(form.get("cfg_scale") or 1) > 1 else 1
        if os.environ.get("FAKE_B_LOG"):
            with open(os.environ["FAKE_B_LOG"], "a", encoding="utf-8") as f:
                f.write(json.dumps({"n": n, "fields": sorted(form.keys()), "chars": len(text), "in_use": state["used"], "weight": weight, "parallel": par,
                                    "ref_bytes": len(form["ref_audio"].file.read()) if "ref_audio" in form else None, "ref_text": form.get("ref_text"), "text": text}) + "\n")
        if n <= busy_first or state["used"] + min(weight, par) > par:
            return web.json_response({"error": "busy"}, status=409)
        state["used"] += min(weight, par)
        try:
            resp = web.StreamResponse(status=200, headers={"Content-Type": "application/octet-stream", "X-Sample-Rate": "24000", "X-Sample-Format": "s16le"})
            await resp.prepare(request)
            for i in range(int(os.environ.get("FAKE_B_CHUNKS", "6"))):
                if die_req == n and die_piece == i:
                    os._exit(7)
                await asyncio.sleep(float(os.environ.get("FAKE_B_DELAY", "0.05")))
                pcm = bytes(((j * 7) % 200) for j in range(4800))
                if i % 2 == 1:
                    await resp.write(pcm[:2401])
                    await resp.write(pcm[2401:])
                else:
                    await resp.write(pcm)
            await resp.write_eof()
            return resp
        finally:
            state["used"] -= min(weight, par)

    app = web.Application()
    app.router.add_get("/health", health)
    app.router.add_post("/v1/audio/speech", speech)

    async def run():
        runner = web.AppRunner(app)
        await runner.setup()
        try:
            await web.TCPSite(runner, host, port).start()
        except OSError as e:
            print(f"failed to listen on {host}:{port}: address already in use ({e.__class__.__name__})", flush=True)
            sys.exit(1)
        print(f"listening on http://{host}:{port}", flush=True)
        while True:
            await asyncio.sleep(3600)
    asyncio.run(run())


if __name__ == "__main__":
    main()
