"""Nano-GPT subscriptions: which models a subscription includes, and which one MultiProxy proposes first.

A Nano-GPT subscription covers only some models; any other model is billed from the balance, and a subscriber with no balance gets
"Insufficient USD balance". So when the person has a subscription, only the models it includes are offered and defaulted.

Public docs (docs.nano-gpt.com, read 2026-11-20):
  * GET https://api.nano-gpt.com/api/subscription/v1/models  -> {"object": "list", "data": [{"id": ...}, ...]}; always only the models the
    subscription includes. The key is optional there (it only adds personal pricing).
  * GET https://api.nano-gpt.com/api/subscription/v1/usage (inference key) -> {"active": bool, "state": "active"|"grace"|"inactive", ...};
    this is what tells a subscriber from a person with a balance only, because the models list above is the same for everybody.
No subscription, or either answer missing or odd: nothing here changes what MultiProxy did before (the old defaults).
"""
from typing import Optional

SUBSCRIPTION_MODELS_URL = "https://api.nano-gpt.com/api/subscription/v1/models"
SUBSCRIPTION_USAGE_URL = "https://api.nano-gpt.com/api/subscription/v1/usage"

# What the picker and decisions used before this check, and still use with no subscription.
OLD_DEFAULT = "gpt-4o-mini"
# The default for a subscriber when the live list cannot be read: named in Nano-GPT's own docs as "included in subscriptions".
FALLBACK_DEFAULT = "deepseek/deepseek-v4-flash-latest"
# Tried in this order against the live list (cheap and quick first); the first one the subscription includes is the default.
PREFERRED = (FALLBACK_DEFAULT, "minimax/minimax-m3.1-flash")
MAX_OFFERED = 12
INCLUDED_NOTE = "Included in your subscription"          # the only mark: a model the subscription does not include carries no words (director, 2026-11-29)


def has_subscription(usage) -> bool:
    """True when the usage answer says the account has a subscription (active, or in its grace period)."""
    if not isinstance(usage, dict):
        return False
    return usage.get("active") is True or usage.get("state") in ("active", "grace")


def included_ids(listing) -> list:
    """The model ids in the subscription list answer, in order, no repeats. Anything odd gives an empty list."""
    rows = listing.get("data") if isinstance(listing, dict) else None
    out: list = []
    for m in rows if isinstance(rows, list) else []:
        mid = m.get("id") if isinstance(m, dict) else None
        if isinstance(mid, str) and mid and mid not in out:
            out.append(mid)
    return out


def default_model(included: Optional[list]) -> str:
    """The Nano-GPT model to default to. `included` None (no subscription, or not read): the old default. A list: a model that list holds."""
    if included is None:
        return OLD_DEFAULT
    for p in PREFERRED:
        if p in included:
            return p
    return included[0] if included else FALLBACK_DEFAULT


def _label(model_id: str) -> str:
    return model_id.split("/", 1)[-1].replace(":", " ")


def mark_rows(prefix: str, included: Optional[list], rows: list) -> list:
    """The full list Check for models read, with the subscription's marks: the models it includes first (the default first, then the subscription's own order) marked
    "Included in your subscription", every other one with no note. No subscription (`included` None): `rows` as they were."""
    if included is None:
        return rows
    order = {mid: n for n, mid in enumerate(included)}
    first = default_model(included)
    mine = sorted((r for r in rows if r[0][len(prefix):] in order), key=lambda r: (r[0][len(prefix):] != first, order[r[0][len(prefix):]]))
    rest = [r for r in rows if r[0][len(prefix):] not in order]
    return [[r[0], r[1], INCLUDED_NOTE] for r in mine] + [[r[0], r[1], ""] for r in rest]


def picker_rows(prefix: str, included: Optional[list], old_rows: list) -> list:
    """The Providers tab's model rows. With a subscription: the default first, then the others it includes, then the old suggestions
    that it does NOT include, with no note. Without one: `old_rows` exactly as they were."""
    if included is None:
        return old_rows
    first = default_model(included)
    ids = [first] + [i for i in included if i != first][:MAX_OFFERED - 1]
    rows = [[prefix + i, _label(i), INCLUDED_NOTE] for i in ids]
    for row in old_rows:
        if row[0][len(prefix):] not in included:
            rows.append([row[0], row[1], ""])
    return rows


def decision_default(models: list, flags: Optional[dict]) -> str:
    """The decision model Nano-GPT answers with when the person picked none. `flags` is {model id: its own `subscription.included`} from the decision-models list. The first
    listed model that is included, Jev (`typesafe/jev-latest`) first when it is; when none is included (or no flags), the first listed one. A model that is not included is never
    the default while an included one exists."""
    if not models:
        return ""
    flags = flags or {}
    included = [m for m in models if flags.get(m) is True]
    if included:
        return "typesafe/jev-latest" if "typesafe/jev-latest" in included else included[0]
    return models[0]


def backup_model(included: Optional[list], chat_ids: Optional[list]) -> str:
    """The chat model the backup uses when Nano-GPT's own decision call fails. A subscriber: the subscription's default (see default_model). Otherwise the usual cheap one, unless
    the provider's own list (read by Check for models) no longer has it: then the first of the preferred ones the list has, else the first chat model it lists."""
    if included is not None:
        return default_model(included)
    if not chat_ids or OLD_DEFAULT in chat_ids:
        return OLD_DEFAULT
    return next((p for p in (OLD_DEFAULT, *PREFERRED) if p in chat_ids), chat_ids[0])
