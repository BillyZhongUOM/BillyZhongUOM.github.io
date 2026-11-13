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
| `content/profile.json` | Name, roles, lede, profile links, citation metrics snapshot, `sameAs`, site URL |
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
- **Citation metrics.** Update the `metrics` block in `content/profile.json`
  with the numbers and the date read from Google Scholar.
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
git add -A && git commit -m "..." && git push
```

Pages rebuilds in 1 to 3 minutes on push to `main`.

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
