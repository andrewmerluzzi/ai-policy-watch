"""
Claude classification step for the Maryland and Virginia AI policy tracker.

Patterns adapted from Tal Roded's NYC pipeline (TalR24/nycur-data-website):
  * structured output with a JSON schema, so every answer has the same fields
  * fixed instructions in a cached block first, per-item text last (prompt caching)
  * one function builds the request params, reused for sync calls and batches
  * a quote check: the model must quote the AI-relevant passage, and the quote
    has to appear in the source text or the item is sent to review
  * a canary call before a paid run, so a bad schema or key costs one request

The keyword filter in pg_tracker.py stays as a cheap, high-recall net. This
step decides which of those candidates are really about AI and assigns topics.

Run:
    pip install anthropic
    export ANTHROPIC_API_KEY=...
    python classify.py --canary              # one test call
    python classify.py                       # classify tracker.json in place
"""

import argparse
import json
import re
import sys
import time

import anthropic

import store

MODEL = "claude-haiku-5-5"   # cheap and fast; switch to claude-sonnet-5-5 if the gold set says so
TEXT_CAP = 12000

TOPICS = [
    "Children and youth safety",
    "Government use of AI",
    "Policing and surveillance",
    "Health and human services",
    "Workforce and economic development",
    "Education",
    "Data privacy and security",
    "Energy, land use and data centers",
    "Elections and information integrity",
    "Other",
]

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["about_ai", "relevance", "topics", "one_line", "quote", "engagement"],
    "properties": {
        "about_ai": {"type": "boolean"},
        "relevance": {"type": "string", "enum": ["central", "partial", "incidental", "none"]},
        "topics": {"type": "array", "items": {"type": "string", "enum": TOPICS}},
        "one_line": {"type": "string"},
        "quote": {"type": "string"},
        "engagement": {"type": "string", "enum": ["public_hearing", "comment_period", "briefing", "none"]},
    },
}

FIXED = """You review state and local government records from Maryland and Virginia for a team that tracks
artificial intelligence policy and looks for chances to advise officials.

Decide whether the record is about artificial intelligence or automated decision systems. Count: AI, machine
learning, algorithms that make or support decisions about people, facial recognition and other biometric
identification, automated surveillance analytics, generative AI and chatbots, deepfakes, and data centers built
for AI. Do not count ordinary IT purchases, websites, broadband, plain CCTV or speed cameras with no analytics,
or general cybersecurity, unless the text ties them to AI or automated decisions.

Fields:
- about_ai: true only if the record itself is about the subjects above.
- relevance: "central" if AI is the main subject, "partial" if it is one of several subjects, "incidental" if it
  is mentioned in passing, "none" otherwise.
- topics: every topic that applies, from the allowed list. Use "Other" only if none fit.
- one_line: one plain sentence, under 30 words, saying what the record does. No dashes.
- quote: the shortest verbatim passage (5 to 40 words) from the record that shows the AI connection. Copy it
  exactly. Empty string if about_ai is false.
- engagement: "public_hearing" if the record schedules or is a public hearing, "comment_period" if it invites
  written comment, "briefing" if it is a briefing or work session open to the public, otherwise "none".

The record follows."""


def cached_content(fixed, variable, ttl=None):
    cc = {"type": "ephemeral"}
    if ttl:
        cc["ttl"] = ttl
    return [{"type": "text", "text": fixed, "cache_control": cc},
            {"type": "text", "text": variable}]


def record_text(item):
    parts = [
        "Jurisdiction: %s" % (item.get("jurisdiction") or "unknown"),
        "Record type: %s" % item.get("type"),
        "Number: %s" % (item.get("number") or "none"),
        "Body: %s" % (item.get("body") or "unknown"),
        "Title: %s" % (item.get("title") or ""),
        "Text: %s" % (item.get("full_text") or item.get("summary") or ""),
    ]
    return "\n".join(parts)[:TEXT_CAP]


def params_for(item, ttl=None):
    return {
        "model": MODEL,
        "max_tokens": 800,
        "messages": [{"role": "user", "content": cached_content(FIXED, record_text(item), ttl)}],
        "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}},
    }


def norm(t):
    return re.sub(r"\s+", " ", t or "").strip().lower()


def finish(item, msg):
    text = next((b.text for b in msg.content if b.type == "text"), "")
    out = json.loads(text)
    review = []
    if out["about_ai"] and norm(out["quote"]) not in norm(record_text(item)):
        review.append("quote not found in source text")
    if out["relevance"] in ("partial", "incidental"):
        review.append("partial or incidental relevance")
    item["ai"] = out
    item["needs_review"] = review
    if out["about_ai"] and out["topics"]:
        item["topics"] = [t for t in out["topics"] if t != "Other"] or item.get("topics", [])
    if out["one_line"]:
        item["one_line"] = out["one_line"]
    if out["engagement"] != "none":
        item["engage"] = True
    return item


class Throttled(Exception):
    """The API kept refusing with 429 after every retry."""


def classify(client, item):
    for attempt in range(3):
        try:
            msg = client.messages.create(**params_for(item))
            return finish(item, msg), msg
        except anthropic.RateLimitError as e:
            if attempt == 2:
                raise Throttled() from e
            wait = int((e.response.headers.get("retry-after") or 0)) if e.response is not None else 0
            time.sleep(max(wait, 30 * (attempt + 1)))
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
            raise                                    # a bad key fails every record: stop the run, flag nothing
        except (json.JSONDecodeError, KeyError) as e:
            if attempt == 2:
                item["needs_review"] = ["classification failed: %s" % e]
                return item, None
        except Exception as e:  # noqa: BLE001
            if attempt == 2:
                item["needs_review"] = ["classification failed: %s" % e]
                return item, None
            time.sleep(2 ** attempt)
    return item, None


def canary(client):
    sample = {"type": "Resolution", "number": "CR-0-2026", "body": "County Council",
              "title": "Establishing an Artificial Intelligence Task Force",
              "summary": "A RESOLUTION establishing an Artificial Intelligence Task Force to study the use of "
                         "artificial intelligence in county services and workforce development."}
    item, msg = classify(client, sample)
    print(json.dumps(item.get("ai"), indent=2))
    ok = bool(item.get("ai", {}).get("about_ai"))
    print("canary ok" if ok else "CANARY FAILED")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="tracker.json")
    ap.add_argument("--out", default=None)
    ap.add_argument("--canary", action="store_true")
    ap.add_argument("--all", action="store_true", help="reclassify items that already have a result")
    args = ap.parse_args()

    store.load_env()                            # ANTHROPIC_API_KEY may be in .env
    client = anthropic.Anthropic()
    if args.canary:
        return canary(client)

    with open(args.inp) as f:
        data = json.load(f)

    items = data["items"]
    kept, dropped, calls, cache_reads, done = [], 0, 0, 0, 0
    todo = sum(1 for i in items if not i.get("ai") and not i.get("source", "").endswith("(manual entry)"))

    def save(upto):
        """Write what is checked so far; records not reached yet stay as they were."""
        data["items"] = kept + items[upto:]
        with open(args.out or args.inp, "w") as f:
            json.dump(data, f, indent=2)

    stopped = False
    for n, item in enumerate(items):
        if item.get("source", "").endswith("(manual entry)") or (item.get("ai") and not args.all):
            kept.append(item)
            continue
        try:
            item, msg = classify(client, item)
        except (Throttled, anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            why = "is rate limited" if isinstance(e, Throttled) else "was rejected (%s)" % type(e).__name__
            print("Stopped: the API key %s. %d of %d checked and saved; run again to continue."
                  % (why, done, todo), file=sys.stderr)
            save(n)
            stopped = True
            break
        done += 1
        if msg is not None:
            calls += 1
            cache_reads += getattr(msg.usage, "cache_read_input_tokens", 0) or 0
        ai = item.get("ai")
        if ai and not ai["about_ai"] and not item.get("needs_review"):
            dropped += 1
        else:
            kept.append(item)
        if done % 25 == 0:
            save(n + 1)
            print("  %d of %d checked, %d dropped as not AI" % (done, todo, dropped), file=sys.stderr)

    if not stopped:
        save(len(items))
    print("%d calls, %d cache-read tokens, %d dropped as not AI, %d kept, %d need review"
          % (calls, cache_reads, dropped, len(data["items"]), sum(1 for i in data["items"] if i.get("needs_review"))),
          file=sys.stderr)
    if calls > 1 and cache_reads == 0:
        print("note: no cache reads. The fixed prompt may be below the minimum cacheable length.", file=sys.stderr)
    return 2 if stopped else 0


if __name__ == "__main__":
    raise SystemExit(main())
