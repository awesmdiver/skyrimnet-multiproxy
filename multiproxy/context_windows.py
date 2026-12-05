"""The largest prompt a cloud model takes, from a small table kept by hand (2026-11-21).

Saved beside each reply (`ctx_max`) so a later screen can set a prompt's size against what the model can hold without guessing. A local model's real, loaded context size is saved from its
own settings instead (`ctx_size`). The numbers are the makers' published maximums, rounded; a model this table does not know gives None (shown as a dash), never a guess. Add a line when a
new model matters: the first matching pattern wins, so put the more specific one first.
"""
import re
from typing import Optional

# (pattern in the lower-cased model id, largest prompt in tokens)
TABLE = (
    (r"gemini", 1_048_576),
    (r"gpt-4\.1", 1_047_576),
    (r"gpt-5", 400_000),
    (r"gpt-4o|gpt-4-turbo", 128_000),
    (r"claude", 200_000),
    (r"deepseek", 128_000),
    (r"glm-4|glm-5", 128_000),
    (r"grok-4", 256_000),
    (r"grok", 131_072),
    (r"kimi|moonshot", 128_000),
)


def max_tokens(model: Optional[str]) -> Optional[int]:
    name = str(model or "").lower()
    for pattern, tokens in TABLE:
        if re.search(pattern, name):
            return tokens
    return None
