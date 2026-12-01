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

## Changing your CV

### Option 1: fill in a form (works from the GitHub phone app too)

**Issues** tab → **New issue** → pick a form → fill it in → **Submit**. A bot applies it,
closes the issue with a summary of what changed, and the site redeploys in a few minutes.
If something is wrong with what you typed, the bot comments on the issue: edit the issue
and it tries again. Only issues you open yourself are processed.

| Form | What it does | What it asks |
|---|---|---|
| Add a job or role | New job at the top of Experience. Tick the current roles it replaces and they get an end date. | Role, organisation, start, end (empty = Present), roles that end + their end date, bullet points |
| End a current role | Replaces "Present" with an end date | Roles to end (tick-boxes), end date |
| Add a publication | New paper (use it for in press / under review; published ones also arrive via OpenAlex) | Authors, title, year, venue, status, domain, badge, DOI, lead author |
| Add an award or recognition | New award card | Title, organisation, year, description, icon, picture |
| Add a degree or course | New entry at the top of Education | Degree, school, dates, note (GPA...), details |
| Add a referee | New referee card, first or last | Name, position, email |
| Add an Earth Engine app | New app card | Name, badge, colour, description, tags, link, picture |
| Add a skill | New tag in a skill group (or a new group) | Group, skill, level |
| Remove entries | Deletes anything you tick, from every section | Tick-box list per section |
| Edit an entry | Changes one field of any job, paper, award, degree, referee, app or skill | Entry, field, new value |
| Edit profile, summary and page texts | Everything that isn't a list: name, research summary, contact lines, badges under your name, headline, career start, ORCID, citation numbers, footer, Earth Engine section texts | Pre-filled with what's on the site now; change what you need |

**Pictures:** drag an image file into a form's *Picture* box. The bot saves it into the site.
Award pictures (usually logos) are centred on a white card so the oval badge shows the whole logo.

The lists inside the forms (your current roles, the entries you can remove or edit) and the
pre-filled profile texts are regenerated automatically after every change, so they always match
the site. To edit a sentence inside a long list of bullets, use *Edit an entry* with
"Bullet points" (it replaces the list), or edit the data file directly (Option 2).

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

### Pictures by hand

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
scripts/log_entry.py      applies a submitted form to the data files
scripts/sync_forms.py     regenerates the forms in .github/ISSUE_TEMPLATE from the data
scripts/cvdata.py         where each section lives and how its entries are named
.github/workflows/        deploy on push · weekly update · apply forms · refresh forms
```

## Preview locally (optional)

```bash
pip install -r requirements.txt
python scripts/build.py        # writes _site/index.html
open _site/index.html
```

## One-time setup

**Settings → Pages → Build and deployment → Source: GitHub Actions.**
