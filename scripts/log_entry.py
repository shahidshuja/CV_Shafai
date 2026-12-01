#!/usr/bin/env python3
"""Turn a "Log a new ..." GitHub issue into an entry in the right data file.

The GitHub workflow .github/workflows/log-entry.yml runs this with the issue's
title, body and labels in environment variables (ISSUE_TITLE, ISSUE_BODY,
ISSUE_LABELS). It inserts the new entry at the top of the list, keeping your
comments and formatting.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
EMPTY = {"", "_no response_", "none", "n/a", "-"}

STATUS = {"published": "published", "in press": "in_press", "accepted / in press": "in_press", "under review": "under_review"}
DOMAIN = {
    "sar / polinsar": "sar", "soil mapping": "soil", "lulc / change": "lulc", "biomass / ghg": "bio",
    "water quality": "water", "cryosphere": "cryo", "other": "other",
}


def parse_form(body: str) -> dict[str, str]:
    """Issue forms render as '### Label' followed by the answer."""
    fields, key, buf = {}, None, []
    for line in body.replace("\r\n", "\n").split("\n"):
        m = re.match(r"^###\s+(.*)$", line)
        if m:
            if key is not None:
                fields[key] = "\n".join(buf).strip()
            key, buf = m.group(1).strip().lower(), []
        elif key is not None:
            buf.append(line)
    if key is not None:
        fields[key] = "\n".join(buf).strip()
    return {k: ("" if v.strip().lower() in EMPTY else v.strip()) for k, v in fields.items()}


def lines(text: str) -> list[str]:
    out = []
    for ln in (text or "").split("\n"):
        ln = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", ln).strip()
        if ln:
            out.append(ln)
    return out


def get(f: dict, *names: str) -> str:
    for n in names:
        for k, v in f.items():
            if k.startswith(n):
                return v
    return ""


def checked(f: dict, name: str) -> bool:
    return bool(re.search(r"- \[x\]", get(f, name), re.I))


def build_entry(kind: str, f: dict) -> tuple[str, str, dict]:
    if kind == "job":
        start, end = get(f, "start"), get(f, "end") or "Present"
        entry = {"role": get(f, "role"), "org": get(f, "organisation", "organization"),
                 "dates": f"{start} – {end}" if start else end}
        b = lines(get(f, "highlights", "bullet"))
        if b:
            entry["bullets"] = b
        return "experience.yml", "# --- entries below (newest first) ---", entry
    if kind == "publication":
        entry = {"authors": get(f, "authors"), "title": get(f, "title")}
        y = get(f, "year")
        entry["year"] = int(y) if y.isdigit() else y
        entry["venue"] = get(f, "venue", "journal")
        entry["status"] = STATUS.get(get(f, "status").lower(), "published")
        entry["domain"] = DOMAIN.get(get(f, "domain").lower(), "other")
        if get(f, "badge"):
            entry["badge"] = get(f, "badge")
        if checked(f, "lead"):
            entry["lead"] = True
        if get(f, "doi"):
            entry["doi"] = get(f, "doi")
        return "publications.yml", "entries:", entry
    if kind == "award":
        entry = {"title": get(f, "award", "title"), "icon": get(f, "icon") or "★",
                 "org": get(f, "organisation", "organization", "awarded by"),
                 "description": get(f, "description"), "year": get(f, "year")}
        return "awards.yml", "# --- entries below (newest first) ---", entry
    raise SystemExit(f"Unknown entry type: {kind}")


def insert(path: Path, marker: str, entry: dict) -> None:
    text = path.read_text(encoding="utf-8")
    block = yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, width=1000)
    idx = text.find("\n" + marker)
    if idx == -1:
        raise SystemExit(f"Marker '{marker}' not found in {path.name}; add the entry by hand.")
    end = text.index("\n", idx + 1) + 1 if "\n" in text[idx + 1:] else len(text)
    new = text[:end] + "\n" + block + text[end:]
    yaml.safe_load(new)  # refuse to write a broken file
    path.write_text(new, encoding="utf-8")


def end_previous(path: Path, role_text: str, end: str) -> str | None:
    """Change "Present" to `end` in the dates of the current role whose title contains role_text."""
    text = path.read_text(encoding="utf-8")
    want = role_text.strip().lower()
    entry_starts = [m.start() for m in re.finditer(r"(?m)^- ", text)] + [len(text)]
    for a, b in zip(entry_starts, entry_starts[1:]):
        chunk = text[a:b]
        m_role = re.search(r"(?m)^- role:\s*(.+)$", chunk)
        m_dates = re.search(r"(?m)^(\s+dates:\s*[\"']?.*?)Present", chunk)
        if m_role and m_dates and want in m_role.group(1).lower():
            new_chunk = chunk[:m_dates.end() - len("Present")] + end + chunk[m_dates.end():]
            new = text[:a] + new_chunk + text[b:]
            yaml.safe_load(new)
            path.write_text(new, encoding="utf-8")
            return m_role.group(1).strip().strip('"')
    return None


def main() -> int:
    # Work out which form was used: from the label, the title prefix, or the form's
    # own headings (so it still works if the title was changed).
    labels = os.environ.get("ISSUE_LABELS", "").lower()
    title = os.environ.get("ISSUE_TITLE", "").lower()
    body = os.environ.get("ISSUE_BODY", "").lower()
    headings = {"job": "### role / title", "publication": "### authors", "award": "### award / title"}
    kind = next((k for k in ("job", "publication", "award")
                 if f"log:{k}" in labels or title.startswith(f"[log {k}]")), None)
    kind = kind or next((k for k, h in headings.items() if h in body), None)
    if not kind:
        print("Not a log-entry issue; nothing to do.")
        return 0
    fields = parse_form(os.environ.get("ISSUE_BODY", ""))
    fname, marker, entry = build_entry(kind, fields)
    required = {"job": "role", "publication": "title", "award": "title"}[kind]
    if not entry.get(required):
        raise SystemExit(f"The '{required}' field is empty.")
    ended = None
    if kind == "job" and get(fields, "previous role that"):
        # Before inserting, so the new job itself can't be the one that gets ended.
        end = get(fields, "previous role end") or get(fields, "start")
        ended = end_previous(DATA / fname, get(fields, "previous role that"), end)
        if not ended:
            print(f"Note: no current role matching '{get(fields, 'previous role that')}' was found.")
    insert(DATA / fname, marker, entry)
    summary = yaml.safe_dump(entry, sort_keys=False, allow_unicode=True, width=1000)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"file=data/{fname}\n")
            f.write("entry<<__END__\n" + summary + "__END__\n")
            f.write(f"ended={ended or ''}\n")
    print(f"Added to data/{fname}:\n{summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
