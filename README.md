# AI Policy Watch (prototype)

Tracks AI-related bills, resolutions, executive orders, board policies and public meetings in
Maryland and Virginia local governments and both state legislatures, and shows them on a team dashboard.

## Local coverage
The target is every local government in both states. Today's sources reach only part of them:
`local_coverage.csv` lists each one (from the Census Bureau 2025 Gazetteer) with the source that reaches
it, and blank source columns are the gaps. School boards and regional bodies are not in that list.

## Files
- `places.py`: the Legistar places and the two states, and the naming shared by all sources.
- `pg_tracker.py`: county and city councils from the open Legistar API. For each AI-related bill it builds a
  timeline of actions with roll-call votes, the meetings where it is on the agenda, and sponsor and
  committee cards. Meetings not tied to a bill become their own items.
- `moco_source.py`: Montgomery County council bills and resolutions from the county's own system
  (its Legistar API stopped in 2023). No key needed.
- `state_source.py`: Maryland and Virginia state bills from Open States. Needs a free `OPENSTATES_API_KEY`.
- `hamlet_source.py`: meeting agendas and transcripts from Hamlet for every Maryland and Virginia place
  the key covers. Needs `HAMLET_API_KEY`.
- `classify.py`: Claude confirms each item is about AI and tags topics. Needs `ANTHROPIC_API_KEY`.
  Without a key, use the Check with Claude button on the dashboard's Review tab instead.
- `digest.py`: weekly digest (`digest.md`, `digest.html`) and a health check (`--health`).
- `store.py`: shared reading and writing of `tracker.json` and `state.json` (one cursor per source).
- `manual_items.json`: hand-entered items the APIs do not cover.
- `dashboard.html`: the dashboard.
- `.github/workflows/daily_refresh.yml`: runs every source twice a day, commits the data, and opens a
  `tracker-alert` issue if a source fails or goes stale.
- `.github/workflows/weekly_digest.yml`: posts the digest as an issue every Monday, and emails it if
  SMTP secrets are set (see the top of `digest.py`).

## Run locally
    python3 -m venv .venv && source .venv/bin/activate
    pip install requests anthropic
    python pg_tracker.py --days 365
    python moco_source.py --since 2023   # Montgomery County; later runs read only new records
    python state_source.py --probe       # once you have an Open States key
    python state_source.py --days 365
    python hamlet_source.py --days 30    # once HAMLET_API_KEY is set; about 20 minutes
    python digest.py                     # writes digest.md

## API keys
Put keys in a file named `.env` in this folder, one `NAME=value` per line. Every script reads it, and git
ignores it. Names: `OPENSTATES_API_KEY`, `HAMLET_API_KEY`, `ANTHROPIC_API_KEY`, `LEGISTAR_TOKEN`.
Never put a key in a code file. The scheduled workflows use repository secrets instead.

## Share data with the team
Open the dashboard, click Load tracker.json, then on the Sources tab click
"Share the loaded file with the team". Everyone who opens the page then sees that data.

## Repository settings
Settings > Actions > General > Workflow permissions: Read and write.
Secrets (all optional): ANTHROPIC_API_KEY, OPENSTATES_API_KEY, HAMLET_API_KEY,
SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, DIGEST_FROM, DIGEST_TO.

## Credits
Pipeline patterns adapted from Tal Roded's NYC pipeline (TalR24/nycur-data-website).
Meeting transcripts: Source: Hamlet (myhamlet.com). State bills: Open States.
