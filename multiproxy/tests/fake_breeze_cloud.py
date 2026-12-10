"""A stand-in for Breeze's hosted service (api.breeze.blue), for tests: the five routes breeze_cloud.py uses, answered the way the public docs describe them. It listens on
127.0.0.1 only. Never the real service and never a real key.

  fake = FakeBreeze(key="brz_stand-in-key-0123456789")
  await fake.start()                         # fake.base is "http://127.0.0.1:PORT"
  fake.calls                                 # [(method, path, query, headers lower-cased, json body or None)] of every request, in order
  fake.plan = "free"                         # what /v1/entitlements says
  fake.design_queue = [(429, {"code": "GENERATION_CONCURRENCY_EXCEEDED"}, {"Retry-After": "2"})]    # answers handed out first (status, body, headers), then the normal one
  fake.mode = "redirect" | "server-error" | "hang" | "junk"   # every route answers like this instead
"""
import asyncio
import base64

from aiohttp import web

PCM = bytes((i * 7) % 251 for i in range(48000))          # one second of raw 24 kHz 16-bit sound (stand-in bytes)
MP3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + bytes(range(64))          # not a real song: only bytes to carry through


class FakeBreeze:
    def __init__(self, key: str = "brz_stand-in-key-0123456789"):
        self.key = key
        self.plan = "free"
        self.mode = ""
        self.key_status = "active"
        self.design_queue: list = []
        self.balance_value = 396.5
        self.calls: list = []
        self.base = ""
        self._runner = None

    def _json(self, status: int, body: dict, headers=None):
        return web.json_response(body, status=status, headers=headers or {})

    async def _guard(self, request):
        body = None
        if request.can_read_body:
            try:
                body = await request.json()
            except ValueError:
                body = None
        self.calls.append((request.method, request.path, dict(request.query), {k.lower(): v for k, v in request.headers.items()}, body))
        if self.mode == "redirect":
            return web.Response(status=302, headers={"Location": "/v1/elsewhere"})
        if self.mode == "server-error":
            return self._json(500, {"ok": False, "code": "INTERNAL_ERROR", "detail": "boom", "error": "boom"})
        if self.mode == "hang":
            await asyncio.sleep(60)
        if self.mode == "junk":
            return web.Response(status=200, text="<html>not json</html>", content_type="text/html")
        if request.headers.get("xi-api-key") != self.key:
            return self._json(401, {"ok": False, "code": "AUTH_REQUIRED", "detail": "Authentication required.", "error": "Authentication required."})
        return None

    async def current(self, request):
        return await self._guard(request) or self._json(200, {"api_key": {"id": "k1", "name": "MultiProxy", "prefix": self.key[:12], "status": self.key_status,
                                                                        "credit_limit": None, "credit_used": 3.0, "credit_reserved": 0.0, "credit_remaining": None}})

    async def entitlements(self, request):
        return await self._guard(request) or self._json(200, {"plan_code": self.plan, "status": "free", "saved_voice_limit": 5, "saved_project_limit": 1,
                                                              "max_concurrent_generations": 1, "monthly_creative_credits": 0, "studio_long_form_access": False,
                                                              "commercial_use_allowed": False})

    async def balance(self, request):
        return await self._guard(request) or self._json(200, {"balance": self.balance_value, "balance_millicredits": int(self.balance_value * 1000), "settlement_pending": False, "topups": []})

    async def design(self, request):
        bad = await self._guard(request)
        if bad:
            return bad
        if self.design_queue:
            status, body, headers = self.design_queue.pop(0)
            return self._json(status, {"ok": False, "detail": "stand-in", "error": "stand-in", **body}, headers)
        if request.query.get("output_format", "").startswith("pcm_"):          # raw sound, as the cloud designer asks for it
            return self._json(200, {"text": "x", "usage": {"billable_units": 37}, "previews": [{"generated_voice_id": "gv_1", "audio_base_64": base64.b64encode(PCM).decode("ascii"), "media_type": "audio/pcm", "duration_secs": 1.0}]})
        return self._json(200, {"text": "x", "usage": {"text_characters": 41, "cjk_characters": 0, "other_characters": 41, "billable_units": 41},
                                "previews": [{"generated_voice_id": "gv_1", "audio_base_64": base64.b64encode(MP3).decode("ascii"), "media_type": "audio/mpeg", "duration_secs": 4.2}]})

    async def anything_else(self, request):
        await self._guard(request)
        return self._json(404, {"ok": False, "code": "RESOURCE_NOT_FOUND", "detail": "no", "error": "no"})

    async def start(self):
        app = web.Application()
        app.router.add_get("/v1/api-keys/current", self.current)
        app.router.add_get("/v1/entitlements", self.entitlements)
        app.router.add_get("/v1/balance", self.balance)
        app.router.add_post("/v1/voice-previews/design", self.design)
        app.router.add_route("*", "/{tail:.*}", self.anything_else)
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "127.0.0.1", 0)
        await site.start()
        self.base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
        return self

    async def stop(self):
        if self._runner:
            await self._runner.cleanup()

    def paths(self) -> list:
        return [c[1] for c in self.calls]
