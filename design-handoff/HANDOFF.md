# Design handoff: AI Policy Watch dashboard

This folder brings the design work from claude.ai into the repo.

- `dashboard.html` is the newest working dashboard. Replace the repo's `dashboard.html` with it first.
- `canvas/*.dc.html` are the Claude Design boards. They are design references, not code to ship. Their images point to `/_blob/...` addresses that only work on claude.ai, so use `images/` for the real files.
- `images/` holds the Beeck Center and Georgetown logos (white for the navy header, navy for light backgrounds) and a picture of the chosen map style.

## Already done in dashboard.html

1. Header shows the Beeck Center logo, a thin divider and the Georgetown logo, with no other text. The logos are embedded in the file.
2. Pages are Home, All levels and Map. The Statistics page is gone.
3. Home has a "The bigger picture" section: four findings computed from the data, and a chart of state AI bills by session. Sessions later than the current year are striped and marked as prefiled.
4. The data-quality chart ("what the saved text matches") lives at the bottom of the Sources tab.
5. All levels has quick-view tabs (Everything, State bills, Local meetings, Coming up, Data centers, To check), labeled square filter menus (State, Place, Type, Topic, When), and shows 30 records at a time with "Show 30 more".
6. Map uses activity dots: light counties with white borders, places not explored yet in a lighter gray, and a navy dot on each place with records, sized by the number of records.
7. tracker.json loads automatically when the page is served (`python3 -m http.server`, then open `localhost:8000/dashboard.html`). The load button is in the Sources tab.
8. Copy never names specific states in general text, because the tracker will expand beyond Maryland and Virginia.

## Still to build (the designs are in canvas/)

1. Home hero headline: change it to "Where AI policy is being made." (see `Main.dc.html`).
2. Map: replace the "All states / Maryland / Virginia / Around D.C." buttons with a labeled State menu like the one on All levels. When no place is selected, the side panel can show the place with the most records as an example (see `Map.dc.html`).
3. Docket, open record (`SecDocket.dc.html`): a five-step stage bar with dates, a timeline, and a Team box with Status, Take it, Add note and Draft a comment.
4. Calendar (`SecCalendar.dc.html`): a month grid starting on Monday, with day cells saying "2 meetings" or "9 bill actions" in words. Selecting a day lists its meetings in a side panel.
5. Review queue (`SecReview.dc.html`): a queue list on the left and the selected record on the right, showing every passage with timestamp, speaker and quote. Buttons: "Keep: about AI", "Not about AI" and "Skip for now". Keep the Hamlet credit.
6. People (`SecPeople.dc.html`): a table of sponsors with the number of AI bills they led, how many became law, and their latest bill. Filters for name, role and state.
7. Sources (`SecSources.dc.html`): a summary line ("15 of 16 up to date"), a "Needs attention" note for any failed source, and a table with columns Covers, Source, Records, Last update and Status, where status is written in words.

## Style rules

- Colors: navy `#0f1f3d`, blue `#2f5f9e`, light blue `#8fb3de`, lines `#d8dee8`, muted text `#5b6578`.
- Fonts: Libre Caslon Text for headings and numbers, IBM Plex Sans for everything else.
- Square outline buttons and menus. Navy pill buttons for main actions.
- Nothing that looks generated: no pastel badge pills, colored status dots, colored left borders, emoji or gradient washes. Statuses are written in words.
- Copy: short and direct, full sentences, no em dashes, and never the construction "not X, but Y".
- Keep dashboard.html a single file with no build step.
- Cite "Source: Hamlet (myhamlet.com)" wherever transcript text appears.
- Do not turn on the GitHub workflows.
