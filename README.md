# Xiaomin Zhong: personal academic homepage

Personal site for Dr Xiaomin (Billy) Zhong, health data epidemiologist at the
University of Oxford. Served by GitHub Pages from the user-root repo
`BillyZhongUOM/BillyZhongUOM.github.io` at <https://billyzhonguom.github.io/>.

Its main job is to be the authoritative anchor page for the name "Xiaomin Zhong",
so search engines can recognise one person and merge the scattered profiles
(Google Scholar, ORCID, Wikidata, LinkedIn, ResearchGate, the Oxford and Manchester
pages) into a single entity. The `schema.org` `Person` block with `sameAs` links on
the home page does that, so keep it accurate.

## Pages

| URL | Content |
|---|---|
| `/` | Name, role, portrait, first-person bio, research areas, news, five selected papers, contact and profiles |
| `/publications/` | Every paper and preprint, grouped by year |
| `/projects/` | Funded research projects with their papers, dashboards and algorithms |
| `/cv/` | Web CV. The print stylesheet makes it a clean PDF (button on the page) |
| `/news/` | All news items |

## How it is built

Content lives in `content/`. `build.py` (Python standard library only) renders it
into static HTML, which is committed. GitHub Pages serves the files as they are,
so there is no build step on the server.

```bash
python3 build.py
```

**Edit `content/`, never the generated HTML.** The next build overwrites
`index.html`, `publications/`, `projects/`, `cv/`, `news/`, `404.html`,
`sitemap.xml` and `robots.txt`.

| File | Holds |
|---|---|
| `content/profile.json` | Name, roles, lede, address, profile links, `sameAs`, site URL |
| `content/metrics.json` | Citation metrics from Google Scholar. Written by `tools/refresh.py`, not by hand |
| `content/ignored_dois.json` | DOIs the refresh should not report as new papers, each with a reason |
| `content/about.html` | The bio and research areas on the home page (HTML fragment) |
| `content/publications.json` | One verified entry per paper |
| `content/news.json` | News items, newest first, dated `YYYY-MM` |
| `content/projects.json` | Research projects |
| `content/cv.json` | Positions, education, editorial, teaching, talks |
| `assets/site.css`, `assets/site.js` | Styles and the two small enhancements (author list toggle, print button) |

The build fails if a page contains an em or en dash, an internal link is broken,
a journal article was verified against fewer than two sources, or the news list
is out of order.

## Common updates

- **New paper.** `python3 tools/fetch_pub.py --append <doi>` fetches the record
  from Crossref and Europe PMC, cross-checks title, journal, volume, pages and
  author order, and appends it. Review the entry, set `"selected": true` if it
  should replace one of the five on the home page, then rebuild.
- **News.** Add an item at the top of `content/news.json`.
- **Citation metrics.** Automatic, see "Automatic refresh". To refresh and
  publish by hand: `bash tools/publish_refresh.sh`.
- **Address.** `address_title`, `address_url` and `address_lines` in
  `content/profile.json` (Big Data Institute since November 2026).
- **Bio or research areas.** Edit `content/about.html`.
- **Photo.** Replace `assets/portrait.jpg` (square, about 720 px), then run
  `python3 assets/make_og.py` to refresh the share card.
- **Chinese name.** 仲笑民 is shown in Xingkai (行楷) as a small picture, so it looks
  the same on devices that have no such font. The characters come from `name_zh`
  in `content/profile.json`; `python3 assets/make_name_zh.py` redraws
  `assets/name-zh-light.png` and `assets/name-zh-dark.png` from the "Xingkai SC"
  font that ships with macOS (Mac only, needs Pillow). The text itself stays on
  the page as the image's alt text, in the bio and in the structured data.
- **Custom domain.** Not in use. See "Custom domain" below before changing
  `site_url`: the build writes the `CNAME` file itself once `site_url` names a
  domain of our own, and pushing that file switches the live address.

## Automatic refresh

Two jobs keep outside data fresh. Both can commit to `main`, so
**run `git pull --rebase` before editing locally.**

**Citation metrics, weekly, on Billy's own machine.** A scheduled task in the
Claude desktop app (`homepage-citation-refresh`, Mondays) runs
`bash tools/publish_refresh.sh`. The script pulls, makes one request to the public
Google Scholar profile (its `robots.txt` allows profile pages), and if the
numbers changed or the recorded date is a week old it rewrites
`content/metrics.json`, rebuilds and pushes. It runs here because Google Scholar
refuses GitHub's servers (HTTP 403 on both attempts, 19 November 2026). If Google
declines the request or asks for a human check, nothing changes and the next run
tries again; the script never tries to get round that. Numbers that look wrong
(a collapse, a jump, someone else's profile) are rejected. The script stops
without touching anything if the folder has uncommitted work. The task runs
while the app is open, or at the next launch if it was closed. Run the script by
hand at any time for an immediate refresh.

**New papers, daily, on GitHub.** `.github/workflows/refresh.yml` runs
`tools/refresh.py --skip-metrics` every day at 05:23 UTC. DOIs attached to the
ORCID iD, on the ORCID record or in Europe PMC, that are not in
`content/publications.json` (including each entry's `versions`) or in
`content/ignored_dois.json` are listed in an issue called "New papers to
review". Nothing is published automatically.

**Acting on that issue.** Actions tab, "Refresh site data", "Run workflow":
paste a DOI into `add_doi` to add the paper (checked against Crossref and
Europe PMC; the run stops without publishing if they disagree) or into
`ignore_doi` to dismiss it. The workflow then commits as `github-actions[bot]`.
When a preprint already listed is published, add the article and then remove the
preprint entry by hand, recording its DOI under the article's `versions`.

`python3 tools/refresh.py --dry-run` looks without writing, and
`python3 tools/test_refresh.py` runs the offline tests. GitHub pauses scheduled
workflows in a repository with no commits for 60 days and sends an email;
re-enable it from the Actions tab if that ever happens.

## Preview

```bash
python3 -m http.server 8250
```

Registered as `personal-website` in the workspace `.claude/launch.json`.

## Custom domain (not in use)

The site stays at `billyzhonguom.github.io`. A custom domain was considered in
November 2026 and set aside. If one is ever adopted, do it in this order. Other
sites are published from the same GitHub account, and a wrong order can take
them offline or let another GitHub user claim the domain.

1. Buy the domain with auto-renew on.
2. Verify it for GitHub Pages first: GitHub profile Settings, Pages, Add a
   domain, then add the TXT record GitHub shows
   (`_github-pages-challenge-BillyZhongUOM.<domain>`) and click Verify. Keep the
   record permanently.
3. Add the DNS records (on Cloudflare, "DNS only", not proxied):

   | Type | Name | Value |
   |---|---|---|
   | A | `@` | `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153` |
   | AAAA | `@` | `2606:50c0:8000::153`, `2606:50c0:8001::153`, `2606:50c0:8002::153`, `2606:50c0:8003::153` |
   | CNAME | `www` | `billyzhonguom.github.io` |

4. Check that `dig +short <domain>` returns the four GitHub addresses.
5. Decide how to attach it. Publishing this site from a repository of its own
   that carries the `CNAME` moves only the homepage. Pushing the `CNAME` to this
   user-site repository moves every project site on the account to
   `<domain>/<name>/` and redirects the old addresses.
6. Set `site_url` in `content/profile.json` to the new address and run
   `python3 build.py`. The build writes `CNAME` and every canonical URL. Commit
   and push.
7. Once GitHub has issued the certificate, turn on Enforce HTTPS in the
   repository's Pages settings.

DNS values and verification steps are from GitHub's documentation, read on
13 November 2026.

## Deploy

```bash
git pull --rebase
git add -A && git commit -m "..." && git push
```

Pages rebuilds in 1 to 3 minutes on push to `main`. Pull first: the automatic
refresh also commits to `main`.

## Content rules

- Only real, verifiable content. Positions, education, projects, teaching and
  talks follow the current CV; the bio follows the Oxford Population Health
  profile.
- The public page never carries a phone number, unpublished results, the names
  of students, or work that is under review at a named journal.
- UK spelling, no em or en dashes, hyphens for numeric ranges.

## Design

Scholarly and typographic: system serif for headings and prose, system sans for
metadata, one Oxford-leaning navy accent, one 3px radius, light and dark themes
that follow the reader's system setting. No web fonts, frameworks or trackers.
Two layout families: a main column with a margin column on the home page, and
rail plus content rows on the other pages.

`notes/` is git-ignored (internal working records).
