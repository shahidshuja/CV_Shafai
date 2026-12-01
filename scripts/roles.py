"""Small helpers shared by the build and the form scripts."""
from __future__ import annotations

import re


def plain(text) -> str:
    """Drop **bold** and [label](url) markup."""
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", str(text or ""))
    return s.replace("**", "").strip()


def is_current(entry) -> bool:
    """A job whose dates still say Present."""
    return "present" in str(entry.get("dates", "")).lower()
