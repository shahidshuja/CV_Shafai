#!/usr/bin/env python3
"""Fetch publications and citation metrics for the ORCID in data/profile.yml.

Writes two files that the page build reads:
  data/metrics.yml         h-index, total citations, i10-index, works count
  data/openalex_works.yml  every paper OpenAlex links to the ORCID

Source: OpenAlex (free, open API). If OpenAlex is unreachable, Crossref is used
as a fallback (its citation counts are lower, since it only counts Crossref
DOIs). If both fail, the existing files are left untouched.

Optional environment variables:
  OPENALEX_API_KEY  an OpenAlex API key, if you register one (higher limits)
  OPENALEX_MAILTO   a contact email for OpenAlex's "polite pool"
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
UA = "cv-site-updater/1.0 (+https://github.com)"

# OpenAlex work types that count as publications on the CV.
KEEP_TYPES = {"article", "book-chapter", "book", "review", "letter", "editorial"}


def get_json(url: str, params: dict | None = None, tries: int = 3) -> dict:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"GET {url} failed: {last}")


def short_name(display: str) -> str:
    parts = (display or "").replace(".", ". ").split()
    if not parts:
        return ""
    last = parts[-1]
    initials = "".join(p[0].upper() + "." for p in parts[:-1] if p[0].isalpha())
    return f"{last}, {initials}" if initials else last


def format_authors(names: list[str], limit: int = 6) -> str:
    names = [short_name(n) for n in names if n]
    if len(names) > limit:
        return "; ".join(names[:limit]) + " et al."
    return "; ".join(names)


def h_index(counts: list[int]) -> int:
    counts = sorted(counts, reverse=True)
    return sum(1 for i, c in enumerate(counts, 1) if c >= i)


def openalex(orcid: str) -> tuple[dict, list[dict]]:
    base = {}
    if os.environ.get("OPENALEX_API_KEY"):
        base["api_key"] = os.environ["OPENALEX_API_KEY"]
    if os.environ.get("OPENALEX_MAILTO"):
        base["mailto"] = os.environ["OPENALEX_MAILTO"]

    author = get_json(f"https://api.openalex.org/authors/orcid:{orcid}", base)
    stats = author.get("summary_stats") or {}

    works, cursor = [], "*"
    while cursor:
        page = get_json("https://api.openalex.org/works", {
            **base,
            "filter": f"author.orcid:{orcid}",
            "per-page": 200,
            "cursor": cursor,
            "select": "id,doi,title,publication_year,cited_by_count,type,primary_location,biblio,authorships",
        })
        for w in page.get("results", []):
            if w.get("type") not in KEEP_TYPES or not w.get("title"):
                continue
            src = ((w.get("primary_location") or {}).get("source") or {})
            b = w.get("biblio") or {}
            venue = src.get("display_name") or ""
            if b.get("volume"):
                venue += f", {b['volume']}"
                if b.get("issue"):
                    venue += f"({b['issue']})"
            if b.get("first_page"):
                venue += f", {b['first_page']}" + (f"–{b['last_page']}" if b.get("last_page") and b["last_page"] != b["first_page"] else "")
            if venue:
                venue += "."
            auths = w.get("authorships") or []
            first = auths[0] if auths else {}
            works.append({
                "title": w["title"],
                "year": w.get("publication_year"),
                "doi": (w.get("doi") or "").replace("https://doi.org/", ""),
                "venue": venue,
                "authors": format_authors([(a.get("author") or {}).get("display_name", "") for a in auths]),
                "citations": w.get("cited_by_count", 0),
                "first_author": ((first.get("author") or {}).get("orcid") or "").endswith(orcid),
                "is_published": src.get("type") in ("journal", "conference", "book series", "ebook platform"),
                "openalex_id": w.get("id"),
            })
        cursor = (page.get("meta") or {}).get("next_cursor")

    metrics = {
        "h_index": stats.get("h_index", h_index([w["citations"] for w in works])),
        "i10_index": stats.get("i10_index"),
        "citations": author.get("cited_by_count", sum(w["citations"] for w in works)),
        "works_count": author.get("works_count", len(works)),
        "source": "OpenAlex",
        "profile": author.get("id"),
    }
    return metrics, works


def crossref(orcid: str) -> tuple[dict, list[dict]]:
    data = get_json("https://api.crossref.org/works", {"filter": f"orcid:{orcid}", "rows": 500})
    works = []
    for it in (data.get("message") or {}).get("items", []):
        title = (it.get("title") or [""])[0]
        if not title:
            continue
        year = ((it.get("issued") or {}).get("date-parts") or [[None]])[0][0]
        names = [" ".join(filter(None, [a.get("given"), a.get("family")])) for a in it.get("author", [])]
        venue = (it.get("container-title") or [""])[0]
        if it.get("volume"):
            venue += f", {it['volume']}" + (f"({it['issue']})" if it.get("issue") else "")
        if it.get("page"):
            venue += f", {it['page']}"
        works.append({
            "title": title,
            "year": year,
            "doi": it.get("DOI", ""),
            "venue": venue + ("." if venue else ""),
            "authors": format_authors(names),
            "citations": it.get("is-referenced-by-count", 0),
            "first_author": bool(it.get("author")) and (it["author"][0].get("ORCID") or "").endswith(orcid),
            "is_published": it.get("type") in ("journal-article", "proceedings-article", "book-chapter"),
        })
    counts = [w["citations"] for w in works]
    metrics = {
        "h_index": h_index(counts),
        "i10_index": sum(1 for c in counts if c >= 10),
        "citations": sum(counts),
        "works_count": len(works),
        "source": "Crossref",
    }
    return metrics, works


def write_yaml(path: Path, header: str, obj) -> None:
    with path.open("w", encoding="utf-8") as f:
        f.write(header)
        yaml.safe_dump(obj, f, sort_keys=False, allow_unicode=True, width=1000)


def main() -> int:
    profile = yaml.safe_load((DATA / "profile.yml").read_text(encoding="utf-8"))
    orcid = str(profile.get("orcid", "")).strip().rsplit("/", 1)[-1]
    if not orcid:
        print("No orcid in data/profile.yml; nothing to do.")
        return 0

    try:
        metrics, works = openalex(orcid)
    except Exception as e:  # noqa: BLE001
        print(f"OpenAlex failed ({e}); trying Crossref.")
        try:
            metrics, works = crossref(orcid)
        except Exception as e2:  # noqa: BLE001
            print(f"Crossref failed too ({e2}); keeping existing data files.")
            return 0

    today = dt.date.today().isoformat()
    works.sort(key=lambda w: (-(w.get("year") or 0), w["title"]))

    # Skip the write (and so the weekly commit) when nothing but the date would change.
    old_m = yaml.safe_load((DATA / "metrics.yml").read_text(encoding="utf-8")) if (DATA / "metrics.yml").exists() else {}
    old_w = yaml.safe_load((DATA / "openalex_works.yml").read_text(encoding="utf-8")) if (DATA / "openalex_works.yml").exists() else {}
    old_m = {k: v for k, v in (old_m or {}).items() if k != "updated"}
    if old_m == metrics and (old_w or {}).get("works") == works:
        print(f"No change: h-index {metrics['h_index']}, {metrics['citations']} citations, {len(works)} works")
        return 0

    metrics["updated"] = today
    note = "# Written automatically by scripts/update_openalex.py. Do not edit; changes are overwritten weekly.\n"
    write_yaml(DATA / "metrics.yml", note, metrics)
    write_yaml(DATA / "openalex_works.yml", note, {"orcid": orcid, "updated": today, "works": works})
    print(f"{metrics['source']}: h-index {metrics['h_index']}, {metrics['citations']} citations, {len(works)} works")
    return 0


if __name__ == "__main__":
    sys.exit(main())
