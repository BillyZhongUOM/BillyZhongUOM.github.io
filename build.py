#!/usr/bin/env python3
"""Build the personal academic homepage. Standard library only.

    python3 build.py

Reads content/ (profile, about, news, projects, CV, publications) and writes
the five pages plus 404.html, sitemap.xml and robots.txt. The generated HTML
is committed, so GitHub Pages serves it as plain files with no build step.

Edit content/, never the generated HTML: the next build overwrites it.
"""
import datetime
import hashlib
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"


def load(name):
    return json.loads((CONTENT / name).read_text(encoding="utf-8"))


PROFILE = load("profile.json")
PUBS = load("publications.json")
NEWS = load("news.json")
PROJECTS = load("projects.json")
CV = load("cv.json")
ABOUT = (CONTENT / "about.html").read_text(encoding="utf-8").strip()

SITE = PROFILE["site_url"].rstrip("/")
HOST = SITE.split("://", 1)[-1].split("/", 1)[0]
NAME = PROFILE["name"]
TODAY = datetime.date.today()

NAV = [
    ("About", "/"),
    ("Publications", "/publications/"),
    ("Projects", "/projects/"),
    ("CV", "/cv/"),
    ("News", "/news/"),
]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_LONG = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
HOME_NEWS_COUNT = 8


# ---------- small helpers ----------

def esc(s):
    return html.escape(str(s), quote=True)


def asset(path):
    """Root-relative URL with a short content hash, so a push is never masked by a cached file."""
    digest = hashlib.sha1((ROOT / path).read_bytes()).hexdigest()[:8]
    return "/%s?v=%s" % (path, digest)


def png_size(path):
    """Width and height from a PNG header, so the page reserves the right space."""
    head = (ROOT / path).read_bytes()[:24]
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def month_label(ym):
    year, month = ym.split("-")
    return "%s %s" % (MONTHS[int(month) - 1], year)


def long_date(d):
    return "%d %s %d" % (d.day, MONTHS_LONG[d.month - 1], d.year)


def is_me(author):
    a = author.lower()
    return a.startswith("xiaomin") and a.endswith("zhong")


def me_index(pub):
    for i, a in enumerate(pub["authors"]):
        if is_me(a):
            return i
    return -1


ARTICLES = [p for p in PUBS if p["type"] == "article"]
PREPRINTS = [p for p in PUBS if p["type"] == "preprint"]
FIRST_AUTHOR = [p for p in ARTICLES if me_index(p) == 0]
SELECTED = [p for p in PUBS if p.get("selected")]
METRICS = PROFILE["metrics"]
METRICS_DATE = datetime.date.fromisoformat(METRICS["date"])


def plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


# ---------- publication fragments ----------

def authors_html(pub, collapse=True):
    parts = ["<strong>%s</strong>" % esc(a) if is_me(a) else esc(a) for a in pub["authors"]]
    n = len(parts)
    visible = max(3, me_index(pub) + 1)
    if not collapse or n <= 8 or n - visible <= 2:
        return ", ".join(parts)
    label = "and %d more" % (n - visible)
    return (
        '%s<span class="more" hidden>, %s</span> '
        '<button type="button" class="more-btn" aria-expanded="false" data-closed="%s">%s</button>'
        % (", ".join(parts[:visible]), ", ".join(parts[visible:]), label, label)
    )


def venue_html(pub):
    journal = "<cite>%s</cite>" % esc(pub["journal"])
    if pub["type"] == "preprint":
        return '%s %d <span class="tag">Preprint</span>' % (journal, pub["year"])
    out = "%s %d" % (journal, pub["year"])
    if pub.get("volume"):
        out += "; %s" % esc(pub["volume"])
        if pub.get("issue"):
            out += "(%s)" % esc(pub["issue"])
    if pub.get("pages"):
        out += ": %s" % esc(pub["pages"])
    return out


def pub_links_html(pub):
    items = [("Preprint" if pub["type"] == "preprint" else "Article", "https://doi.org/" + pub["doi"])]
    if pub.get("pmid"):
        items.append(("PubMed", "https://pubmed.ncbi.nlm.nih.gov/%s/" % pub["pmid"]))
    if pub.get("pmcid"):
        items.append(("Free full text", "https://pmc.ncbi.nlm.nih.gov/articles/%s/" % pub["pmcid"]))
    for link in pub.get("links", []):
        items.append((link["label"], link["url"]))
    return " ".join(
        '<a href="%s" aria-label="%s">%s</a>' % (esc(url), esc("%s: %s" % (label, pub["title"])), esc(label))
        for label, url in items
    )


def pub_inner(pub, collapse=True):
    # The DOI is printed as text only on paper, where the link labels mean nothing.
    return (
        '  <p class="pub-title"><a href="https://doi.org/%s">%s</a></p>\n'
        '  <p class="pub-authors">%s</p>\n'
        '  <p class="pub-venue">%s<span class="print-only">. doi:%s</span></p>\n'
        '  <p class="pub-links">%s</p>\n'
    ) % (
        esc(pub["doi"]), esc(pub["title"]), authors_html(pub, collapse),
        venue_html(pub), esc(pub["doi"]), pub_links_html(pub),
    )


def pub_li(pub, collapse=True):
    return '<li class="pub">\n' + pub_inner(pub, collapse) + "</li>"


def pub_row(pub):
    """A publication as a rail row (year in the rail), used on the CV page."""
    return (
        '<li class="row">\n'
        '  <p class="when">%d</p>\n'
        "  <div>\n%s  </div>\n"
        "</li>"
    ) % (pub["year"], pub_inner(pub).replace("\n  ", "\n    ").replace("  <p", "    <p", 1))


def links_p(links, cls="entry-links"):
    if not links:
        return ""
    return '<p class="%s">%s</p>' % (
        cls,
        " ".join('<a href="%s">%s</a>' % (esc(l["url"]), esc(l["label"])) for l in links),
    )


# ---------- page shell ----------

def shell(*, path, title, description, main, body_class="", jsonld=None, og_type="website", extra_head=""):
    url = SITE + path
    nav_items = "".join(
        '<li><a href="%s"%s>%s</a></li>' % (href, ' aria-current="page"' if href == path else "", label)
        for label, href in NAV
    )
    ld = ""
    if jsonld is not None:
        ld = '<script type="application/ld+json">\n%s\n</script>\n' % json.dumps(jsonld, indent=1, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<!-- Generated by build.py from content/. Edit the content files, then rebuild. -->
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="author" content="{esc(NAME)}">
<link rel="canonical" href="{url}">
<meta name="theme-color" content="#fbfaf7" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f1519" media="(prefers-color-scheme: dark)">
<link rel="icon" href="{asset('assets/favicon.svg')}" type="image/svg+xml">
<link rel="icon" href="{asset('assets/favicon-48.png')}" type="image/png" sizes="48x48">
<link rel="apple-touch-icon" href="{asset('assets/apple-touch-icon.png')}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{esc(NAME)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/assets/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
{extra_head}<link rel="stylesheet" href="{asset('assets/site.css')}">
<noscript><style>.more[hidden]{{display:inline}}.more-btn{{display:none}}</style></noscript>
{ld}</head>
<body{' class="%s"' % body_class if body_class else ''}>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
  <div class="wrap bar">
    <a class="brand" href="/">{esc(NAME)}</a>
    <nav class="nav" aria-label="Primary"><ul>{nav_items}</ul></nav>
  </div>
</header>
<main id="main">
{main}
</main>
<footer class="site-footer">
  <div class="wrap foot">
    <span>&copy; {TODAY.year} {esc(NAME)}</span>
    <span>Last updated {long_date(TODAY)}</span>
  </div>
</footer>
<script src="{asset('assets/site.js')}" defer></script>
</body>
</html>
"""


def page_head(h1, sub_html, actions_html=""):
    actions = '\n  <p class="page-actions">%s</p>' % actions_html if actions_html else ""
    return (
        '<header class="page-head wrap">\n'
        "  <h1>%s</h1>\n"
        '  <p class="page-sub">%s</p>%s\n'
        "</header>"
    ) % (h1, sub_html, actions)


# ---------- pages ----------

def person_jsonld():
    return {
        "@type": "Person",
        "@id": SITE + "/#person",
        "name": NAME,
        "alternateName": ["Billy Zhong", PROFILE["name_zh"]],
        "givenName": "Xiaomin",
        "familyName": "Zhong",
        "honorificPrefix": "Dr",
        "jobTitle": PROFILE["job_title"],
        "url": SITE + "/",
        "image": SITE + "/assets/portrait.jpg",
        "email": "mailto:" + PROFILE["email"],
        "worksFor": {
            "@type": "Organization",
            "name": "Nuffield Department of Population Health, University of Oxford",
            "url": "https://www.ndph.ox.ac.uk/",
        },
        "affiliation": {
            "@type": "CollegeOrUniversity",
            "name": "University of Oxford",
            "url": "https://www.ox.ac.uk/",
        },
        "alumniOf": [
            {"@type": "CollegeOrUniversity", "name": "University of Manchester"},
            {"@type": "CollegeOrUniversity", "name": "Peking University"},
        ],
        "knowsAbout": PROFILE["knows_about"],
        "sameAs": PROFILE["same_as"],
    }


def build_home():
    title = "Xiaomin Zhong | Health Data Epidemiologist, University of Oxford"
    description = (
        "Dr Xiaomin (Billy) Zhong is a health data epidemiologist at the University of Oxford, "
        "Nuffield Department of Population Health. His research uses linked national health records "
        "to study venous thromboembolism and bleeding, infection and sepsis, and trends in disease burden."
    )
    roles = "\n      ".join('<p class="role">%s</p>' % r for r in PROFILE["roles_html"])
    hero_links = "".join(
        '<li><a href="%s">%s</a></li>' % (esc(l["url"]), esc(l["label"])) for l in PROFILE["hero_links"]
    )
    address = "<br>".join(esc(line) for line in PROFILE["address_lines"])
    zh_w, zh_h = png_size("assets/name-zh-light.png")
    news = "\n        ".join(
        '<li><time datetime="%s">%s</time><p>%s</p></li>' % (n["date"], month_label(n["date"]), n["html"])
        for n in NEWS[:HOME_NEWS_COUNT]
    )
    selected = "\n        ".join(pub_li(p).replace("\n", "\n        ") for p in SELECTED)
    profiles = "\n        ".join(
        '<li><a rel="me" href="%s">%s</a><span>%s</span></li>' % (esc(p["url"]), esc(p["label"]), esc(p["note"]))
        for p in PROFILE["profiles"]
    )
    main = f"""<div class="wrap">
  <section class="hero cols" id="top" aria-labelledby="name">
    <div class="hero-main">
      <h1 id="name"><span class="latin">{esc(NAME)}</span> <picture class="zh"><source srcset="{asset('assets/name-zh-dark.png')}" media="(prefers-color-scheme: dark)"><img src="{asset('assets/name-zh-light.png')}" alt="{esc(PROFILE['name_zh'])}" lang="zh-Hans" width="{zh_w}" height="{zh_h}"></picture></h1>
      {roles}
      <p class="lede">{esc(PROFILE['lede'])}</p>
      <ul class="link-row">{hero_links}</ul>
    </div>
    <figure class="portrait">
      <img src="{asset('assets/portrait.jpg')}" width="717" height="720" alt="Portrait of Dr Xiaomin (Billy) Zhong" fetchpriority="high">
      <figcaption><a href="https://www.ndph.ox.ac.uk/team/xiaomin-zhong">Oxford Population Health</a><br>{address}</figcaption>
    </figure>
  </section>

  <div class="band cols">
    <section id="about" class="prose" aria-labelledby="about-h">
      <h2 id="about-h">About</h2>
      {ABOUT}
    </section>
    <aside id="news" class="margin" aria-labelledby="news-h">
      <h2 id="news-h">News</h2>
      <ol class="news-list">
        {news}
      </ol>
      <p class="more-link"><a href="/news/">All news</a></p>
    </aside>
  </div>

  <section id="publications" class="band" aria-labelledby="pubs-h">
    <h2 id="pubs-h">Selected publications</h2>
    <div class="cols">
      <ol class="pubs">
        {selected}
      </ol>
      <aside class="margin" aria-label="Publication summary">
        <dl class="facts">
          <div><dt>Peer-reviewed papers</dt><dd>{len(ARTICLES)}</dd></div>
          <div><dt>As first author</dt><dd>{len(FIRST_AUTHOR)}</dd></div>
          <div><dt>Citations</dt><dd>{METRICS['citations']}</dd></div>
          <div><dt>h-index</dt><dd>{METRICS['h_index']}</dd></div>
        </dl>
        <p class="facts-note">Citation figures from <a href="{esc(METRICS['source_url'])}">{esc(METRICS['source'])}</a>, {long_date(METRICS_DATE)}.</p>
        <p class="more-link"><a href="/publications/">All publications</a></p>
      </aside>
    </div>
  </section>

  <div class="band cols">
    <section id="contact" aria-labelledby="contact-h">
      <h2 id="contact-h">Contact</h2>
      <div class="prose"><p>{esc(PROFILE['contact_note'])}</p></div>
      <p class="email"><a href="mailto:{esc(PROFILE['email'])}">{esc(PROFILE['email'])}</a></p>
    </section>
    <aside id="profiles" class="margin" aria-labelledby="profiles-h">
      <h2 id="profiles-h">Elsewhere</h2>
      <ul class="profile-list">
        {profiles}
      </ul>
    </aside>
  </div>
</div>"""
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": SITE + "/#website",
                "url": SITE + "/",
                "name": NAME,
                "inLanguage": "en-GB",
            },
            {
                "@type": "ProfilePage",
                "@id": SITE + "/#profilepage",
                "url": SITE + "/",
                "name": title,
                "isPartOf": {"@id": SITE + "/#website"},
                "mainEntity": {"@id": SITE + "/#person"},
                "dateModified": TODAY.isoformat(),
            },
            person_jsonld(),
        ],
    }
    extra = (
        '<meta property="profile:first_name" content="Xiaomin">\n'
        '<meta property="profile:last_name" content="Zhong">\n'
    )
    return shell(
        path="/", title=title, description=description, main=main, body_class="home",
        jsonld=jsonld, og_type="profile", extra_head=extra,
    )


def build_publications():
    years = sorted({p["year"] for p in PUBS}, reverse=True)
    groups = []
    for year in years:
        items = "\n    ".join(pub_li(p).replace("\n", "\n    ") for p in PUBS if p["year"] == year)
        groups.append(
            '<section class="year-group" aria-labelledby="y-%d">\n'
            '  <h2 class="year" id="y-%d">%d</h2>\n'
            '  <ol class="pubs">\n    %s\n  </ol>\n'
            "</section>" % (year, year, year, items)
        )
    sub = (
        "%s and %s, newest first. %d citations and an h-index of %d on "
        '<a href="%s">%s</a> as of %s.'
        % (
            plural(len(ARTICLES), "peer-reviewed paper"),
            plural(len(PREPRINTS), "preprint"),
            METRICS["citations"],
            METRICS["h_index"],
            esc(METRICS["source_url"]),
            esc(METRICS["source"]),
            long_date(METRICS_DATE),
        )
    )
    main = page_head("Publications", sub) + '\n<div class="wrap">\n' + "\n".join(groups) + "\n</div>"
    jsonld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "@id": SITE + "/publications/",
        "url": SITE + "/publications/",
        "name": "Publications by %s" % NAME,
        "about": {"@id": SITE + "/#person"},
        "mainEntity": {
            "@type": "ItemList",
            "numberOfItems": len(PUBS),
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": i + 1,
                    "item": {
                        "@type": "ScholarlyArticle",
                        "name": p["title"],
                        "author": [{"@type": "Person", "name": a} for a in p["authors"] if "Collaborative" not in a],
                        "datePublished": p.get("online") or str(p["year"]),
                        "isPartOf": {"@type": "Periodical", "name": p["journal"]},
                        "sameAs": "https://doi.org/" + p["doi"],
                    },
                }
                for i, p in enumerate(PUBS)
            ],
        },
    }
    description = (
        "Peer-reviewed papers and preprints by Xiaomin Zhong, health data epidemiologist at the "
        "University of Oxford: pulmonary embolism, pneumothorax, sepsis, antibiotic prescribing and "
        "other studies using linked national health records."
    )
    return shell(
        path="/publications/", title="Publications | %s" % NAME, description=description,
        main=main, jsonld=jsonld,
    )


def build_projects():
    rows = []
    for pr in PROJECTS:
        rows.append(
            '<article class="row entry" id="%s">\n'
            '  <p class="when"><b>%s</b>%s</p>\n'
            "  <div>\n"
            "    <h2>%s</h2>\n"
            "    %s\n"
            "    %s\n"
            "  </div>\n"
            "</article>"
            % (esc(pr["id"]), esc(pr["funder"]), esc(pr["years"]), esc(pr["title"]), pr["html"], links_p(pr["links"]))
        )
    sub = "Funded research I have worked on, with the papers, dashboards and algorithms that came out of it."
    main = page_head("Research projects", sub) + '\n<div class="wrap">\n' + "\n".join(rows) + "\n</div>"
    description = (
        "Research projects of Xiaomin Zhong at the University of Oxford: venous thromboembolism and "
        "major bleeding, diabetes phenotyping, antibiotic-resistant bloodstream infections, sepsis and "
        "health inequalities, and risk prediction for antibiotic prescribing."
    )
    return shell(path="/projects/", title="Research projects | %s" % NAME, description=description, main=main)


def cv_rows(items):
    out = []
    for it in items:
        where = it.get("where_html") or esc(it.get("where", ""))
        where_p = '\n      <p class="where">%s</p>' % where if where else ""
        detail = '\n      <p class="detail">%s</p>' % it["html"] if it.get("html") else ""
        out.append(
            '<li class="row">\n'
            '    <p class="when">%s</p>\n'
            "    <div>\n"
            "      <h3>%s</h3>%s%s\n"
            "    </div>\n"
            "  </li>" % (esc(it["when"]), esc(it["title"]), where_p, detail)
        )
    return '<ol class="rows">\n  ' + "\n  ".join(out) + "\n</ol>"


def build_cv():
    def block(heading, body, cls=""):
        return '<section class="cv-block%s">\n<h2>%s</h2>\n%s\n</section>' % (cls, heading, body)

    project_items = [{"when": pr["years"], "title": pr["title"], "where": pr["funder"]} for pr in PROJECTS]
    selected = "\n  ".join(pub_row(p).replace("\n", "\n  ") for p in SELECTED)
    pubs_body = (
        '<ol class="rows">\n  %s\n</ol>\n'
        '<p class="cv-note">Five selected papers are shown. The <a href="/publications/">publications page</a> '
        "lists all %s and %s.</p>"
        % (selected, plural(len(ARTICLES), "peer-reviewed paper"), plural(len(PREPRINTS), "preprint"))
    )
    projects_body = (
        cv_rows(project_items)
        + '\n<p class="cv-note">Descriptions and outputs are on the <a href="/projects/">projects page</a>.</p>'
    )
    blocks = [
        block("Positions", cv_rows(CV["positions"])),
        block("Education", cv_rows(CV["education"])),
        block("Selected publications", pubs_body),
        block("Research projects", projects_body),
        block("Editorial experience", cv_rows(CV["editorial"])),
        block("Teaching, supervision and examining", cv_rows(CV["teaching"])),
        block("Invited talks and conference roles", cv_rows(CV["talks"])),
    ]
    sub = (
        'Dr Xiaomin (Billy) Zhong, Health Data Epidemiologist, University of Oxford. '
        '<a href="mailto:%s">%s</a>' % (esc(PROFILE["email"]), esc(PROFILE["email"]))
    )
    actions = '<button type="button" class="btn" data-print hidden>Print or save as PDF</button>'
    main = page_head("Curriculum vitae", sub, actions) + '\n<div class="wrap">\n' + "\n".join(blocks) + "\n</div>"
    description = (
        "Curriculum vitae of Dr Xiaomin (Billy) Zhong, health data epidemiologist at the Nuffield "
        "Department of Population Health, University of Oxford: positions, education, publications, "
        "research projects, editorial work, teaching and talks."
    )
    return shell(path="/cv/", title="Curriculum vitae | %s" % NAME, description=description, main=main)


def build_news():
    rows = "\n  ".join(
        '<li class="row">\n'
        '    <p class="when"><time datetime="%s">%s</time></p>\n'
        "    <p>%s</p>\n"
        "  </li>" % (n["date"], month_label(n["date"]), n["html"])
        for n in NEWS
    )
    main = (
        page_head("News", "Papers, talks and roles, newest first.")
        + '\n<div class="wrap news-rows">\n<ol class="rows">\n  '
        + rows
        + "\n</ol>\n</div>"
    )
    description = "News from Xiaomin Zhong, health data epidemiologist at the University of Oxford: new papers, talks and roles."
    return shell(path="/news/", title="News | %s" % NAME, description=description, main=main)


def build_404():
    main = page_head(
        "Page not found",
        'That address does not exist on this site. Go back to the <a href="/">home page</a>, '
        'or see the <a href="/publications/">publications</a>.',
    )
    page = shell(path="/404.html", title="Page not found | %s" % NAME, description="Page not found.", main=main)
    return page.replace('<link rel="canonical" href="%s/404.html">' % SITE, '<meta name="robots" content="noindex">')


# ---------- checks ----------

def check(pages):
    problems = []
    for path, text in pages.items():
        for ch, label in (("—", "em dash"), ("–", "en dash")):
            if ch in text:
                i = text.index(ch)
                problems.append("%s: %s near %r" % (path, label, text[max(0, i - 40): i + 20]))
        for href in re.findall(r'(?:href|src)="(/[^"#?]*)', text):
            target = ROOT / href.lstrip("/")
            if href.endswith("/"):
                target = target / "index.html"
            if href != "/" and not target.exists() and href.lstrip("/") not in pages:
                problems.append("%s: broken internal link %s" % (path, href))
        if text.count("<h1") != 1:
            problems.append("%s: expected exactly one h1" % path)
    for p in PUBS:
        if me_index(p) < 0:
            problems.append("publication without Xiaomin Zhong as an author: %s" % p["doi"])
        if p["type"] == "article" and len(p["checked"]["sources"]) < 2:
            problems.append("journal article verified against fewer than two sources: %s" % p["doi"])
        if p["checked"].get("warnings"):
            problems.append("unresolved metadata warnings: %s %s" % (p["doi"], p["checked"]["warnings"]))
    if len(SELECTED) != 5:
        problems.append("expected 5 selected publications, found %d" % len(SELECTED))
    if NEWS != sorted(NEWS, key=lambda n: n["date"], reverse=True):
        problems.append("news.json is not in newest-first order")
    cname = ROOT / "CNAME"
    if HOST.endswith(".github.io") and cname.exists():
        problems.append("a CNAME file exists but site_url is a github.io address: remove one or change the other")
    return problems


def main():
    pages = {
        "index.html": build_home(),
        "publications/index.html": build_publications(),
        "projects/index.html": build_projects(),
        "cv/index.html": build_cv(),
        "news/index.html": build_news(),
        "404.html": build_404(),
    }
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(
            "  <url><loc>%s%s</loc><lastmod>%s</lastmod></url>\n" % (SITE, href, TODAY.isoformat())
            for _, href in NAV
        )
        + "</urlset>\n"
    )
    robots = (
        "User-agent: *\nAllow: /\nDisallow: /content/\nDisallow: /tools/\n\nSitemap: %s/sitemap.xml\n" % SITE
    )

    for rel, text in pages.items():
        out = ROOT / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (ROOT / "robots.txt").write_text(robots, encoding="utf-8")
    # GitHub Pages reads the custom domain from a CNAME file in the published root.
    # Pushing that file switches the live address, so it is written only once
    # site_url names a domain of our own. Read "Custom domain" in the README first.
    if not HOST.endswith(".github.io"):
        (ROOT / "CNAME").write_text(HOST + "\n", encoding="utf-8")

    problems = check(pages)
    print("Built %d pages for %s: %s" % (len(pages), SITE, ", ".join(pages)))
    print(
        "Publications: %d articles (%d first author), %d preprint(s), %d selected. News items: %d."
        % (len(ARTICLES), len(FIRST_AUTHOR), len(PREPRINTS), len(SELECTED), len(NEWS))
    )
    if problems:
        print("\nCHECKS FAILED:")
        for p in problems:
            print("  - " + p)
        sys.exit(1)
    print("Checks passed: no em or en dashes, internal links resolve, every paper verified against two sources.")


if __name__ == "__main__":
    main()
