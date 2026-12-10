"""
Weekly digest and health check for the AI policy tracker.

The digest is an outreach list first: meetings and response deadlines in the
next three weeks, most important first within each day, then what is new.

    python digest.py                  # write digest.md and digest.html for the last 7 days
    python digest.py --send           # also email it, if SMTP settings are present
    python digest.py --health         # exit 1 if any source failed or went stale

The weekly workflow posts digest.md as a GitHub issue, so everyone watching
the repository gets it by email with no mail setup. To send a real email as
well, set these repository secrets:
    SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASSWORD,
    DIGEST_FROM (defaults to SMTP_USER), DIGEST_TO (comma-separated)
A Gmail account with an app password works.
"""

import argparse
import html
import os
import smtplib
import sys
from datetime import date, datetime, timedelta
from email.message import EmailMessage

import store
from topics import LEVELS, level_of

STALE_DAYS = 2


def upcoming(items, days=21):
    today, end = date.today().isoformat(), (date.today() + timedelta(days=days)).isoformat()
    out = []
    for i in items:
        if level_of(i) <= 1:
            continue
        if i.get("type") == "Hearing or briefing" and today <= (i.get("date") or "") <= end:
            out.append((i["date"], "Meeting", i))
        nxt = i.get("next") or {}
        if i.get("type") in ("Solicitation", "Contract award") and today <= (nxt.get("date") or "") <= end:
            out.append((nxt["date"], nxt.get("action") or "Responses due", i))
        if i.get("comment_deadline") and today <= i["comment_deadline"] <= end:
            out.append((i["comment_deadline"], "Comment deadline", i))
        for m in i.get("meetings") or []:
            if today <= m["date"] <= end:
                out.append((m["date"], "On the agenda: %s" % (m.get("body") or "meeting"), i))
    return sorted(out, key=lambda x: (x[0], -level_of(x[2])))


def health(data):
    problems = []
    cutoff = (datetime.now() - timedelta(days=STALE_DAYS)).isoformat(timespec="minutes")
    for key, s in sorted(data.get("sources", {}).items()):
        if s.get("status") == "error":
            problems.append("%s failed on its last run: %s" % (s.get("label", key), s.get("error", "unknown error")))
        elif (s.get("last_success") or "") < cutoff and key != "manual":
            problems.append("%s has not updated since %s" % (s.get("label", key), s.get("last_success") or "never"))
    return problems


def fmt(d):
    return datetime.fromisoformat(d).strftime("%a %b %-d")


def line(i):
    num = "%s: " % i["number"] if i.get("number") else ""
    return "%s%s" % (num, i.get("title") or "")


def days_left(d):
    n = (date.fromisoformat(d) - date.today()).days
    return "today" if n == 0 else "tomorrow" if n == 1 else "in %d days" % n


def build(data, since):
    items = data["items"]
    new = sorted([i for i in items if (i.get("first_seen") or "") > since and not i.get("example")],
                 key=lambda i: i.get("date") or "", reverse=True)
    soon = upcoming(items)
    review = [i for i in items if i.get("needs_review")]
    problems = health(data)
    period = "%s to %s" % (fmt(since), fmt(date.today().isoformat()))

    md = ["# AI Policy Watch: week of %s" % fmt(date.today().isoformat()), ""]
    if problems:
        md += ["**Data problems:** " + " ".join(problems), ""]
    md += ["## Next three weeks (%d)" % len(soon)]
    md += ["- **%s** (%s) · %s · %s · %s · %s%s" % (fmt(d), days_left(d), kind, LEVELS[level_of(i)], i.get("jurisdiction", ""), line(i),
                                                  " ([link](%s))" % i["url"] if i.get("url") else "") for d, kind, i in soon] or ["Nothing scheduled."]
    md += ["", "## New since %s (%d)" % (fmt(since), len(new))]
    md += ["- %s · %s · %s%s" % (i.get("jurisdiction", ""), i.get("type", ""), line(i), " ([link](%s))" % i["url"] if i.get("url") else "") for i in new[:40]] or ["No new items."]
    if len(new) > 40:
        md.append("- and %d more in the dashboard" % (len(new) - 40))
    md += ["", "## Waiting for review: %d" % len(review), "",
           "_%d items tracked in total. Period: %s._" % (len(items), period)]

    def li(rows):
        return "".join("<li>%s</li>" % r for r in rows) or "<li>None.</li>"
    h = ["<div style='font-family:Arial,sans-serif;font-size:14px;line-height:1.5;color:#131b2e;max-width:640px'>",
         "<h2 style='font-family:Georgia,serif'>AI Policy Watch: week of %s</h2>" % fmt(date.today().isoformat())]
    if problems:
        h.append("<p style='background:#fdf0e1;padding:8px 12px;border-radius:6px'><b>Data problems:</b> %s</p>" % html.escape(" ".join(problems)))
    h.append("<h3>Next three weeks (%d)</h3><ul>%s</ul>" % (len(soon), li(
        "<b>%s</b> (%s) · %s · %s · %s · %s" % (fmt(d), days_left(d), html.escape(k), LEVELS[level_of(i)], html.escape(i.get("jurisdiction", "")), _link(i))
        for d, k, i in soon)))
    h.append("<h3>New since %s (%d)</h3><ul>%s</ul>" % (fmt(since), len(new), li(
        "%s · %s · %s" % (html.escape(i.get("jurisdiction", "")), html.escape(i.get("type", "")), _link(i)) for i in new[:40])))
    h.append("<p><b>Waiting for review:</b> %d. %d items tracked in total.</p></div>" % (len(review), len(items)))
    return "\n".join(md), "".join(h), len(new), len(soon)


def _link(i):
    t = html.escape(line(i))
    return "<a href='%s'>%s</a>" % (html.escape(i["url"]), t) if i.get("url") else t


def send(subject, text, body_html):
    host = os.environ.get("SMTP_HOST")
    to = [a.strip() for a in os.environ.get("DIGEST_TO", "").split(",") if a.strip()]
    if not host or not to:
        print("No SMTP_HOST or DIGEST_TO; skipping email.", file=sys.stderr)
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.environ.get("DIGEST_FROM") or os.environ["SMTP_USER"], ", ".join(to)
    msg.set_content(text)
    msg.add_alternative(body_html, subtype="html")
    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", 587)), timeout=30) as s:
        s.starttls()
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        s.send_message(msg)
    print("Emailed digest to %d recipient(s)." % len(to), file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--health", action="store_true")
    args = ap.parse_args()
    data = store.load()
    if args.health:
        problems = health(data)
        for p in problems:
            print(p)
        return 1 if problems else 0
    since = (date.today() - timedelta(days=args.days)).isoformat()
    md, body_html, n_new, n_soon = build(data, since)
    with open("digest.md", "w") as f:
        f.write(md)
    with open("digest.html", "w") as f:
        f.write(body_html)
    subject = "AI Policy Watch: %d new, %d dates in the next three weeks" % (n_new, n_soon)
    with open("digest_subject.txt", "w") as f:
        f.write(subject)
    print(subject, file=sys.stderr)
    if args.send:
        send(subject, md, body_html)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
