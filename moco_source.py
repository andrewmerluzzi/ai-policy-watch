"""
Montgomery County, MD council legislation from the county's own system (LIMS):
https://apps.montgomerycountymd.gov/ccllims/

The county's open Legistar API stopped in Feb 2023, so this reads the public
LIMS pages instead. Every bill and resolution has a numbered detail page:
    BillDetailsPage.aspx?RecordId=N         (bills; about 50 a year)
    ResolutionDetailsPage.aspx?RecordId=N   (resolutions; a separate, larger series)
The script walks forward from the last record it saw, keeps the AI-related
ones (same keyword rules as the other sources) and merges them into tracker.json.

Run:
    python moco_source.py                 # new records since the last run
    python moco_source.py --since 2023    # first run: start from that year's records

No key needed. It waits about a second between pages.
"""

import argparse
import html
import re
import sys
import time
from datetime import datetime

import requests

import store
from pg_tracker import is_relevant, tag_topics

BASE = "https://apps.montgomerycountymd.gov/ccllims/"
CURSOR = "mocolims"
LABEL = "Montgomery County, MD council (county LIMS)"
PAUSE = 1.0
MISSES = 15            # stop after this many empty record numbers in a row
# first record numbers of each year, measured Nov 2026 (bills, resolutions)
START = {2021: (2690, 11050), 2022: (2740, 11400), 2023: (2785, 11700), 2024: (2820, 12080),
         2025: (2855, 12380), 2026: (2885, 12680)}
HEADERS = {"User-Agent": "ai-policy-watch research tracker (public records)"}


def page_text(kind, rid):
    url = "%s%sDetailsPage.aspx?RecordId=%d" % (BASE, kind, rid)
    for attempt in range(4):
        try:
            r = requests.get(url, headers=HEADERS, timeout=60)
        except (requests.ConnectionError, requests.Timeout):
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code in (429, 502, 503, 504):
            time.sleep(10 * (attempt + 1))
            continue
        r.raise_for_status()
        time.sleep(PAUSE)
        s = re.sub(r"(?s)<(script|style).*?</\1>", " ", r.text)
        return url, html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()
    raise requests.ConnectionError("no answer from %s" % url)


def field(t, name, nxt):
    m = re.search(re.escape(name) + r":\s*(.*?)\s*(?:" + nxt + r"):", t)
    return m.group(1).strip() if m and m.group(1).strip() else None


def us_date(d):
    try:
        return datetime.strptime(d, "%m-%d-%Y").date().isoformat()
    except (TypeError, ValueError):
        return None


def parse(kind, rid, url, t):
    """None when the record number is empty or not this kind."""
    word = "Bill" if kind == "Bill" else "Resolution"
    if kind == "Bill":
        m = re.search(r"((?:Expedited )?Bill\s+[\d-]+)\s+-\s+(.*?)\s+Bill Summary", t)
    else:   # "Resolution 20-1267 Resolution <title> Adopted: ..."
        m = re.search(r"Resolution Details (Resolution\s+\d+-\d+)\s+Resolution\s+(.*?)\s+(?:[A-Z][a-z]+(?: [A-Za-z]+)?:\s|#:)", t)
    if not m:
        return None
    number, title = m.group(1), m.group(2)
    if re.search(r"\btitle for test\b", title, re.I):
        return None
    sponsors = field(t, "Sponsor(s)", "Co-Sponsor\\(s\\)")
    cos = field(t, "Co-Sponsor(s)", "Committee Assignment|Lead Attorney/Analyst")
    status = field(t, "Status", "Expiration|Sunset|Sponsor")
    latest = field(t, "Latest Action", "Effective|Status")
    vote = re.search(r"FINAL VOTE:\s*(\d+ Yeas - \d+ Nays)", t)
    history = []
    for dtype, d in re.findall(r"Document Type\s+(.*?)\s+(?:Action|Upload) Date\s+(\d\d-\d\d-\d{4})", t):
        history.append({"date": us_date(d), "action": dtype.replace(" Staff Report", ""), "body": "County Council",
                        "result": None})
    history = sorted([h for h in history if h["date"]], key=lambda h: h["date"])
    if vote and history:
        history[-1]["tally"] = vote.group(1).replace(" Yeas - ", " yes, ").replace(" Nays", " no")
    lead = [s.strip() for s in (sponsors or "").split(",") if s.strip()]
    return {
        "id": "moco-%s-%d" % (kind.lower(), rid),
        "place": "moco", "jurisdiction": "Montgomery County, MD", "level": "County",
        "type": word, "number": number, "title": title,
        "summary": None, "status": status or latest or (history[-1]["action"] if history else None),
        "date": history[0]["date"] if history else None,
        "latest_action_date": history[-1]["date"] if history else None,
        "sponsor": ", ".join(lead) or None,
        "sponsors": [{"name": s, "primary": True} for s in lead]
                    + [{"name": s.strip(), "primary": False} for s in (cos or "").split(",") if s.strip()],
        "committee": field(t, "Committee Assignment", "Lead Attorney/Analyst"),
        "history": history, "meetings": [], "topics": tag_topics(title),
        "enacted": bool(re.search(r"enact|adopt", status or "", re.I)),
        "url": url, "source": "Montgomery County LIMS",
    }


def newest(kind):
    """Highest record number on the county's list page for this kind."""
    r = requests.get(BASE + "RecordSearchPage.aspx?TopSearch=1&SearchType=%d&RecordsPerPage=100" % (1 if kind == "Bill" else 2),
                     headers=HEADERS, timeout=60)
    r.raise_for_status()
    ids = [int(x) for x in re.findall(r"%sDetailsPage\.aspx\?RecordId=(\d+)" % kind, r.text)]
    return max(ids) if ids else 0


def walk(kind, start, seen_max):
    """Read every record number from start to the newest one listed (numbers have gaps),
    then MISSES more in case the list page lags behind."""
    top = newest(kind)
    found, rid, miss, last = [], start, 0, start - 1
    while rid <= top or miss < MISSES:
        url, t = page_text(kind, rid)
        rec = parse(kind, rid, url, t)
        if rec:
            miss, last = 0, rid
            if is_relevant(rec["title"]):
                found.append(rec)
        else:
            miss += 1
        if rid % 25 == 0:
            print("  %s %d, %d AI-related so far" % (kind.lower(), rid, len(found)), file=sys.stderr)
        rid += 1
    return found, max(last, seen_max)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", type=int, help="first run: start at this year's records (2021-2026)")
    ap.add_argument("--out", default=store.OUT)
    args = ap.parse_args()
    data, st = store.load(args.out), store.read_state()
    cur = st["cursors"].get(CURSOR) or {}
    if args.since or not cur:
        b0, r0 = START.get(args.since or 2023, START[2023])
        cur = {"bill": b0 - 1, "resolution": r0 - 1}
    items = []
    try:
        for kind, k in (("Bill", "bill"), ("Resolution", "resolution")):
            got, cur[k] = walk(kind, cur[k] + 1, cur[k])
            items += got
            print("[moco] %ss read to record %d: %d AI-related" % (k, cur[k], len(got)), file=sys.stderr)
    except Exception as e:  # noqa: BLE001  keep what was read; the cursor does not move
        store.merge(data, items)
        store.record_source(data, CURSOR, LABEL, False, error=e)
        store.save(data, args.out)
        print("[moco] FAILED: %s" % e, file=sys.stderr)
        return 1
    new_ids = store.merge(data, items)
    store.record_source(data, CURSOR, LABEL, True,
                        count=sum(1 for i in data["items"] if i.get("source") == "Montgomery County LIMS"))
    st["cursors"][CURSOR] = cur
    store.save(data, args.out)
    store.write_state(st)
    print("[moco] merged %d records (%d new)" % (len(items), len(new_ids)), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
