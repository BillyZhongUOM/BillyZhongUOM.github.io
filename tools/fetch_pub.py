#!/usr/bin/env python3
"""Fetch papers by DOI from Crossref and Europe PMC, cross-check the two
records, and print (or append) entries for content/publications.json.

    python3 tools/fetch_pub.py 10.1016/j.lanepe.2026.101632
    python3 tools/fetch_pub.py --append 10.xxxx/yyyy 10.zzzz/wwww
    python3 tools/fetch_pub.py --append --strict 10.xxxx/yyyy   # unattended: stop on any warning

Why two sources: author profiles in every open database are unreliable for a
common name, so each paper is identified by DOI and its metadata is accepted
only when Crossref and Europe PMC agree on the title, journal, volume, pages
and the order of the named authors. A preprint that Europe PMC does not index
is accepted from Crossref alone and flagged.

Standard library only. After appending, review the entry by eye, set
"selected" and "links" if wanted, then run python3 build.py.
"""
import argparse
import datetime
import html
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBS = ROOT / "content" / "publications.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; static-site-build/1.0)", "Accept": "application/json"}
ME_FAMILY, ME_GIVEN = "zhong", "xiaomin"


def get_json(url, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # network errors are reported, not hidden
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"request failed: {url} ({last})")


def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z]", "", s.lower())


def clean_text(s):
    s = html.unescape(re.sub(r"<[^>]+>", "", s or ""))
    s = s.replace("​", "").replace(" ", " ")
    s = s.replace(" – ", " - ").replace(" — ", " - ")
    s = s.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip()


def clean_given(g):
    g = (g or "").replace(".", " ")
    parts = []
    for tok in g.split():
        # "CJ" -> "C J"; leaves "Ya-Ting" and ordinary names alone
        if len(tok) in (2, 3) and tok.isupper() and tok.isalpha():
            parts.extend(list(tok))
        else:
            parts.append(tok)
    return " ".join(parts)


def group_name(n):
    n = clean_text(n)
    if "opensafely" in n.lower():
        return "the OpenSAFELY Collaborative"
    return n


def date_of(msg, key):
    parts = (msg.get(key) or {}).get("date-parts", [[None]])[0]
    if not parts or parts[0] is None:
        return None
    parts = list(parts) + [1] * (3 - len(parts))
    return "%04d-%02d-%02d" % tuple(parts[:3])


def fetch(doi):
    warnings = []
    cr = get_json("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/"))["message"]
    q = urllib.parse.quote('DOI:"%s"' % doi)
    ep_hits = get_json(
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=%s&format=json&resultType=core" % q
    ).get("resultList", {}).get("result", [])
    ep = next((h for h in ep_hits if (h.get("doi") or "").lower() == doi.lower()), None)

    is_preprint = cr.get("type") == "posted-content"
    if ep is None and not is_preprint:
        warnings.append("no Europe PMC record: only one source, do not publish until a second is checked")

    cr_title = clean_text((cr.get("title") or [""])[0])
    ep_title = clean_text((ep or {}).get("title", "")).rstrip(".")
    title = ep_title or cr_title
    if ep and fold(ep_title) != fold(cr_title):
        warnings.append("title differs between sources")

    # Crossref authors, with full given names
    cr_auth = []
    for a in cr.get("author", []):
        if a.get("family"):
            cr_auth.append({"family": a["family"], "given": clean_given(a.get("given", "")), "group": False})
        else:
            cr_auth.append({"family": "", "given": "", "group": True, "name": group_name(a.get("name", ""))})

    authors = []
    if ep:
        # Europe PMC (PubMed) byline is the skeleton: it carries group authors in
        # the position the article prints them. Full names come from Crossref.
        ptr = 0
        for a in (ep.get("authorList") or {}).get("author", []):
            if a.get("collectiveName"):
                authors.append(group_name(a["collectiveName"]))
                continue
            fam, ini = fold(a.get("lastName", "")), fold(a.get("initials", ""))[:1]
            found = None
            for j in range(ptr, len(cr_auth)):
                c = cr_auth[j]
                if not c["group"] and fold(c["family"]) == fam and fold(c["given"])[:1] == ini:
                    found = j
                    break
            if found is None:
                warnings.append("author not matched in Crossref: %s" % a.get("fullName"))
                authors.append(a.get("fullName", ""))
            else:
                c = cr_auth[found]
                authors.append((c["given"] + " " + c["family"]).strip())
                ptr = found + 1
    else:
        for c in cr_auth:
            authors.append(c["name"] if c["group"] else (c["given"] + " " + c["family"]).strip())

    me = [i for i, n in enumerate(authors) if fold(n).startswith(ME_GIVEN) and fold(n).endswith(ME_FAMILY)]
    if not me:
        warnings.append("Xiaomin Zhong not found in the author list")

    ji = (ep or {}).get("journalInfo") or {}
    journal = clean_text((cr.get("container-title") or [""])[0])
    volume = cr.get("volume") or ji.get("volume")
    issue = cr.get("issue") or ji.get("issue")
    pages = cr.get("page") or cr.get("article-number") or (ep or {}).get("pageInfo")
    if ep:
        if ji.get("volume") and cr.get("volume") and str(ji["volume"]) != str(cr["volume"]):
            warnings.append("volume differs between sources")
        ep_pages = (ep.get("pageInfo") or "").strip()
        if ep_pages and pages and ep_pages != str(pages):
            warnings.append("pages differ: Crossref %s, Europe PMC %s" % (pages, ep_pages))

    online = date_of(cr, "published-online") or date_of(cr, "created")
    year = int((ep or {}).get("pubYear") or (date_of(cr, "issued") or online or "0")[:4])

    entry = {
        "doi": doi,
        "type": "preprint" if is_preprint else "article",
        "title": title,
        "authors": authors,
        "journal": journal or ("SSRN" if "ssrn" in doi.lower() else ""),
        "year": year,
        "volume": str(volume) if volume else None,
        "issue": str(issue) if issue else None,
        "pages": str(pages) if pages else None,
        "online": online,
        "pmid": (ep or {}).get("pmid"),
        "pmcid": (ep or {}).get("pmcid"),
        "selected": False,
        "links": [],
        "checked": {
            "sources": ["Crossref"] + (["Europe PMC"] if ep else []),
            "date": datetime.date.today().isoformat(),
            "warnings": warnings,
        },
    }
    return entry


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("dois", nargs="+")
    ap.add_argument("--append", action="store_true", help="append new entries to content/publications.json")
    ap.add_argument("--strict", action="store_true", help="write nothing and exit 1 if any entry has a warning")
    args = ap.parse_args()

    existing = json.loads(PUBS.read_text(encoding="utf-8")) if PUBS.exists() else []
    known = {p["doi"].lower() for p in existing}
    out = []
    for doi in args.dois:
        doi = doi.strip().replace("https://doi.org/", "")
        if doi.lower() in known:
            print("already listed, skipped:", doi, file=sys.stderr)
            continue
        try:
            entry = fetch(doi)
        except RuntimeError as e:
            sys.exit("Stopped: could not look up %s (%s). Nothing was written." % (doi, e))
        out.append(entry)
        tag = "CHECK" if entry["checked"]["warnings"] else "ok"
        print("[%s] %s | %s (%s)" % (tag, doi, entry["title"][:70], entry["year"]), file=sys.stderr)
        for w in entry["checked"]["warnings"]:
            print("      warning:", w, file=sys.stderr)
        time.sleep(0.2)

    if args.strict and any(e["checked"]["warnings"] for e in out):
        sys.exit("Stopped: at least one entry has warnings, so nothing was written. Review it by hand.")
    if args.strict and not out:
        sys.exit("Stopped: nothing new to add (already listed, or no DOI given).")

    if args.append:
        merged = existing + out
        merged.sort(key=lambda p: (p.get("online") or "%s-12-31" % p["year"]), reverse=True)
        PUBS.parent.mkdir(parents=True, exist_ok=True)
        PUBS.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("wrote %s (%d entries)" % (PUBS, len(merged)), file=sys.stderr)
    else:
        print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
