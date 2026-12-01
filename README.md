# CV — (Ir.) Shahid S. Shafai

Live site: **https://shahidshuja.github.io/CV_Shafai/**

The page is built from small data files in [`data/`](data/). You never edit HTML:
change a data file (or fill in a form), and GitHub rebuilds and republishes the site in
about two minutes.

## What updates by itself

Every Monday a GitHub Action reads your ORCID record
([0000-0002-7118-480X](https://orcid.org/0000-0002-7118-480X)) on **OpenAlex**, a free and
open scholarly database (Crossref is the fallback). It updates:

- **h-index and citations** in the header and the Publications section
- **citation counts** next to each paper it recognises
- **new publications**: a paper linked to your ORCID that is not in `data/publications.yml`
  yet is added to the page automatically
- **in press / under review papers** move to *Published* once they appear as journal articles

To run it now instead of waiting for Monday: **Actions** tab → *Update publications & metrics* →
**Run workflow**.

OpenAlex can count citations differently from Google Scholar. If you prefer to show your own
numbers, set `source: manual` under `metrics:` in `data/profile.yml` and type them there.

## Logging something new

### Option 1: fill in a form (works from the GitHub phone app too)

**Issues** tab → **New issue** → pick one:

| Form | Adds to |
|---|---|
| Log a new job or role | Experience (top of the list). Tick any current roles it replaces and give their end date. |
| End a current role | Sets the end date on roles that still say Present |
| Log a new publication | Publications (use it for in press / under review papers) |
| Log a new award or recognition | Awards (top of the list) |

Press **Submit**. A bot adds the entry to the data file, closes the issue with a summary, and the
site redeploys. Only issues you open yourself are processed.

### Option 2: edit the data file on GitHub

Open the file, click the ✏️ pencil, copy an existing block, edit it, and **Commit changes**.

| To change | Edit |
|---|---|
| Name, headline, contact details, summary, roles under your name | `data/profile.yml` |
| Jobs | `data/experience.yml` |
| Degrees | `data/education.yml` |
| Papers | `data/publications.yml` |
| Skills | `data/skills.yml` |
| Earth Engine apps | `data/gee_apps.yml` |
| Awards | `data/awards.yml` |
| Referees | `data/referees.yml` |

**Example: you change jobs.** In `data/experience.yml`, set the old job's `dates` to end
(e.g. `"2023 – Mar 2027"`) and add the new one at the top:

```yaml
- role: "Research Associate — Remote Sensing of Water Quality"
  org: "United Arab Emirates University, Al Ain, UAE"
  dates: "Apr 2027 – Present"
  bullets:
    - "**HAB early warning:** Sentinel-3 OLCI and Sentinel-2 retrieval of chlorophyll-a ..."
```

The headline under your name follows automatically: it shows your newest current job
(the first entry whose dates say Present) and its organisation. Add `headline:` and
`affiliation:` to that entry to word it differently, or set `headline: manual` in
`data/profile.yml` to fix it by hand.

The tick-box lists of current roles in the job forms are refreshed by a workflow whenever
`data/experience.yml` changes.

**Example: a new paper under review.** In `data/publications.yml`, add under `entries:`

```yaml
- authors: "Shafai, S.S.; Kumar, S."
  title: "Your paper title."
  year: 2027
  venue: "Remote Sensing of Environment (RSE)."
  venue_short: RSE
  status: under_review      # published | in_press | under_review
  domain: sar               # sar | soil | lulc | bio | water | cryo | other
  lead: true
```

Counts, filter buttons and both charts are calculated from this list, so there are no numbers to
update by hand. Adding a `doi:` to an entry makes its title a link and helps the weekly job match
it on OpenAlex.

In text fields, `**bold**` and `[link text](https://...)` work.

### Pictures

Upload images to `assets/gee/` or `assets/awards/` (on GitHub: open the folder → **Add file →
Upload files**), then point to them in `data/gee_apps.yml` (`image: "assets/gee/lst.jpg"`) or
`data/awards.yml` (`image: "assets/awards/snowex.jpg"`). A full `https://` link works too.

## Files

```
data/                     your content (edit these)
  metrics.yml             written by the weekly job (do not edit)
  openalex_works.yml      written by the weekly job (do not edit)
templates/index.html.j2   page design (same look as the original hand-written page)
scripts/build.py          data + template → _site/index.html
scripts/update_openalex.py  weekly OpenAlex / Crossref fetch
scripts/log_entry.py      turns a "Log a new ..." issue into a data entry
.github/workflows/        deploy on push · weekly update · issue forms
```

## Preview locally (optional)

```bash
pip install -r requirements.txt
python scripts/build.py        # writes _site/index.html
open _site/index.html
```

## One-time setup

**Settings → Pages → Build and deployment → Source: GitHub Actions.**
