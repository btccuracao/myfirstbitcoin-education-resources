# Node Market — version 0.2

**Proof of concept, shown at the My First Bitcoin General Members Meeting (GMM) on 29-Oct-2026; version 0.2 built the same afternoon**

| Version | Date | Change | Submitted by |
|---|---|---|---|
| 0.1 | 29-Oct-2026 | First proof of concept: BID star, ASK star, All Bids & Asks, My Matches, Admin (add a leader, JSON import and export) | Runy Calmera |
| 0.1 | 29-Oct-2026 | The login code is hidden as you type (eye button to show it); search treats short words (AI, LN, BTC) as whole words and highlights hits | Runy Calmera |
| 0.2 | 29-Oct-2026 | After the GMM: 🗓 When? per world (frequency Once / Weekly / Monthly / Quarterly / Ongoing, start and end; Expired after the end); frequency and Expired filters; React button (I can help / Interested) and a Reactions tab with accept / decline that reveals contact details; new leaders' codes listed in Admin until handed over; tested at phone width. The database was migrated without losing data. | Runy Calmera |
| 0.2 | 29-Oct-2026 | **✎ My details:** a leader edits their own country, npub and email. Fix: the admin updating an existing leader without a code keeps their code. Test scripts added (`./run_tests.sh`). | Runy Calmera |

Earlier draft of this README: `archive/README_first_draft_29-oct-2026.md`. The 0.1 code and README are kept in `archive/v0.1/`.

---

## 1. What it is

Every community leader of the My First Bitcoin network can:

- **Bid:** offer up to **5 things** to the community, in the BID star.
- **Ask:** ask up to **5 things** from the community, in the ASK star.

The app shows every bid and ask from all leaders and finds **matches**: where one leader's bid meets another leader's ask. Each match shows the other leader's contact details.

The look follows the GMM presentation `../Presentation/Node_Market.pptx`: a purple night sky, a lavender star and yellow worlds.

## 2. Start and stop

| How | What it does |
|---|---|
| Double-click `start_node_market.command` | Starts the app and opens http://localhost:8765 in the browser |
| Close that Terminal window | Stops the app |
| `python3 server.py` | Starts it from a Terminal |
| `python3 server.py --host 0.0.0.0` | Lets people on the same Wi-Fi open `http://<ip-of-the-Mac>:8765` |

Nothing needs installing: it runs on Python 3 with SQLite. The data is in `data/node_market.db`.

## 3. Logging in

- Every leader has a personal **code**. The login box hides the code as you type; the 👁 button shows it.
- The **admin** code gives the Admin tab and the **+ New community leader** button.
- The 0.1 demo codes are in `data/leaders.json`. **Change them before anything goes online:** they have been in the chat and on screen.
- Codes are stored only as a hash (PBKDF2). A forgotten code cannot be looked up, only replaced (see 7).
- Eight wrong codes in 15 minutes from the same computer blocks it for 15 minutes. A session lasts 8 hours, or until the server restarts.

## 4. The five tabs

### 4.1 My Node Market — the two stars

- **BID star** ("I offer to the community") on top, **ASK star** ("I need from the community") below it.
- Each star has 5 worlds. Each world has a **Title** and a **Description**.
- Typing order: title → `Tab` → description → `Tab` → title of the next world, clockwise from the top. `Enter` in a title also jumps to its description.
- The arm of the star you are typing in lights up. The dots and the line "x open bids saved · y new · z places left" show how far you are.
- **🗓 When?** (under the description, optional): click it to choose how often (**Once**, **↻ Weekly**, **↻ Monthly**, **↻ Quarterly**, **↻ Ongoing**) and a **start** and **end** (date and time). The world then shows e.g. "↻ Monthly · from 05-Nov-2026". It is a click, so the `Tab` order stays title → description → next title.
- **Submit Bid** / **Submit Ask** (or `⌘ + Enter`) saves every world that has a title. The worlds glow, sparks fly, the fields empty, and the new records slide into the table under the star.
- Under each star, the leader's own records: **#, Title, Description, When, Who, Type, Input date, Status**.
  - **Status:** Open (the default) or Closed. Click the pill to switch it. After its end time an item shows as **Expired**: it no longer matches, cannot get reactions, and frees its place.
  - **Edit:** change the title, description, frequency, start or end in the row, then Save. Moving the end into the future reopens an expired item (if there is a free place).
  - **Delete:** click twice ("Sure?"). There is no pop-up.
- **✎ My details** (top right, above the stars): the leader changes their own **country, Nostr npub and email**. An npub must start with `npub1`; an `nsec` (private key) is refused. Name and node are changed only by the admin. An admin entering for a leader edits that leader.
- **At most 5 open bids and 5 open asks per leader.** Worlds whose place is taken are greyed out. Close or delete an item to free its place; an expired item frees it by itself.

### 4.2 All Bids & Asks

- Counters: community leaders, open bids, open asks, countries.
- A table with **Type, Title, Description, When, Who · Node, Country, Input date, Status, React**.
- Filters: All / Bids / Asks · Open / Expired / All statuses · frequency (e.g. **↻ Monthly** shows every monthly bid and ask, such as a monthly mentorship) · country.
- **React:** on another leader's open item, **I can help** (on an ask) or **Interested** (on a bid) opens a short message box; see 4.4. Your own items say "Yours"; after reacting the button becomes "Reacted ✓", then Accepted or Declined.
- **Search** covers title, description, leader, node and country:
  - Short words (3 letters or fewer, like **AI**, LN, BTC) count only as whole words: "AI" finds "AI agents" but not "training" or "email".
  - Longer words also find longer forms: "mentor" finds "mentorship".
  - With several words, all of them must be found.
  - Hits are highlighted in yellow, and "N found" appears next to the box.

### 4.3 My Matches

- The leader's open **asks** are compared with other leaders' open **bids**, and their open **bids** with other leaders' open **asks**.
- Each match card shows: your item ✦ their item, the other leader's **name, node, country, npub and email**, and the words they have in common.
- The tab shows a counter with the number of matches.
- Each card shows the when (↻ Monthly, period) and has the same **I can help / Interested** button as All Bids & Asks.
- **How matching works (no AI):** plain code in `server.py` (`find_matches`):
  - It compares the words of title + description, after dropping filler words.
  - Synonyms count as the same word: multisig = multi signature, Geyser = crowdfunding, AI = agents, business = merchants, and so on.
  - A shared word counts once; a word in both titles counts twice; a match needs 2 points.
  - "Bitcoin", "education" and "online" never make a match on their own.
- Expired items do not match.
- Nothing is sent or stored when there is a match. Leaders contact each other directly on Nostr, or react (4.4).

### 4.4 Reactions (new in 0.2)

- **Received:** leaders who can help with your asks or are interested in your bids, with their name, node, country and message. The tab shows a yellow counter of new reactions.
  - **Accept:** you both see each other's Nostr npub and email, on both cards.
  - **Decline:** the card is greyed; **Accept after all** remains possible.
- **Sent:** your own reactions and their state (New, Accepted, Declined). A new one can be withdrawn (click twice).
- One reaction per leader per item. Deleting an item also deletes its reactions.
- Nothing is sent outside the app (no email, no Nostr DM yet): leaders see reactions when they open the tab.
- An admin reacts in the name of the leader chosen under **Entering for**.

### 4.5 Admin (admin code only)

- **+ New community leader** (also in the bar above the stars): name, node, country, npub, email and login code. If the code is left empty, the server makes one (e.g. `NODE-7KQ3-XW9D`).
- The same form with exactly the same **name + node** updates an existing leader. With the code left empty, that leader **keeps their code**; a typed code replaces it.
- **New codes not yet handed over:** every code made or typed in that form stays listed here (with **Copy**) until you click **Handed over ✓**. Then the plain code is removed from the database and only its hash stays. Each code is also written to `private/codes_handed_out.md` (private, never upload).
- **Entering for:** pick a leader to fill in or change their stars and see their matches.
- **Import community leaders:** a JSON file (format in 7).
- **Export all data:** downloads `node_market_export_<date>.json` with all leaders (without codes), all bids and asks (with frequency, start and end) and all reactions.
- The list of leaders, with an **Enter bids & asks** button on each.

## 5. GMM demo: enter 5 new community leaders

1. Before the meeting, log in with the admin code (not while sharing the screen).
2. **+ New community leader** → fill in the details → **Add and fill the stars ✦**.
3. Fill the BID star → **Submit Bid**. Fill the ASK star → **Submit Ask**.
4. Repeat for the next leader.
5. Show **All Bids & Asks**: counters, a search for "AI", the country filter.
6. Show **My Matches**, then switch leaders with **Entering for**: both sides see the same match.

## 6. Tests

```
./run_tests.sh
```

Runs everything in about 30 seconds and ends with **ALL TESTS PASSED** or **SOME TESTS FAILED**. It uses temporary databases only: the real data and the running app are not touched.

| File | What it checks |
|---|---|
| `tests/test_server.py` | 45 tests on the server: login, rate limit, hashed codes; bids and asks, the limit of 5, edit and delete rights; When, Expired and reopening; matching; reactions (accept shows contacts, decline does not); admin (new codes, keeping a code, export, import); My details; the 0.1 → 0.2 migration |
| `tests/test_frontend.mjs` | The search (AI only as a whole word), the dates and the When labels in `app.js` |

Run them after every change, before restarting the live app. `python3 tests/test_server.py -v` lists each test by name.

## 7. Data and JSON

**Tables (SQLite)**

| Table | Columns |
|---|---|
| `leaders` | id, name, node, country, npub, email, role (leader / admin), code_hash, sample, created_at — name + node is unique |
| `items` | id, leader_id, type (Bid / Ask), title, description, status (Open / Closed, default Open), input_date, updated_at, frequency (Once / Weekly / Monthly / Quarterly / Ongoing), start_at, end_at (local time `YYYY-MM-DDTHH:MM`, or empty) |
| `reactions` | id, item_id, from_leader_id, message, status (New / Accepted / Declined), created_at, answered_at — one per leader per item |
| `pending_codes` | leader_id, code, created_at — a new leader's code, only until the admin marks it handed over |

"Expired" is not stored: an Open item whose end_at has passed shows as Expired.

**Migration:** when 0.2 starts on a 0.1 database it adds the three new columns and tables, after copying the database to `node_market_backup_before_v0.2_<time>.db`. No data is removed.

**Leader import format** (`data/leaders.json`):

```json
{ "leaders": [
  { "name": "…", "node": "…", "country": "…", "npub": "…", "email": "…", "role": "leader", "code": "…",
    "bids": [ { "title": "…", "description": "…", "frequency": "Monthly", "start_at": "2026-11-01", "end_at": "" } ],
    "asks": [ { "title": "…", "description": "…" } ] }
] }
```

- **Name + node is the key:** importing the same leader again updates their details. A new `code` replaces the old one; an empty code keeps it.
- `bids` and `asks` are optional, and are loaded only when a leader is added for the first time. `frequency`, `start_at` and `end_at` are optional (a date alone starts at 00:00 and ends at 23:59).
- One bad row does not stop the import; the report lists it.

**Command line**

| Command | What it does |
|---|---|
| `python3 server.py --import data/leaders.json` | Import or update leaders |
| `python3 server.py --export export.json` | Export everything |
| `python3 server.py --import data/sample_leaders.json` | Three made-up leaders (marked "sample") whose bids match Runy's asks, to show matching |
| `python3 server.py --reset` | Starts again from `data/leaders.json`. The old database is kept as `node_market_backup_<time>.db`. **Back up first: after the GMM the database holds real leaders.** |

## 8. Files

| File | What it is |
|---|---|
| `server.py` | Web server, API, storage (all SQL), identity (codes, sessions), matching, command line |
| `static/index.html` | The page: login, five tabs, the new-leader and react dialogs |
| `static/app.css` | Look and animation (colours from the presentation); a list layout at phone width |
| `static/app.js` | The stars, When panel, tables, search, matches, reactions, admin |
| `tests/`, `run_tests.sh` | The test scripts (see 6) |
| `private/codes_handed_out.md` | Every code handed out (chmod 600, never upload) |
| `archive/v0.1/` | The 0.1 code and README |
| `start_node_market.command` | Double-click start |
| `data/leaders.json` | Admin + Runy Calmera (Node BTC Curaçao) with his 5 bids and 5 asks |
| `data/sample_leaders.json` | Three demo leaders (not real people) |
| `data/node_market.db` | The database (never upload it) |
| `TODO.md` | Version 0.2 and the PHP port |

## 9. Known limits of 0.2

- It runs on this Mac only. The website (Bluehost) needs a PHP + MySQL version.
- Matching is on words, not meaning: different words for the same thing are missed unless they are in the synonym list.
- No notification outside the app: a leader sees a match or a reaction only when they open the app.
- A frequency is a label (↻ Monthly): the app does not make a new item each month.
- Times are the Mac's local time; leaders in other time zones see the same clock time.
- Tested at phone width (390 px) in a frame, not on a real phone.
- Sessions are kept in memory: restarting the server logs everyone out.

## 10. Next

See `TODO.md`:

- **PHP + MySQL port for islandwealthchannel.com:** same layout as the SSETP workshop app. Not now (Runy, 29-Oct: first 0.2). Nothing is uploaded without his yes.
- Ideas: a Nostr DM when a reaction arrives; AI matching on meaning; the leaderboard import with `make_codes.py`.
