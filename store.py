"""
Shared helpers for reading and writing tracker.json and state.json.

tracker.json holds every item plus a "sources" record per source, so the
dashboard and the health check can show when each source last worked.
state.json holds one cursor per source, so one source failing never skips
data for another.
"""

import json
import os
from datetime import date, datetime

OUT = "tracker.json"
STATE = "state.json"
ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")


def load_env(path=ENV_FILE):
    """Read API keys and other settings from .env (NAME=value lines), if it
    exists. Variables already set in the environment win."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("export "):
                line = line[7:]
            name, sep, value = line.partition("=")
            if sep and not name.startswith("#"):
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


load_env()      # runs on import, before the other scripts read their keys

# Fields added by people or by Claude that a fresh fetch must not overwrite.
KEEP_ON_REFRESH = ("ai", "one_line", "needs_review", "reviewed", "analyst_note")


def now():
    return datetime.now().isoformat(timespec="minutes")


def load(path=OUT):
    if os.path.exists(path):
        with open(path) as f:
            data = json.load(f)
    else:
        data = {}
    data.setdefault("items", [])
    data.setdefault("people", [])
    data.setdefault("sources", {})
    data.setdefault("places", [])
    return data


def save(data, path=OUT):
    data["generated"] = now()
    data["items"] = sorted(data["items"], key=lambda x: x.get("date") or "", reverse=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def merge(data, fresh, drop_ids=()):
    """Merge fresh items into data. Returns the ids that are new."""
    existing = {i["id"]: i for i in data["items"] if i["id"] not in set(drop_ids)}
    new_ids = []
    for item in fresh:
        old = existing.get(item["id"])
        if old is None:
            new_ids.append(item["id"])
            item["first_seen"] = date.today().isoformat()
        else:
            item["first_seen"] = old.get("first_seen") or item.get("date")
            for keep in KEEP_ON_REFRESH:
                if keep in old and keep not in item:
                    item[keep] = old[keep]
            if old.get("ai"):
                item["topics"] = old.get("topics", item.get("topics"))
        existing[item["id"]] = item
    data["items"] = list(existing.values())
    data["new_this_run"] = new_ids
    return new_ids


def record_source(data, key, label, ok, count=0, error=None, note=None):
    s = data["sources"].get(key, {})
    s.update({"label": label, "last_attempt": now(), "status": "ok" if ok else "error"})
    if ok:
        s["last_success"] = s["last_attempt"]
        s["items"] = count
        s.pop("error", None)
    else:
        s["error"] = str(error)[:300]
    if note:
        s["note"] = note
    data["sources"][key] = s


def read_state():
    if not os.path.exists(STATE):
        return {"cursors": {}}
    with open(STATE) as f:
        st = json.load(f)
    if "cursor" in st and "cursors" not in st:      # state.json from the first version
        st = {"cursors": {"legistar:pg": st["cursor"]}}
    st.setdefault("cursors", {})
    return st


def write_state(st):
    with open(STATE, "w") as f:
        json.dump(st, f, indent=2)
