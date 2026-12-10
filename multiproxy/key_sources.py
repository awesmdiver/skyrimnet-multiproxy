"""Ready-made "paste a key" sources with a small free allowance (2026-10-06): Mistral, Groq and Cloudflare Workers AI.

Each one is plain data here (an address, a prefix, what to show, which settings it takes); `multiproxy.py` loops over `SOURCES` wherever it used to name one provider, so adding a
fourth is a new entry, not a new copy of forty places. They all speak the OpenAI shape, so the existing shared call code does the work.

What was checked and when (read 2026-10-06; this field changes weekly, so re-check before trusting a number):
  * Mistral: chat at https://api.mistral.ai/v1/chat/completions; the free plan exists, is small, and Mistral's own help page says it "may use your data (input and output) to train" its
    models on the free plan unless you opt out (help.mistral.ai article 347617, dated 2026-08-31). Model names from docs.mistral.ai's model overview.
  * Groq: https://api.groq.com/openai/v1; free limits per model are 30 requests a minute but only 8,000 tokens a minute and 200,000 a day (console.groq.com/docs/rate-limits), so a busy
    scene runs out in a minute or two. Its model list changes often (eight models were shut down this summer): the list is read live, the three below are only the fallback.
  * Cloudflare Workers AI: https://api.cloudflare.com/client/v4/accounts/<account id>/ai/v1; 10,000 "neurons" a day free (developers.cloudflare.com/workers-ai/platform/pricing/), which is
    a few hundred replies a day on the cheaper models. It needs an Account ID and a token: MultiProxy takes them in one box as `ACCOUNTID:TOKEN` (its own convention; Cloudflare has
    no single key). No model list is offered on that route, so the models below are the list.
  * NVIDIA NIM is NOT here: its API Trial Terms of Service (sections 1.2 and 1.4) allow "internal testing and evaluation purposes, not in production".
"""
import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class KeySource:
    id: str                       # also the config.json name stem (`<id>_api_key`), the route stem (`/config/<id>-key`) and the Concurrency ini line
    pill: str                     # the short name on the picker
    name: str                     # the panel's name
    prefix: str                   # the model-name prefix, `<id>/`
    base_url: str                 # `{account}` is filled from the saved key for Cloudflare
    models_path: Optional[str]    # the live model list, or None when the service offers none on this route
    placeholder: str
    help_html: str                # one plain note under the panel title
    rows: tuple                   # the fallback / only model list: (id, name, note)
    allowed: frozenset            # the settings it takes (anything else is not sent)
    max_tokens_param: str = "max_tokens"
    console: str = ""             # where a key is made (named in "didn't accept this key")
    limit_default: int = 0        # how many requests at once by default (0 = no limit): see [Concurrency] in multiproxy.ini
    skip_words: tuple = ()        # a live-list model whose id has one of these words is not a chat model
    any_hint: str = ""            # the "type your own" shape
    account_in_key: bool = False  # the saved key is `ACCOUNTID:TOKEN`
    auth_scheme: str = "Bearer"   # the word before the key in the Authorization header (Inworld wants `Basic`, with the key exactly as its Portal shows it)
    models_url: str = ""          # the live list's own full address when it is not `base_url + models_path` (Inworld's list lives on another path)
    list_needs: str = ""          # a row of the live list is a chat model only when its `endpoints` has this path (empty: no such check)
    tag: str = "free allowance"   # the picker's small tag
    paid: bool = False            # pay as you go (Routing's cost chip says Paid), not a free allowance
    redact_key: bool = False      # the saved key has no recognisable start, so the exact saved key is masked in the log
    own: bool = False             # one the player added themselves (a name, a web address and a key: "Add your own")
    cost_unknown: bool = False    # a paid key whose prices MultiProxy does not read: the cost shows as "Cost unknown" (never a guess)

    @property
    def config_key(self) -> str:
        return f"{self.id}_api_key"

    @property
    def ini_key(self) -> str:
        return {"mistral": "Mistral", "groq": "Groq", "cloudflare": "Cloudflare", "inworld": "Inworld", "qwen": "Qwen"}.get(self.id, self.id.capitalize())

    @property
    def any(self) -> str:
        return self.any_hint or f"{self.prefix}MODEL"


_BASIC = frozenset({"temperature", "top_p", "stream", "stop", "seed", "max_tokens", "max_completion_tokens", "frequency_penalty", "presence_penalty", "response_format"})

SOURCES = (
    KeySource(
        id="cloudflare", pill="Cloudflare", name="Cloudflare Workers AI (free allowance)", prefix="cloudflare/",
        base_url="https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1", models_path=None,
        placeholder="Paste your Account ID, a colon, then your token",
        help_html='Open <a href="https://dash.cloudflare.com" target="_blank">dash.cloudflare.com</a>, go to Workers AI, press Use REST API, and make a token. '
                  'Paste your Account ID, a colon (:) and the token in the box. The free allowance is a few hundred replies a day. (More in Help)',
        rows=(("cloudflare/@cf/qwen/qwen3-30b-a3b-fp8", "Qwen3 30B", "Good value: about 400 replies a day"),
              ("cloudflare/@cf/meta/llama-3.3-70b-instruct-fp8-fast", "Llama 3.3 70B", "The strongest: about 70 replies a day"),
              ("cloudflare/@cf/openai/gpt-oss-120b", "GPT-OSS 120B", "Big: about 85 replies a day"),
              ("cloudflare/@cf/openai/gpt-oss-20b", "GPT-OSS 20B", "About 160 replies a day"),
              ("cloudflare/@cf/mistralai/mistral-small-3.1-24b-instruct", "Mistral Small 3.1", "About 90 replies a day"),
              ("cloudflare/@cf/meta/llama-3.1-8b-instruct-fp8", "Llama 3.1 8B", "About 200 replies a day"),
              ("cloudflare/@cf/ibm-granite/granite-4.0-h-micro", "Granite 4.0 Micro", "Small, but about 1,300 replies a day")),
        allowed=frozenset({"temperature", "top_p", "stream", "seed", "max_tokens", "frequency_penalty", "presence_penalty", "response_format"}),
        console="dash.cloudflare.com", any_hint="cloudflare/@cf/MAKER/MODEL", account_in_key=True,
    ),
    KeySource(
        id="mistral", pill="Mistral", name="Mistral (free allowance)", prefix="mistral/", base_url="https://api.mistral.ai/v1", models_path="/models",
        placeholder="Paste your Mistral key",
        help_html='Get a key at <a href="https://console.mistral.ai" target="_blank">console.mistral.ai</a>. The free plan is small, and Mistral may use what you send to train its AI '
                  'unless you switch that off in its Privacy settings. (More in Help)',
        rows=(("mistral/mistral-small-2603", "Mistral Small 4", "Small and cheap: try this one first"),
              ("mistral/mistral-large-2512", "Mistral Large 3", "The strongest, a bit slower"),
              ("mistral/ministral-3-14b-2512", "Ministral 14B", "Small and quick"),
              ("mistral/ministral-3-8b-2512", "Ministral 8B", "Smaller and quicker")),
        allowed=frozenset({"temperature", "top_p", "stream", "stop", "max_tokens", "frequency_penalty", "presence_penalty", "response_format"}),    # (no seed: Mistral calls it random_seed)
        console="console.mistral.ai", limit_default=2, skip_words=("embed", "moderation", "ocr", "voxtral", "transcri", "tts"),
    ),
    KeySource(
        id="groq", pill="Groq", name="Groq (free allowance)", prefix="groq/", base_url="https://api.groq.com/openai/v1", models_path="/models",
        placeholder="Paste your Groq key",
        help_html='Get a key at <a href="https://console.groq.com/keys" target="_blank">console.groq.com</a>. The free allowance is very small, so a busy scene runs out within minutes. (More in Help)',
        rows=(("groq/openai/gpt-oss-120b", "GPT-OSS 120B", "The biggest on Groq; it thinks before it speaks"),
              ("groq/openai/gpt-oss-20b", "GPT-OSS 20B", "The smaller one, good for short lines"),
              ("groq/qwen/qwen3.8-27b", "Qwen3.8 27B", "A preview: it may disappear")),
        allowed=_BASIC - {"max_tokens"}, max_tokens_param="max_completion_tokens",
        console="console.groq.com", limit_default=2, skip_words=("whisper", "orpheus", "guard", "safeguard", "tts", "compound", "embed"),
    ),
    KeySource(
        id="inworld", pill="Inworld", name="Inworld (pay as you go)", prefix="inworld/", base_url="https://api.inworld.ai/v1", models_path="/models",
        models_url="https://api.inworld.ai/llm/v1alpha/models?endpoints=/v1/chat/completions", list_needs="/v1/chat/completions", auth_scheme="Basic",
        placeholder="Paste your Inworld key",
        help_html='Make a key at <a href="https://platform.inworld.ai" target="_blank">platform.inworld.ai</a>: paste the key exactly as the Portal shows it. '
                  'The same key also answers decisions, and can speak and listen in the Voice tab. (More in Help)',
        rows=(("inworld/openai/gpt-5.4", "GPT-5.4", "An example: the live list shows what your key can use"),),
        allowed=frozenset({"temperature", "top_p", "stream", "stream_options", "stop", "seed", "max_tokens", "max_completion_tokens", "frequency_penalty", "presence_penalty",
                           "response_format", "tools", "tool_choice", "parallel_tool_calls", "reasoning_effort", "user"}),
        console="platform.inworld.ai", limit_default=4, any_hint="inworld/MAKER/MODEL", tag="pay as you go", paid=True, redact_key=True,
    ),
    KeySource(
        id="qwen", pill="Qwen Cloud", name="Qwen Cloud (pay as you go)", prefix="qwen/", base_url="https://ap-southeast-1.maas.qwencloudapi.com/compatible-mode/v1", models_path="/models",
        placeholder="Paste your Qwen Cloud key (sk-…)",
        help_html='Get a key at <a href="https://home.qwencloud.com/api-keys" target="_blank">home.qwencloud.com</a> (Alibaba Cloud Model Studio works too). '
                  'The same key also answers decisions. (More in Help)',
        rows=(("qwen/qwen-plus", "Qwen Plus", "Try this one first"),
              ("qwen/qwen-flash", "Qwen Flash", "The cheapest"),
              ("qwen/qwen-max", "Qwen Max", "The strongest of the three")),
        allowed=frozenset({"temperature", "top_p", "stream", "stream_options", "stop", "seed", "max_tokens", "frequency_penalty", "presence_penalty", "response_format"}),
        console="home.qwencloud.com", skip_words=("embed", "rerank", "tts", "asr", "realtime", "wanx", "wan2", "image", "ocr", "paraformer", "cosyvoice", "sambert",
                                                  "sensevoice", "gummy", "livetranslate"),
        tag="pay as you go", paid=True, redact_key=True, cost_unknown=True,
    ),
)

# ---- a key that works in one region only (Qwen Cloud, 2026-12-05) ----------------------------------------------------------------------------------------
# Alibaba's keys are bound to the region they were made in (another region answers 401), and there are two families of address: Qwen Cloud's own (qwencloudapi.com, where
# qwencloud.com's "Get API keys" leads today) and Alibaba Cloud Model Studio's older DashScope one (dashscope*.aliyuncs.com, "still available"). The player is never asked: on
# Save each address is tried in this order (Singapore, the international one, first; then the US; then Beijing) and the first that accepts the key is remembered with that key.
# Only these addresses are ever tried, so a key can never be sent anywhere else. (Public docs read 2026-12-05: alibabacloud.com/help/en/model-studio/base-url and
# docs.qwencloud.com/developer-guides/getting-started/regions.)
REGIONS = {
    "qwen": [
        "https://ap-southeast-1.maas.qwencloudapi.com/compatible-mode/v1",      # Qwen Cloud, Singapore
        "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",               # Model Studio, Singapore
        "https://us-east-1.maas.qwencloudapi.com/compatible-mode/v1",           # Qwen Cloud, US (Virginia)
        "https://dashscope-us.aliyuncs.com/compatible-mode/v1",                 # Model Studio, US (Virginia)
        "https://cn-beijing.maas.qwencloudapi.com/compatible-mode/v1",          # Qwen Cloud, Beijing
        "https://dashscope.aliyuncs.com/compatible-mode/v1",                    # Model Studio, Beijing
    ],
}
REGION_CONFIG = "{id}_region"          # config.json: the address that accepted the saved key ("qwen_region")
REGION_REFUSED = "Key not accepted · {name} said no to this key in every region. Check it, then press **Save**."
_REGION: dict = {}                     # source id -> (the key, the address that accepted it)


def has_regions(src: "KeySource") -> bool:
    return src.id in REGIONS


def region_address(src: "KeySource", key: Optional[str]) -> Optional[str]:
    """The address remembered for this exact key, or None (a new key is looked for again)."""
    got = _REGION.get(src.id)
    return got[1] if got and key and got[0] == key and got[1] in REGIONS.get(src.id, ()) else None


def remember_region(src: "KeySource", key: Optional[str], address: Optional[str]) -> None:
    """Remember (or, with no address, forget) where this key works. Only one of the source's own addresses is ever kept."""
    if key and address in REGIONS.get(src.id, ()):
        _REGION[src.id] = (key, address)
    else:
        _REGION.pop(src.id, None)
BY_ID = {s.id: s for s in SOURCES}          # (the player's own are added and removed here too: set_own)
_OWN: list = []                              # the player's own providers, in the order they were added (set_own)


def all_sources() -> tuple:
    """The ready-made sources, then the player's own."""
    return SOURCES + tuple(_OWN)

_ACCOUNT_KEY = re.compile(r"^([0-9A-Fa-f]{32}):(\S{8,})$")
ACCOUNT_KEY_WRONG = "Key format looks wrong · Paste your Account ID, a colon (:), then your token, with no spaces."


def match(model: str) -> Optional[KeySource]:
    low = str(model or "").lower()
    return next((s for s in all_sources() if low.startswith(s.prefix)), None)


def strip_prefix(model: str) -> str:
    src = match(model)
    return model[len(src.prefix):] if src else model


def split_key(src: KeySource, saved: Optional[str]) -> tuple:
    """(address to call, the bearer token) for a saved key. Cloudflare's box holds `ACCOUNTID:TOKEN`; the others are just the key. A key that can't be split gives a bad address,
    which the service itself then refuses: nothing here can send a key anywhere but that service's own address."""
    if has_regions(src):
        return region_address(src, saved) or REGIONS[src.id][0], saved
    if not src.account_in_key:
        return src.base_url, saved
    m = _ACCOUNT_KEY.match(saved or "")
    if not m:
        return src.base_url.format(account="invalid"), saved
    return src.base_url.format(account=m.group(1)), m.group(2)


INWORLD_KEY_WRONG = "Key format looks wrong · Paste just the key, with no spaces and without Basic."


def key_problem(src: KeySource, key: str) -> Optional[str]:
    """A plain reason a pasted key can't be right (checked before it is saved), or None."""
    if src.auth_scheme != "Bearer" and re.search(r"\s", key):
        return INWORLD_KEY_WRONG          # (also keeps a line break from ever reaching a header)
    if src.account_in_key and not _ACCOUNT_KEY.match(key):
        return ACCOUNT_KEY_WRONG
    return None


def auth_header(src: KeySource, token: Optional[str]) -> dict:
    """The extra Authorization header a source needs when it is not the usual `Bearer` ({} otherwise: the shared call code adds Bearer itself)."""
    return {"Authorization": f"{src.auth_scheme} {token}"} if src.auth_scheme != "Bearer" and token else {}


def list_url(src: KeySource, address: str) -> str:
    return src.models_url or address + (src.models_path or "")


def model_row(src: KeySource, entry: dict) -> Optional[list]:
    """[prefix + id, name, note] for one entry of a live list, or None when it isn't a chat model."""
    if src.list_needs and isinstance(entry.get("endpoints"), list) and src.list_needs not in entry["endpoints"]:
        return None
    name = str(entry.get("id") or "").strip()
    if not name or any(w in name.lower() for w in src.skip_words):
        return None
    return [f"{src.prefix}{name}", name, ""]


# ---- the player's own providers ("Add your own", 2026-12-05) ---------------------------------------------------------------------------------------------
# Any service that speaks OpenAI's shape: a name, a web address and a key. The name becomes the model prefix ("Qwen Cloud" -> `qwencloud/`). Saved in config.json under
# "own_providers" ([{id, name, address, key}]), next to the other keys. Nothing is checked about the address but its start (http:// or https://): it is the player's own choice.
OWN_CONFIG = "own_providers"
OWN_MAX = 20                  # (more than enough; keeps a runaway page from filling the file)
OWN_NAME_MAX = 40
OWN_ADDRESS_MAX = 300
_OWN_ALLOWED = frozenset({"temperature", "top_p", "stream", "stop", "seed", "max_tokens", "frequency_penalty", "presence_penalty", "response_format"})
_ADDRESS = re.compile(r"^https?://[^\s/?#@]+(?:[/?#]\S*)?$", re.I)

# The words (placeholder copy: the design side runs them through a Gemini pass)
OWN_WORDS = {
    "name_missing": "Name needed · Give it a short name.",
    "name_long": f"Name too long · Keep it under {OWN_NAME_MAX} characters.",
    "name_taken": "Name already used · `{prefix}` is already one of MultiProxy's providers. Pick a different name.",
    "name_taken_own": "Name already used · You already have a provider called `{prefix}`. Pick a different name.",
    "address_bad": "Web address looks wrong · It must start with `http://` or `https://`.",
    "key_missing": "Key needed · Paste the key.",
    "key_bad": "Key looks wrong · Paste just the key, with no spaces.",
    "too_many": f"Too many providers · You can add up to {OWN_MAX}. Remove one first.",
    "refused": "Key not accepted · {name} said no to this key. Check it, then press **Save**.",
    "unreached": "Address not reached · Check `{host}` in the service's docs, then press **Save**.",
}


def own_slug(name: str) -> str:
    """The model prefix a name gives: lower case, only letters and digits ("Qwen Cloud" -> "qwencloud")."""
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def own_host(address: str) -> str:
    """The address's host, for the words ("dashscope-intl.aliyuncs.com")."""
    m = re.match(r"^[a-z]+://([^/?#]+)", str(address or ""), re.I)
    return m.group(1) if m else str(address or "")


def clean_address(address: str) -> str:
    return str(address or "").strip().rstrip("/")


def address_ok(address: str) -> bool:
    a = clean_address(address)
    return bool(a) and len(a) <= OWN_ADDRESS_MAX and bool(_ADDRESS.match(a))


def own_source(cid: str, name: str, address: str) -> KeySource:
    """A KeySource for one of the player's own: the same shape and the same call code as the ready-made ones."""
    host = own_host(address)
    return KeySource(
        id=cid, pill=name, name=name, prefix=f"{cid}/", base_url=clean_address(address), models_path="/models",
        placeholder="Paste your key", help_html="", rows=(), allowed=_OWN_ALLOWED,
        console=host, any_hint=f"{cid}/MODEL", tag="your own", paid=True, redact_key=True, own=True,
    )


def own_from_config(cfg: dict) -> list:
    """[(KeySource, key)] for the player's own providers saved in config.json (a broken entry is skipped)."""
    out, seen = [], set()
    for e in (cfg.get(OWN_CONFIG) or [])[:OWN_MAX] if isinstance(cfg.get(OWN_CONFIG), list) else []:
        if not isinstance(e, dict):
            continue
        name, address = str(e.get("name") or "").strip(), str(e.get("address") or "")
        cid = own_slug(name)
        if not cid or cid in seen or cid in {s.id for s in SOURCES} or not address_ok(address):
            continue
        seen.add(cid)
        out.append((own_source(cid, name, address), str(e.get("key") or "") or None))
    return out


def set_own(sources: list) -> None:
    """The player's own providers are now exactly these (in this order)."""
    for s in _OWN:
        BY_ID.pop(s.id, None)
    _OWN[:] = list(sources)
    for s in _OWN:
        BY_ID[s.id] = s


def own_sources() -> tuple:
    return tuple(_OWN)
