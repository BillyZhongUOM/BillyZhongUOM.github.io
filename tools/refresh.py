#!/usr/bin/env python3
"""Refresh what the site takes from outside: citation metrics and newly listed papers.

    python3 tools/refresh.py              # update content/metrics.json, report new papers
    python3 tools/refresh.py --dry-run    # look, change nothing
    python3 tools/refresh.py --out DIR    # also write commit_message.txt and new_papers.md in DIR
    python3 tools/refresh.py --ignore DOI --reason "preprint of ..."

Citation metrics come from the public Google Scholar profile page, one request per
run. Google's robots.txt allows profile pages. If Google declines the request or
asks for a human check, nothing changes and the next run tries again: this script
never tries to get round that. Google refuses GitHub's servers (HTTP 403, seen on
19 November 2026), so this half runs on Billy's own machine, weekly, through
tools/publish_refresh.sh.

The numbers are rewritten when they change, or once the recorded date is a week
old, so running more often than weekly does not mean a commit every time.

New papers are looked for on the ORCID record and in Europe PMC. They are only
reported, never published by this script: a person adds each one with
tools/fetch_pub.py, which checks it against two sources. This half runs every day
on GitHub (.github/workflows/refresh.yml, with --skip-metrics).

Standard library only.
"""
import argparse
import datetime
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONTENT = ROOT / "content"
sys.path.insert(0, str(HERE))
import fetch_pub  # noqa: E402  (same folder)

METRICS = CONTENT / "metrics.json"
PUBS = CONTENT / "publications.json"
IGNORED = CONTENT / "ignored_dois.json"
PROFILE = json.loads((CONTENT / "profile.json").read_text(encoding="utf-8"))

BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)
KEYS = ("citations", "h_index", "i10_index")
CONFIRM_AFTER_DAYS = 7
NOT_A_PAPER = re.compile(r"^\s*(author\s+)?(correction|corrigendum|erratum|retraction|expression of concern)\b", re.I)


class Unavailable(Exception):
    """The source could not be read this time. Never a reason to guess."""


def today():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Europe/London")).date()
    except Exception:
        return datetime.datetime.now(datetime.timezone.utc).date()


def fold(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


# ---------- citation metrics ----------

def fetch_scholar(profile_url, expected_name):
    url = profile_url + ("&" if "?" in profile_url else "?") + "hl=en"
    req = urllib.request.Request(url, headers={
        "User-Agent": BROWSER_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-GB,en;q=0.9",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            final_url = r.geturl()
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise Unavailable("Google Scholar answered HTTP %s" % e.code)
    except Exception as e:
        raise Unavailable("Google Scholar could not be reached (%s)" % e)

    if "scholar.google." not in final_url:
        raise Unavailable("redirected away from Google Scholar to %s" % urllib.parse.urlparse(final_url).netloc)
    if "gsc_rsb_st" not in body:
        if "unusual traffic" in body or "captcha" in body.lower() or "/sorry/" in final_url:
            raise Unavailable("Google asked for a human check; not attempted")
        raise Unavailable("the profile page did not contain the metrics table")

    name = re.search(r'id="gsc_prf_in"[^>]*>([^<]+)<', body)
    if not name or fold(name.group(1)) != fold(expected_name):
        raise Unavailable("the page is not the expected profile (name found: %r)" % (name.group(1) if name else None))

    cells = re.findall(r'<td class="gsc_rsb_std">(\d+)</td>', body)
    if len(cells) < 6:
        raise Unavailable("the metrics table had %d cells, expected 6" % len(cells))
    # The table rows are citations, h-index, i10-index; columns are "All" and "Since <year>".
    return {"citations": int(cells[0]), "h_index": int(cells[2]), "i10_index": int(cells[4])}


def implausible(new, old):
    """A reason to distrust the fetched numbers, or None."""
    if not (new["citations"] >= new["h_index"] >= 0 and new["h_index"] >= 0 and new["i10_index"] >= 0):
        return "numbers are not internally consistent: %s" % new
    if new["i10_index"] > new["citations"] // 10:
        return "i10-index %d is impossible with %d citations" % (new["i10_index"], new["citations"])
    if new["citations"] < 0.8 * old["citations"]:
        return "citations fell from %d to %d" % (old["citations"], new["citations"])
    if new["citations"] > 1.6 * old["citations"] + 50:
        return "citations jumped from %d to %d" % (old["citations"], new["citations"])
    if abs(new["h_index"] - old["h_index"]) > 3:
        return "h-index moved from %d to %d" % (old["h_index"], new["h_index"])
    return None


def refresh_metrics(dry_run):
    old = json.loads(METRICS.read_text(encoding="utf-8"))
    try:
        new = fetch_scholar(old["source_url"], PROFILE["name"])
    except Unavailable as e:
        return {"status": "unavailable", "detail": str(e), "shown": old}
    problem = implausible(new, old)
    if problem:
        return {"status": "rejected", "detail": problem, "shown": old}

    changed = any(new[k] != old[k] for k in KEYS)
    age = (today() - datetime.date.fromisoformat(old["date"])).days
    if not changed and age < CONFIRM_AFTER_DAYS:
        return {"status": "unchanged", "detail": "same numbers, recorded %d day(s) ago" % age, "shown": old}

    updated = dict(old)
    updated.update(new)
    updated["date"] = today().isoformat()
    if not dry_run:
        METRICS.write_text(json.dumps(updated, indent=2) + "\n", encoding="utf-8")
    if changed:
        message = "Refresh citation metrics: %d to %d citations, h-index %d" % (
            old["citations"], new["citations"], new["h_index"])
    else:
        message = "Confirm citation metrics: %d citations, h-index %d, unchanged" % (
            new["citations"], new["h_index"])
    return {"status": "updated" if changed else "confirmed", "detail": message, "shown": updated, "message": message}


# ---------- new papers ----------

def known_dois():
    known = set()
    for p in json.loads(PUBS.read_text(encoding="utf-8")):
        known.add(p["doi"].lower())
        known.update(v.lower() for v in p.get("versions", []))
    if IGNORED.exists():
        known.update(d.lower() for d in json.loads(IGNORED.read_text(encoding="utf-8")))
    return known


def orcid_id():
    for url in PROFILE["same_as"]:
        if "orcid.org/" in url:
            return url.rstrip("/").rsplit("/", 1)[-1]
    raise SystemExit("No ORCID iD in content/profile.json same_as")


def listed_elsewhere():
    """DOIs attached to the ORCID iD, from Europe PMC and from the ORCID record itself."""
    orcid = orcid_id()
    found, errors = {}, []

    try:
        q = urllib.parse.quote('AUTHORID:"%s"' % orcid)
        data = fetch_pub.get_json(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=%s&format=json&resultType=lite&pageSize=200" % q
        )
        for r in (data.get("resultList") or {}).get("result", []):
            doi = (r.get("doi") or "").lower()
            if doi:
                found.setdefault(doi, {"title": r.get("title", ""), "year": r.get("pubYear"), "where": "Europe PMC"})
    except Exception as e:
        errors.append("Europe PMC: %s" % e)

    try:
        data = fetch_pub.get_json("https://pub.orcid.org/v3.0/%s/works" % orcid)
        for group in data.get("group", []):
            summary = (group.get("work-summary") or [{}])[0]
            title = ((summary.get("title") or {}).get("title") or {}).get("value", "")
            year = ((summary.get("publication-date") or {}).get("year") or {}).get("value")
            for ext in (group.get("external-ids") or {}).get("external-id", []):
                if ext.get("external-id-type") == "doi" and ext.get("external-id-value"):
                    doi = ext["external-id-value"].lower()
                    if doi in found:
                        found[doi]["where"] = "Europe PMC and ORCID"
                    else:
                        found[doi] = {"title": title, "year": year, "where": "ORCID"}
    except Exception as e:
        errors.append("ORCID: %s" % e)

    return found, errors


def new_papers():
    found, errors = listed_elsewhere()
    known = known_dois()
    candidates, skipped = [], []
    for doi, info in sorted(found.items()):
        if doi in known:
            continue
        title = fetch_pub.clean_text(info.get("title") or "").rstrip(".")
        if NOT_A_PAPER.match(title):
            skipped.append((doi, title))
            continue
        candidates.append({"doi": doi, "title": title, "year": info.get("year"), "where": info["where"]})
    return candidates, skipped, errors


def issue_body(candidates):
    lines = [
        "The daily refresh found work attached to your ORCID iD that is not on the site.",
        "",
        "| Title | Year | Listed in | DOI |",
        "|---|---|---|---|",
    ]
    for c in candidates:
        lines.append("| %s | %s | %s | [%s](https://doi.org/%s) |" % (
            c["title"].replace("|", "/") or "(no title given)", c["year"] or "", c["where"], c["doi"], c["doi"]))
    lines += [
        "",
        "Nothing has been published. To act on one, open Actions, choose \"Refresh site data\", "
        "click \"Run workflow\" and paste its DOI:",
        "",
        "- into **add_doi** to put it on the site. The entry is checked against Crossref and Europe PMC first, "
        "and the run stops without publishing if the two disagree.",
        "- into **ignore_doi** to dismiss it, for example an earlier version of a paper already listed, "
        "a correction notice, or something that is not yours.",
        "",
        "This issue is rewritten each day while anything is waiting and can be closed once the list is dealt with.",
    ]
    return "\n".join(lines) + "\n"


def ignore(doi, reason):
    data = json.loads(IGNORED.read_text(encoding="utf-8")) if IGNORED.exists() else {}
    doi = doi.strip().lower().replace("https://doi.org/", "")
    data[doi] = reason or "dismissed on %s" % today().isoformat()
    IGNORED.write_text(json.dumps(dict(sorted(data.items())), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Ignoring %s (%s)" % (doi, data[doi]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and report, write nothing")
    ap.add_argument("--out", help="directory for commit_message.txt and new_papers.md")
    ap.add_argument("--skip-metrics", action="store_true", help="do not contact Google Scholar")
    ap.add_argument("--skip-papers", action="store_true", help="do not look for new papers")
    ap.add_argument("--ignore", metavar="DOI", help="stop reporting this DOI as a new paper")
    ap.add_argument("--reason", default="", help="why the DOI is ignored")
    args = ap.parse_args()

    if args.ignore:
        ignore(args.ignore, args.reason)
        return

    metrics = {}
    if args.skip_metrics:
        print("Citation metrics: not checked in this run.")
    else:
        metrics = refresh_metrics(args.dry_run)
        shown = metrics["shown"]
        print("Citation metrics: %s. %s" % (metrics["status"], metrics["detail"]))
        label = "would show" if args.dry_run and metrics.get("message") else "on the site"
        print("  %s: %d citations, h-index %d, i10-index %d, dated %s" % (
            label, shown["citations"], shown["h_index"], shown["i10_index"], shown["date"]))

    candidates, skipped, errors = ([], [], []) if args.skip_papers else new_papers()
    for e in errors:
        print("New papers: could not read %s" % e)
    for doi, title in skipped:
        print("New papers: skipped a notice, not a paper: %s (%s)" % (title[:70], doi))
    if args.skip_papers:
        print("New papers: not checked in this run.")
    elif candidates:
        print("New papers: %d to review" % len(candidates))
        for c in candidates:
            print("  - %s | %s | %s" % (c["doi"], c["year"], c["title"][:80]))
    else:
        print("New papers: none")

    if args.out and not args.dry_run:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        if metrics.get("message"):
            with open(out / "commit_message.txt", "a", encoding="utf-8") as f:
                f.write(metrics["message"] + "\n")
        if candidates:
            (out / "new_papers.md").write_text(issue_body(candidates), encoding="utf-8")


if __name__ == "__main__":
    main()
