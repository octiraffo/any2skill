from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


class SkillforgeError(Exception):
    """Expected, user-facing failure."""


@dataclass
class Source:
    kind: str  # "cli" | "compose" | "openapi" | "url"
    name: str  # default skill slug
    origin: str  # command, path or URL
    content: str  # what the LLM sees
    scripts: dict[str, str] = field(default_factory=dict)  # deterministic helpers
    warnings: list[str] = field(default_factory=list)


def slugify(text: str, max_len: int = 64) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:max_len].rstrip("-") or "skill"
