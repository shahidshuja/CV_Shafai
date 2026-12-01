#!/usr/bin/env python3
"""Build the CV page from the YAML files in data/ and the template in templates/.

    python scripts/build.py            # writes _site/index.html
    python scripts/build.py --out DIR  # writes DIR/index.html
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import shutil
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from roles import is_current, plain

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

DOMAINS = {
    "sar": ("SAR/PolInSAR", "#4ea8de"),
    "soil": ("Soil mapping", "#c9912a"),
    "lulc": ("LULC/Change", "#3dba6e"),
    "bio": ("Biomass/GHG", "#8b7fe8"),
    "water": ("Water quality", "#2dbfab"),
    "cryo": ("Cryosphere", "#d95050"),
    "other": ("Other", "#3a5068"),
}
STATUSES = {
    "published": ("Published", "#3dba6e"),
    "in_press": ("In press", "#4ea8de"),
    "under_review": ("Under review", "#c9912a"),
}
COLORS = {  # name -> (css var, tag border, hover background)
    "teal": ("var(--teal)", "#1a4a4a", "rgba(45,191,171,.1)"),
    "accent": ("var(--accent)", "#1a2a4a", "rgba(78,168,222,.1)"),
    "red": ("var(--red)", "#4a1a1a", "rgba(217,80,80,.1)"),
    "green": ("var(--green)", "#1a4a2a", "rgba(61,186,110,.1)"),
    "amber": ("var(--amber)", "#4a3a1a", "rgba(201,145,42,.1)"),
    "purple": ("var(--purple)", "#2a1a4a", "rgba(139,127,232,.1)"),
}
STOPWORDS = set("the and for from with using under into over its their this that via of in on to a an by at as".split())


def load(name, default=None):
    p = DATA / name
    if not p.exists():
        return default
    with p.open(encoding="utf-8") as f:
        v = yaml.safe_load(f)
    return default if v is None else v


def md_inline(text) -> Markup:
    """Escape text, then allow **bold** and [label](url)."""
    s = html.escape(str(text or ""), quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(
        r"\[([^\]]+)\]\((https?://[^)\s]+|mailto:[^)\s]+)\)",
        lambda m: f'<a href="{html.escape(m.group(2))}" target="_blank">{m.group(1)}</a>',
        s,
    )
    return Markup(s)


def norm_doi(doi) -> str:
    if not doi:
        return ""
    d = str(doi).strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    return d.removeprefix("doi:")


def title_tokens(t: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (t or "").lower())
    return {w for w in words if len(w) > 2 and w not in STOPWORDS}


def title_score(a: str, b: str) -> float:
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def merge_openalex(entries: list[dict], works: list[dict], hide: set[str]) -> tuple[list[dict], list[str]]:
    """Attach OpenAlex data to matching manual entries; append unmatched works."""
    log = []
    works = [w for w in works if norm_doi(w.get("doi")) not in hide]
    used = set()
    for e in entries:
        e_doi = norm_doi(e.get("doi"))
        best, best_score = None, 0.0
        for i, w in enumerate(works):
            if i in used:
                continue
            if e_doi and e_doi == norm_doi(w.get("doi")):
                best, best_score = i, 2.0
                break
            try:
                year_gap = abs(int(e.get("year")) - int(w.get("year")))
            except (TypeError, ValueError):
                year_gap = 0
            if year_gap > 1:
                continue
            s = title_score(e.get("title", ""), w.get("title", ""))
            if s >= 0.75 and s > best_score:
                best, best_score = i, s
        if best is None:
            continue
        used.add(best)
        w = works[best]
        e["citations"] = w.get("citations")
        if not e.get("doi") and w.get("doi"):
            e["doi"] = norm_doi(w["doi"])
        if e.get("status") in ("in_press", "under_review") and w.get("is_published"):
            log.append(f"now published: {e['title']}")
            e["status"] = "published"
            if w.get("year"):
                e["year"] = w["year"]
        log.append(f"matched ({best_score:.2f}): {e['title'][:70]}")

    for i, w in enumerate(works):
        if i in used:
            continue
        entries.append({
            "authors": w.get("authors", ""),
            "title": w.get("title", ""),
            "year": w.get("year"),
            "venue": w.get("venue", ""),
            "status": "published",
            "domain": "other",
            "doi": norm_doi(w.get("doi")),
            "citations": w.get("citations"),
            "lead": bool(w.get("first_author")),
            "auto": True,
        })
        log.append(f"added from OpenAlex: {w.get('title', '')[:70]}")
    return entries, log


def years_since(ym: str, today: dt.date) -> int:
    y, m = (str(ym).split("-") + ["1"])[:2]
    months = (today.year - int(y)) * 12 + today.month - int(m)
    return max(months // 12, 0)


def headline_from(profile: dict, experience: list[dict]) -> dict:
    """Title + affiliation under your name.

    With `headline: auto` (the default) they come from your newest current job: the first
    entry in experience.yml whose dates say Present. That entry can set `headline:` and
    `affiliation:` to word them differently from its role and org.
    """
    h = {"title": profile.get("title", ""), "affiliation": profile.get("affiliation", []) or []}
    if str(profile.get("headline", "auto")).lower() == "auto":
        cur = next((j for j in experience if is_current(j)), None)
        if cur:
            aff = cur.get("affiliation") or [plain(cur.get("org"))]
            h = {"title": cur.get("headline") or plain(cur.get("role")),
                 "affiliation": [aff] if isinstance(aff, str) else aff}
    h["page_title"] = f"{profile.get('name', '')} — {h['title']}"
    h["meta"] = f"Interactive Resume — {profile.get('name', '')} · {h['title']} · " + " · ".join(h["affiliation"][:1])
    return h


def build_context(today: dt.date) -> dict:
    profile = load("profile.yml", {})
    pubs_file = load("publications.yml", {}) or {}
    entries = [dict(e) for e in pubs_file.get("entries", [])]
    hide = {norm_doi(d) for d in pubs_file.get("hide_dois", []) or []}
    works = (load("openalex_works.yml", {}) or {}).get("works", [])
    entries, merge_log = merge_openalex(entries, works, hide)

    for e in entries:
        e.setdefault("status", "published")
        e.setdefault("domain", "other")
        if e["domain"] not in DOMAINS:
            e["domain"] = "other"
        if e["status"] not in STATUSES:
            e["status"] = "published"
        e["doi"] = norm_doi(e.get("doi"))
    entries.sort(key=lambda e: int(e.get("year") or 0), reverse=True)

    counts = {k: sum(1 for e in entries if e["status"] == k) for k in STATUSES}
    lead = sum(1 for e in entries if e.get("lead"))
    domain_counts = {k: sum(1 for e in entries if e["domain"] == k) for k in DOMAINS}
    domain_counts = {k: v for k, v in domain_counts.items() if v}
    review_venues = []
    for e in entries:
        if e["status"] == "under_review":
            v = e.get("venue_short") or ""
            if v and v not in review_venues:
                review_venues.append(v)
    press_years = sorted({str(e.get("year")) for e in entries if e["status"] == "in_press" and e.get("year")})

    # Metrics: OpenAlex (auto) or the manual numbers in profile.yml
    manual = profile.get("metrics", {}) or {}
    auto = load("metrics.yml", {}) or {}
    use_auto = manual.get("source", "auto") == "auto" and auto.get("h_index") is not None
    metrics = {
        "h_index": auto["h_index"] if use_auto else manual.get("h_index"),
        "citations": auto["citations"] if use_auto else manual.get("citations"),
        "source": auto.get("source", "OpenAlex") if use_auto else "manual",
        "updated": auto.get("updated") if use_auto else None,
    }

    charts = {
        "domain": {
            "labels": [DOMAINS[k][0] for k in domain_counts],
            "data": list(domain_counts.values()),
            "colors": [DOMAINS[k][1] for k in domain_counts],
        },
        "status": {
            "labels": [f"{STATUSES[k][0]} ({counts[k]})" for k in STATUSES if counts[k]],
            "data": [counts[k] for k in STATUSES if counts[k]],
            "colors": [STATUSES[k][1] for k in STATUSES if counts[k]],
        },
    }

    experience = load("experience.yml", [])
    headline = headline_from(profile, experience)

    return {
        "p": profile,
        "h": headline,
        "experience": experience,
        "education": load("education.yml", []),
        "skills": load("skills.yml", []),
        "gee": load("gee_apps.yml", {}),
        "awards": load("awards.yml", []),
        "referees": load("referees.yml", []),
        "pubs": entries,
        "pub_counts": counts,
        "pub_total": len(entries),
        "pub_lead": lead,
        "review_venues": review_venues,
        "press_years": press_years,
        "metrics": metrics,
        "years_exp": years_since(profile.get("career_start", "2020-10"), today),
        "charts": charts,
        "colors": COLORS,
        "domains": DOMAINS,
        "built": today.isoformat(),
        "merge_log": merge_log,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "_site"))
    args = ap.parse_args()

    ctx = build_context(dt.date.today())
    env = Environment(
        loader=FileSystemLoader(ROOT / "templates"),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["md"] = md_inline
    env.filters["tojson_safe"] = lambda v: Markup(json.dumps(v, ensure_ascii=False).replace("</", "<\\/"))
    out_html = env.get_template("index.html.j2").render(**ctx)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(out_html, encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    assets = ROOT / "assets"
    if assets.is_dir():
        shutil.copytree(assets, out / "assets", dirs_exist_ok=True)

    for line in ctx["merge_log"]:
        print("  ", line)
    print(f"Built {out / 'index.html'}: {ctx['pub_total']} publications, "
          f"h-index {ctx['metrics']['h_index']} ({ctx['metrics']['source']})")


if __name__ == "__main__":
    main()
