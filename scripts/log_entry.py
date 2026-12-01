#!/usr/bin/env python3
"""Apply a CV issue form (add / remove / edit / profile) to the data files.

The workflow .github/workflows/log-entry.yml runs this with the issue's title,
body and labels in ISSUE_TITLE, ISSUE_BODY and ISSUE_LABELS. Files are edited
with ruamel.yaml, so your comments in them are kept.

Writes to $GITHUB_OUTPUT: handled=true|false, summary=<what changed>.
"""
from __future__ import annotations

import os
import re
import sys
import urllib.request
from pathlib import Path

import cvdata
from cvdata import EDIT_FIELDS, SECTIONS, labelled, save
from roles import is_current

ROOT = cvdata.ROOT
EMPTY = {"", "_no response_", "none", "n/a"}
STATUS = {"published": "published", "in press": "in_press", "under review": "under_review",
          "in_press": "in_press", "under_review": "under_review"}
DOMAIN = {"sar / polinsar": "sar", "soil mapping": "soil", "lulc / change": "lulc", "biomass / ghg": "bio",
          "water quality": "water", "cryosphere": "cryo", "other": "other",
          **{d: d for d in ("sar", "soil", "lulc", "bio", "water", "cryo")}}
LEVELS = {"highlighted (blue)": "hi", "strong (green)": "med", "normal (grey)": None, "hi": "hi", "med": "med"}

# kind -> (title prefixes, a heading only that form has)
KINDS = {
    "job": (["[cv job]", "[log job]"], "role / title"),
    "end": (["[cv end]", "[log end]"], "roles to end"),
    "publication": (["[cv publication]", "[log publication]"], "authors"),
    "award": (["[cv award]", "[log award]"], "award / title"),
    "education": (["[cv education]"], "degree"),
    "referee": (["[cv referee]"], "referee name"),
    "gee": (["[cv gee]"], "app name"),
    "skill": (["[cv skill]"], "skill group"),
    "remove": (["[cv remove]"], None),
    "edit": (["[cv edit]"], "entry to edit"),
    "profile": (["[cv profile]"], "summary (research profile)"),
}


class FormError(Exception):
    pass


# ---------------------------------------------------------------- parsing

def parse_form(body: str) -> dict[str, str]:
    """Issue forms render each field as '### Label' followed by the answer."""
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


def get(f: dict, name: str) -> str:
    if name in f:
        return f[name]
    return next((v for k, v in f.items() if k.startswith(name)), "")


def lines(text: str) -> list[str]:
    out = []
    for ln in (text or "").split("\n"):
        ln = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", ln).strip()
        if ln:
            out.append(ln)
    return out


def ticked(text: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"(?mi)^\s*-\s*\[x\]\s*(.+)$", text or "")]


def detect(title: str, labels: str, body: str) -> str | None:
    title, labels, body = title.lower(), labels.lower(), body.lower()
    for kind, (prefixes, _) in KINDS.items():
        if f"cv:{kind}" in labels or f"log:{kind}" in labels or any(title.startswith(p) for p in prefixes):
            return kind
    if "### remove from " in body:
        return "remove"
    for kind, (_, heading) in KINDS.items():
        if heading and f"### {heading}\n" in body + "\n":
            return kind
    return None


# ---------------------------------------------------------------- pictures

def save_picture(text: str, folder: str, slug: str) -> str:
    """Take the first image link in `text` (GitHub puts one there when you drag a file in),
    download it into assets/<folder>/ and return the path the page should use."""
    m = (re.search(r"!\[[^\]]*\]\((https?://[^)\s]+)\)", text) or re.search(r'src="(https?://[^"]+)"', text)
         or re.search(r"(https?://\S+)", text))
    if not m:
        raise FormError("The picture box has no image in it. Drag an image file into the box.")
    url = m.group(1)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "cv-site-bot"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data, ctype = r.read(), r.headers.get("Content-Type", "")
    except Exception as e:  # noqa: BLE001
        print(f"Could not download {url} ({e}); linking to it instead.")
        return url
    ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp",
           "image/svg+xml": ".svg"}.get(ctype.split(";")[0].strip())
    if not ext:
        raise FormError(f"The picture link did not return an image (got {ctype or 'nothing'}).")
    slug = re.sub(r"[^a-z0-9]+", "-", slug.lower()).strip("-")[:40] or "picture"
    dest = ROOT / "assets" / folder / f"{slug}{ext}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    if folder == "awards" and ext != ".svg":
        dest = badge(dest)
    return f"assets/{folder}/{dest.name}"


def badge(path: Path) -> Path:
    """Award pictures are usually logos: centre them on a white 3:2 card so the oval
    badge on the page shows the whole logo instead of cropping it."""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    if im.getbbox():
        im = im.crop(im.getbbox())
    w, h = 360, 240
    r = min(300 / im.width, 190 / im.height)
    im = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)
    card = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    card.paste(im, ((w - im.width) // 2, (h - im.height) // 2), im)
    out = path.with_suffix(".jpg")
    card.convert("RGB").save(out, quality=88, optimize=True)
    if out != path:
        path.unlink()
    return out


# ---------------------------------------------------------------- adding

def insert_top(section: str, entry: dict) -> None:
    s = SECTIONS[section]
    doc = cvdata.load(s["file"])
    seq = doc[s["path"]] if s["path"] else doc
    seq.insert(0, entry)
    save(s["file"], doc, s["spaced"])


def end_roles(labels: list[str], end: str) -> list[str]:
    doc = cvdata.load("experience.yml")
    want, done = set(labels), []
    for lab, e in labelled_from(doc, "experience"):
        if lab in want and is_current(e):
            e["dates"] = re.sub(r"(?i)present", end, str(e.get("dates", "")))
            done.append(lab)
    save("experience.yml", doc, True)
    return done


def labelled_from(doc, section):
    """Like cvdata.labelled, but on an already-loaded document (so edits can be saved)."""
    seen, out = {}, []
    for e in cvdata.entries(section, doc):
        lab = re.sub(r"\s+", " ", SECTIONS[section]["label"](e).strip(" ·") or "(untitled)")
        seen[lab] = seen.get(lab, 0) + 1
        out.append((lab if seen[lab] == 1 else f"{lab} ({seen[lab]})", e))
    return out


def add(kind: str, f: dict) -> str:
    req = lambda name: get(f, name) or (_ for _ in ()).throw(FormError(f"'{name}' is empty."))  # noqa: E731
    if kind == "job":
        start, end = req("start"), get(f, "end") or "Present"
        entry = {"role": req("role / title"), "org": req("organisation"), "dates": f"{start} – {end}"}
        if lines(get(f, "highlights")):
            entry["bullets"] = lines(get(f, "highlights"))
        ended = []
        if ticked(get(f, "current roles that end")):
            ended = end_roles(ticked(get(f, "current roles that end")), get(f, "end date for the ticked roles") or start)
        insert_top("experience", entry)
        return f"Added job: {entry['role']} · {entry['org']}" + "".join(f"\nEnded: {r}" for r in ended)
    if kind == "end":
        roles, end = ticked(get(f, "roles to end")), req("end date")
        if not roles:
            raise FormError("Tick at least one role.")
        done = end_roles(roles, end)
        if not done:
            raise FormError("None of the ticked roles is still marked Present.")
        return "\n".join(f"Ended ({end}): {r}" for r in done)
    if kind == "publication":
        y = req("year")
        entry = {"authors": req("authors"), "title": req("title"), "year": int(y) if y.isdigit() else y,
                 "venue": req("venue"), "status": STATUS.get(get(f, "status").lower(), "published"),
                 "domain": DOMAIN.get(get(f, "domain").lower(), "other")}
        for k in ("badge", "doi"):
            if get(f, k):
                entry[k] = get(f, k)
        if ticked(get(f, "lead author")):
            entry["lead"] = True
        insert_top("publications", entry)
        return f"Added publication: {entry['title']}"
    if kind == "award":
        entry = {"title": req("award / title"), "org": req("organisation"), "year": req("year")}
        if get(f, "description"):
            entry["description"] = get(f, "description")
        entry["icon"] = get(f, "icon") or "★"
        if get(f, "picture"):
            entry["image"] = save_picture(get(f, "picture"), "awards", entry["title"])
        insert_top("awards", entry)
        return f"Added award: {entry['title']}"
    if kind == "education":
        entry = {"degree": req("degree"), "school": req("school / university"), "dates": req("dates")}
        if get(f, "note"):
            entry["note"] = get(f, "note")
        if lines(get(f, "details")):
            entry["bullets"] = lines(get(f, "details"))
        insert_top("education", entry)
        return f"Added education: {entry['degree']}"
    if kind == "referee":
        entry = {"name": req("referee name"), "position": req("position")}
        if get(f, "email"):
            entry["email"] = get(f, "email")
        doc = cvdata.load("referees.yml")
        doc.insert(0 if get(f, "place").lower() == "first" else len(doc), entry)
        save("referees.yml", doc)
        return f"Added referee: {entry['name']}"
    if kind == "gee":
        entry = {"name": req("app name")}
        if get(f, "badge"):
            entry["badge"] = get(f, "badge")
        entry["color"] = get(f, "colour") or "accent"
        if get(f, "picture"):
            entry["image"] = save_picture(get(f, "picture"), "gee", entry["name"])
            entry["image_alt"] = f"{entry['name']} app preview"
        entry["description"] = req("description")
        entry["tags"] = lines(get(f, "tags"))
        if get(f, "link"):
            entry["url"] = get(f, "link")
        doc = cvdata.load("gee_apps.yml")
        doc["apps"].append(entry)
        save("gee_apps.yml", doc)
        return f"Added Earth Engine app: {entry['name']}"
    if kind == "skill":
        group = req("skill group")
        if group.lower().startswith("new group"):
            group = req("new group name")
        tag = {"name": req("skill")}
        level = LEVELS.get(get(f, "level").lower())
        if level:
            tag["level"] = level
        doc = cvdata.load("skills.yml")
        g = next((g for g in doc if str(g.get("group", "")).lower() == group.lower()), None)
        if g is None:
            doc.append({"group": group, "tags": [tag]})
        else:
            g["tags"].append(tag)
        save("skills.yml", doc)
        return f"Added skill: {group} · {tag['name']}"
    raise FormError(f"Unknown form: {kind}")


# ---------------------------------------------------------------- removing

def remove(f: dict) -> str:
    from pubs import auto_publications
    done = []
    for key, s in SECTIONS.items():
        want = set(ticked(get(f, f"remove from {s['title'].lower()}")))
        if not want:
            continue
        doc = cvdata.load(s["file"])
        if key == "skills":
            for g in doc:
                keep = []
                for t in g.get("tags") or []:
                    lab = f"{g.get('group')} · {t.get('name')}"
                    if lab in want:
                        done.append(f"Skills: {lab}")
                    else:
                        keep.append(t)
                g["tags"] = keep
            doc[:] = [g for g in doc if g.get("tags")]  # drop groups left empty
        else:
            seq = doc[s["path"]] if s["path"] else doc
            keep = []
            for lab, e in labelled_from(doc, key):
                if lab in want:
                    done.append(f"{s['title']}: {lab}")
                else:
                    keep.append(e)
            seq[:] = keep
            if key == "publications":  # papers that only came from OpenAlex: hide their DOI
                for lab, e in auto_publications():
                    if lab in want and e.get("doi"):
                        doc.setdefault("hide_dois", []).append(e["doi"])
                        done.append(f"Publications (hidden from OpenAlex): {lab}")
        save(s["file"], doc, s["spaced"])
    if not done:
        raise FormError("Nothing was ticked, or the ticked entries no longer exist.")
    return "Removed:\n" + "\n".join(f"- {d}" for d in done)


# ---------------------------------------------------------------- editing

def to_value(section: str, key: str, raw: str):
    if key in SECTIONS[section]["lists"]:
        return lines(raw)
    if key == "lead":
        return raw.strip().lower() in ("yes", "y", "true", "1")
    if key == "status":
        v = STATUS.get(raw.strip().lower())
        if not v:
            raise FormError("Status must be published, in press or under review.")
        return v
    if key == "domain":
        v = DOMAIN.get(raw.strip().lower())
        if not v:
            raise FormError("Domain must be one of sar, soil, lulc, bio, water, cryo, other.")
        return v
    if key == "level":
        return LEVELS.get(raw.strip().lower())
    if key == "year" and raw.strip().isdigit():
        return int(raw.strip())
    return raw.strip()


def edit(f: dict) -> str:
    from pubs import auto_publications
    choice, field, raw = get(f, "entry to edit"), get(f, "field"), get(f, "new value")
    section_title, _, label = choice.partition(": ")
    section = next((k for k, s in SECTIONS.items() if s["title"] == section_title), None)
    if not section or field not in EDIT_FIELDS:
        raise FormError("Pick an entry and a field from the lists.")
    s = SECTIONS[section]
    key = s["fields"].get(EDIT_FIELDS[field])
    if not key:
        raise FormError(f"{s['title']} entries have no '{field}' field. Fields they have: "
                        + ", ".join(n for n, g in EDIT_FIELDS.items() if g in s["fields"]))
    doc = cvdata.load(s["file"])
    target = next((e for lab, e in labelled_from(doc, section) if lab == label), None)
    if target is None and section == "publications":  # an OpenAlex-only paper: make it a normal entry first
        auto = next((e for lab, e in auto_publications() if lab == label), None)
        if auto:
            target = {k: auto[k] for k in ("authors", "title", "year", "venue", "status", "domain", "doi", "lead") if auto.get(k)}
            doc["entries"].insert(0, target)
    if target is None:
        raise FormError("That entry no longer exists. Open the form again to get the current list.")

    if key == "image":
        value = save_picture(raw, "awards" if section == "awards" else "gee", str(target.get("title") or target.get("name")))
    else:
        value = to_value(section, key, raw)
    if key in s["lists"] and ticked(get(f, "bullets")):
        value = list(target.get(key) or []) + value
    if value in ("", [], None):
        if EDIT_FIELDS[field] == "title":
            raise FormError("The title can't be empty. Use the Remove form to delete the entry.")
        target.pop(key, None)
        msg = f"Deleted '{key}'"
    else:
        target[key] = value
        msg = f"Set '{key}'"
    if section == "skills":
        target.pop("_group", None)
        for e in cvdata.entries(section, doc):
            e.pop("_group", None)
    save(s["file"], doc, s["spaced"])
    return f"{msg} on {s['title']}: {label}"


# ---------------------------------------------------------------- profile

def profile(f: dict) -> str:
    p = cvdata.load("profile.yml")
    changed = []

    def put(obj, key, value, name):
        if value not in (None, "") and obj.get(key) != value:
            obj[key] = value
            changed.append(name)

    put(p, "name", get(f, "name"), "name")
    put(p, "summary", get(f, "summary (research profile)"), "summary")
    put(p, "email", get(f, "main email"), "main email")
    if get(f, "contact lines"):
        new = []
        for ln in lines(get(f, "contact lines")):
            label, _, url = (x.strip() for x in ln.partition("|"))
            new.append({"label": label, "url": url} if url else {"label": label})
        if [dict(c) for c in p.get("contacts") or []] != new:
            p["contacts"] = new
            changed.append("contact lines")
    if get(f, "badges under your name"):
        new = []
        for ln in lines(get(f, "badges under your name")):
            parts = [x.strip() for x in ln.split("|")]
            if parts[0].lower() not in ("accent", "green", "amber", "purple", "teal", "red"):
                parts.insert(0, "accent")
            r = {"text": parts[1] if len(parts) > 1 else "", "color": parts[0]}
            if len(parts) >= 4 and parts[3]:
                r["link"] = {"label": parts[2], "url": parts[3]}
            new.append(r)
        old = [{k: (dict(v) if isinstance(v, dict) else v) for k, v in r.items()} for r in p.get("roles") or []]
        if old != new:
            p["roles"] = new
            changed.append("badges under your name")
    put(p, "headline", "manual" if get(f, "headline").lower().startswith("manual") else "auto", "headline mode")
    put(p, "title", get(f, "manual headline"), "manual headline")
    if lines(get(f, "manual affiliation lines")) and list(p.get("affiliation") or []) != lines(get(f, "manual affiliation lines")):
        p["affiliation"] = lines(get(f, "manual affiliation lines"))
        changed.append("manual affiliation")
    put(p, "affiliation_note", get(f, "note after the affiliation"), "affiliation note")
    put(p, "career_start", get(f, "career start"), "career start")
    put(p, "orcid", get(f, "orcid"), "ORCID")
    m = p.setdefault("metrics", {})
    put(m, "source", "manual" if get(f, "citation numbers").lower().startswith("manual") else "auto", "citation source")
    for key, name in (("h_index", "manual h-index"), ("citations", "manual citations")):
        v = get(f, name)
        if v:
            put(m, key, int(v) if v.isdigit() else v, name)
    if get(f, "footer lines"):
        foot = p.setdefault("footer", {})
        if list(foot.get("lines") or []) != lines(get(f, "footer lines")):
            foot["lines"] = lines(get(f, "footer lines"))
            changed.append("footer lines")
    save("profile.yml", p)

    g = cvdata.load("gee_apps.yml")
    n = len(changed)
    put(g, "heading", get(f, "earth engine section heading"), "Earth Engine heading")
    put(g, "intro", get(f, "earth engine section intro"), "Earth Engine intro")
    put(g, "note", get(f, "earth engine section note"), "Earth Engine note")
    if len(changed) > n:
        save("gee_apps.yml", g)
    if not changed:
        raise FormError("Nothing was different from what is on the site now.")
    return "Updated: " + ", ".join(changed)


# ---------------------------------------------------------------- main

def main() -> int:
    body = os.environ.get("ISSUE_BODY", "")
    kind = detect(os.environ.get("ISSUE_TITLE", ""), os.environ.get("ISSUE_LABELS", ""), body)
    out = os.environ.get("GITHUB_OUTPUT")
    if not kind:
        print("Not a CV form; nothing to do.")
        if out:
            Path(out).open("a").write("handled=false\n")
        return 0
    f = parse_form(body)
    try:
        if kind == "remove":
            summary = remove(f)
        elif kind == "edit":
            summary = edit(f)
        elif kind == "profile":
            summary = profile(f)
        else:
            summary = add(kind, f)
    except FormError as e:
        print(f"::error::{e}")
        if out:
            with open(out, "a", encoding="utf-8") as o:
                o.write("handled=true\nerror<<__END__\n" + str(e) + "\n__END__\n")
        return 1
    print(summary)
    if out:
        with open(out, "a", encoding="utf-8") as o:
            o.write("handled=true\nsummary<<__END__\n" + summary + "\n__END__\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
