"""Read and write the CV data files, keeping comments, for the issue-form bot.

Every list section of the CV is described once in SECTIONS, so the add / remove /
edit forms and the code that applies them all work the same way.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

from ruamel.yaml import YAML

from roles import is_current, plain

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

_yaml = YAML()
_yaml.preserve_quotes = True
_yaml.width = 4096
_yaml.indent(mapping=2, sequence=2, offset=0)


def load(name: str):
    return _yaml.load((DATA / name).read_text(encoding="utf-8"))


def save(name: str, doc, spaced: bool = False) -> None:
    buf = io.StringIO()
    _yaml.dump(doc, buf)
    text = buf.getvalue()
    if spaced:  # a blank line between top-level entries, for readability
        text = re.sub(r"(?m)(?<=[^\n])\n(- )", r"\n\n\1", text)
    (DATA / name).write_text(text, encoding="utf-8")


def _yr(e) -> str:
    return str(e.get("year") or "").strip()


# name -> how the section is stored and how its entries are named in the forms
SECTIONS = {
    "experience": {
        "title": "Experience", "file": "experience.yml", "path": None, "spaced": True,
        "label": lambda e: f"{plain(e.get('role'))} · {plain(e.get('org'))}",
        "fields": {"title": "role", "org": "org", "dates": "dates", "bullets": "bullets",
                   "headline": "headline", "affiliation": "affiliation"},
        "lists": {"bullets", "affiliation"},
    },
    "education": {
        "title": "Education", "file": "education.yml", "path": None, "spaced": True,
        "label": lambda e: f"{plain(e.get('degree'))} · {plain(e.get('school'))}",
        "fields": {"title": "degree", "org": "school", "dates": "dates", "bullets": "bullets", "note": "note"},
        "lists": {"bullets"},
    },
    "publications": {
        "title": "Publications", "file": "publications.yml", "path": "entries", "spaced": True,
        "label": lambda e: f"{_yr(e)} · {plain(e.get('title'))[:90]}",
        "fields": {"title": "title", "authors": "authors", "dates": "year", "venue": "venue",
                   "status": "status", "domain": "domain", "doi": "doi", "badge": "badge", "lead": "lead"},
        "lists": set(),
    },
    "awards": {
        "title": "Awards", "file": "awards.yml", "path": None, "spaced": True,
        "label": lambda e: f"{plain(e.get('title'))} · {plain(e.get('org'))}",
        "fields": {"title": "title", "org": "org", "dates": "year", "bullets": "description",
                   "icon": "icon", "picture": "image"},
        "lists": set(),
    },
    "gee": {
        "title": "Earth Engine apps", "file": "gee_apps.yml", "path": "apps", "spaced": False,
        "label": lambda e: plain(e.get("name")),
        "fields": {"title": "name", "badge": "badge", "bullets": "description", "tags": "tags",
                   "link": "url", "picture": "image", "color": "color"},
        "lists": {"tags"},
    },
    "referees": {
        "title": "Referees", "file": "referees.yml", "path": None, "spaced": False,
        "label": lambda e: f"{plain(e.get('name'))} · {plain(e.get('position'))}",
        "fields": {"title": "name", "org": "position", "email": "email"},
        "lists": set(),
    },
    "skills": {  # entries are the tags inside each group
        "title": "Skills", "file": "skills.yml", "path": None, "spaced": False,
        "label": lambda e: f"{plain(e['_group'])} · {plain(e.get('name'))}",
        "fields": {"title": "name", "level": "level"},
        "lists": set(),
    },
}

# What the "Field" dropdown of the edit form offers -> generic key used in SECTIONS[...]["fields"].
EDIT_FIELDS = {
    "Title / role / degree / name": "title",
    "Organisation / school / position": "org",
    "Dates / year": "dates",
    "Bullet points / description (one per line)": "bullets",
    "Authors": "authors",
    "Venue": "venue",
    "Status (published, in press, under review)": "status",
    "Domain (sar, soil, lulc, bio, water, cryo, other)": "domain",
    "DOI": "doi",
    "Badge (e.g. Q1)": "badge",
    "Lead author (yes / no)": "lead",
    "Note (e.g. GPA)": "note",
    "Headline wording (current job)": "headline",
    "Affiliation lines under your name (one per line)": "affiliation",
    "Email": "email",
    "Link (URL)": "link",
    "Tags (one per line)": "tags",
    "Picture (drag an image into the box)": "picture",
    "Icon": "icon",
    "Colour (teal, accent, red, green, amber, purple)": "color",
    "Skill level (hi, med, or empty)": "level",
}


def entries(section: str, doc=None) -> list:
    """The live list of entries of a section (skills: tags, each tagged with its group)."""
    s = SECTIONS[section]
    doc = load(s["file"]) if doc is None else doc
    if section == "skills":
        out = []
        for g in doc or []:
            for t in g.get("tags") or []:
                t["_group"] = g.get("group")  # temporary, removed before saving
                out.append(t)
        return out
    seq = doc[s["path"]] if s["path"] else doc
    return seq if seq is not None else []


def labelled(section: str) -> list[tuple[str, dict]]:
    """(label, entry) pairs; labels are made unique so the forms can tell them apart."""
    seen, out = {}, []
    for e in entries(section):
        lab = SECTIONS[section]["label"](e).strip(" ·") or "(untitled)"
        lab = re.sub(r"\s+", " ", lab)
        if lab in seen:
            seen[lab] += 1
            lab = f"{lab} ({seen[lab]})"
        else:
            seen[lab] = 1
        out.append((lab, e))
    return out


def current_role_labels() -> list[str]:
    return [lab for lab, e in labelled("experience") if is_current(e)]
