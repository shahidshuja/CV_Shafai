"""Helpers shared by the build and the issue-form scripts for 'current' (Present) roles."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

DATA = Path(__file__).resolve().parent.parent / "data"


def plain(text) -> str:
    """Drop **bold** and [label](url) markup."""
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", str(text or ""))
    return s.replace("**", "").strip()


def is_current(entry: dict) -> bool:
    return "present" in str(entry.get("dates", "")).lower()


def role_label(entry: dict) -> str:
    """How a role is named in the issue forms' checkbox lists."""
    return f"{plain(entry.get('role'))} · {plain(entry.get('org'))}"


def current_roles(path: Path = DATA / "experience.yml") -> list[dict]:
    jobs = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [j for j in jobs if is_current(j)]


def end_roles(path: Path, labels: list[str], end: str) -> list[str]:
    """Replace 'Present' with `end` in the dates of the roles whose label is in `labels`.

    Edits the file text in place so comments and formatting are kept.
    """
    want = {l.strip() for l in labels}
    text = path.read_text(encoding="utf-8")
    starts = [m.start() for m in re.finditer(r"(?m)^- ", text)] + [len(text)]
    pieces, ended, last = [], [], 0
    for a, b in zip(starts, starts[1:]):
        chunk = text[a:b]
        try:
            entry = (yaml.safe_load(chunk) or [None])[0]
        except yaml.YAMLError:
            entry = None
        if isinstance(entry, dict) and is_current(entry) and role_label(entry) in want:
            m = re.search(r"(?mi)^(\s+dates:.*?)present", chunk)
            if m:
                chunk = chunk[:m.end() - len("present")] + end + chunk[m.end():]
                ended.append(role_label(entry))
        pieces.append(text[last:a] + chunk)
        last = b
    new = "".join(pieces) + text[last:]
    yaml.safe_load(new)  # refuse to write a broken file
    path.write_text(new, encoding="utf-8")
    return ended
