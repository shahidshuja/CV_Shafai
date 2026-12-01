"""Publications that appear on the page only because OpenAlex found them."""
from __future__ import annotations

import yaml

from build import DATA, merge_openalex, norm_doi
from cvdata import SECTIONS


def auto_publications() -> list[tuple[str, dict]]:
    pf = yaml.safe_load((DATA / "publications.yml").read_text(encoding="utf-8")) or {}
    wf = DATA / "openalex_works.yml"
    works = (yaml.safe_load(wf.read_text(encoding="utf-8")) or {}).get("works", []) if wf.exists() else []
    hide = {norm_doi(d) for d in pf.get("hide_dois") or []}
    merged, _ = merge_openalex([dict(e) for e in pf.get("entries") or []], works, hide)
    label = SECTIONS["publications"]["label"]
    return [(f"{label(e)} [OpenAlex]", e) for e in merged if e.get("auto")]
