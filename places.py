"""
Places the tracker covers. Scope: every local government in Maryland and
Virginia, plus the two state legislatures.

No single source reaches all of them, so local coverage comes from two places:
  * Legistar (pg_tracker.py): governments with an open Web API, listed below.
  * Montgomery County's own legislation system (moco_source.py).
  * Hamlet (hamlet_source.py): every Maryland and Virginia location the API key
    is entitled to. Those are discovered at run time and added to the dashboard.
local_coverage.csv lists all local governments and which source reaches each.

To add a Legistar place, find the client name in its Legistar URL
(https://<client>.legistar.com), check that
https://webapi.legistar.com/v1/<client>/events answers without a token AND that
the meetings are really that government (many names repeat across states).
"""

import re


def local_key(state, name, level):
    """Stable key for a local government, shared by every source."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "").replace("’", "")).strip("-")
    short = {("MD", "prince-georges", "County"): "pg", ("MD", "montgomery", "County"): "moco"}
    return short.get((state, slug, level)) or "%s-%s-%s" % (state.lower(), slug, level.lower())


def local_name(state, name, level):
    return "%s%s, %s" % (name, " County" if level == "County" else "", state)


def _legistar(state, name, level, client, **extra):
    key = local_key(state, name, level)
    return dict({"key": key, "name": local_name(state, name, level), "level": level, "kind": "legistar",
                 "client": client, "enabled": True}, **extra)


PLACES = [
    _legistar("MD", "Prince George's", "County", "princegeorgescountymd",
              token_env="LEGISTAR_TOKEN",
              id_prefix="",           # kept empty so ids from earlier runs stay the same
              type_map=[(r"^CB-", "Bill"), (r"^CR-", "Resolution"), (r"^EO|executive order", "Executive order")]),
    _legistar("MD", "Annapolis", "City", "annapolismd"),
    _legistar("MD", "Baltimore", "City", "baltimore"),
    _legistar("MD", "Rockville", "City", "rockvillemd"),
    _legistar("VA", "Albemarle", "County", "albemarle"),
    _legistar("VA", "Alexandria", "City", "alexandria"),
    _legistar("VA", "Hampton", "City", "hampton"),
    _legistar("VA", "Harrisonburg", "City", "harrisonburg-va"),
    _legistar("VA", "Norfolk", "City", "norfolkva"),
    _legistar("VA", "Richmond", "City", "richmondva"),
    _legistar("VA", "Vienna", "City", "vienna-va"),
    {"key": "moco", "name": "Montgomery County, MD", "level": "County", "kind": "mocolims", "enabled": True,
     "note": "Council bills and resolutions from the county's own system (moco_source.py); "
             "its open Legistar API stopped in Feb 2023."},
    _legistar("MD", "Hyattsville", "City", "hyattsville-md", enabled=False,
              note="The open Legistar API has no meetings after Jun 2025."),
    {
        "key": "md",
        "name": "Maryland (state)",
        "level": "State",
        "kind": "openstates",       # handled by state_source.py
        "jurisdiction": "Maryland",
        "enabled": True,            # runs only when OPENSTATES_API_KEY is set
    },
    {
        "key": "va",
        "name": "Virginia (state)",
        "level": "State",
        "kind": "openstates",       # handled by state_source.py
        "jurisdiction": "Virginia",
        "enabled": True,            # runs only when OPENSTATES_API_KEY is set
    },
]


def by_key(key):
    for p in PLACES:
        if p["key"] == key:
            return p
    raise KeyError(key)


def legistar_places():
    return [p for p in PLACES if p["kind"] == "legistar" and p.get("enabled")]


def dashboard_places(previous=(), found=()):
    """The place list saved in tracker.json: the places above, plus any that
    another source found (now, or on an earlier run)."""
    out = {p["key"]: {"key": p["key"], "name": p["name"], "level": p["level"], "enabled": p.get("enabled", False),
                      "note": p.get("note")} for p in PLACES}
    for p in list(previous) + list(found):
        if p.get("via") != "hamlet":
            continue
        if p["key"] in out:
            out[p["key"]].update(enabled=True, via="hamlet")
        else:
            out[p["key"]] = p
    return list(out.values())
