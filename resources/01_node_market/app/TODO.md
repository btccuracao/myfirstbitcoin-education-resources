# Node Market — TODO

## Version 0.2 — DONE 29-Oct-2026 (after the GMM)

Built and tested: 🗓 When? (frequency + start/end, Expired), frequency and Expired filters, React + Reactions tab (accept reveals npub/email), new-leader codes listed in Admin until handed over (+ private/codes_handed_out.md), DB migrated with a backup, Chrome test at 1280 px and 390 px, README row 0.2. The 0.1 code is in archive/v0.1/.

Also done 29-Oct: ✎ My details (leader edits own country/npub/email), admin update keeps an existing code, test scripts (`./run_tests.sh`: 45 server + 6 front-end tests).

Open from 0.2:
- Rule from Runy: run `./run_tests.sh` after every change, before restarting the live app; add a test for every new feature.
- Test on a real phone over Wi-Fi (`python3 server.py --host 0.0.0.0`).
- Runy to try it live (Demo Friday style) and say what does not work.

## Then — PHP port for islandwealthchannel.com (not now: Runy 29-Oct wants 0.2 first)
- Waiting on: a yes for the port, the URL (e.g. /mfb/nodemarket), and a yes to `brew install php` for a local test.
- New codes before going live (the 0.1 codes are in the chat and the README).
- Nothing is uploaded without Runy's yes at the moment of the upload.

## Codes and the leaderboard (29-Oct-2026)
- DONE: `make_codes.py` makes each code from name + node + Runy's secret phrase (HMAC-SHA256, e.g. MFB-7KQ3-XW9D). Tested in the scratchpad: the same phrase gives the same codes, and a phrase under 16 signs is refused. Not yet run on the real database.
- TODO: get the list of community leaders from the leaderboard (network.myfirstbitcoin.org), map its fields to name / node / country / npub / email, and run `make_codes.py <file> --import`.
- DONE in 0.2: a new leader's code stays in Admin › New codes until handed over, and is written to private/codes_handed_out.md.
