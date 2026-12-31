# Node Market

A small web app for the community leaders of the My First Bitcoin network. Every leader offers up to 5 things (the BID star) and asks for up to 5 things (the ASK star). The app shows all bids and asks and finds the matches.

- **For:** community leaders and educators in a network
- **Shown at:** the My First Bitcoin General Assembly of 29 October 2026
- **Status:** proof of concept, version 0.2

## What is in this folder

- `Node_Market.pptx` · the presentation: the idea in 5 slides, with the BTC Curacao example
- `images/` · the star templates (BID star, ASK star) to fill in by hand or on screen
- `app/` · the app: Python 3 and SQLite, nothing to install

## Use it without the app

1. Get a Nostr account (your npub).
2. Take the star template and write 5 things you can offer in the BID star.
3. Write 5 things you need in the ASK star.
4. Post a screenshot on Nostr so others can match with you.

## Run the app

1. `cd app`
2. `python3 server.py`
3. Open http://localhost:8765

See `app/README.md` for logging in, the admin screen and the tests. `app/data/sample_leaders.json` holds sample data only.

## About this resource

- **Resource number:** BTCCuracaoInstitute-2026-0001 · **Version:** 1
- **Where to find it:** https://github.com/btccuracao/myfirstbitcoin-education-resources/tree/main/resources/01_node_market
- **Feedback:** for questions about this resource, send an email to btccuracaoinstitute@gmail.com. This address is only for feedback on how to improve a resource.

## Open source and disclaimer

This resource is open source and is used in the My First Bitcoin education programme.

It is for educational purposes only. All persons, names, banks and stories in it are fictional. The stories are told by the instructor to explain an idea; they are not statements or positions of BTC Curacao Institute, and nothing in this resource is financial advice.

BTC Curacao Institute is not liable for any use of this resource, or for anything an instructor says while using it.

Don't trust, verify: check everything in this resource yourself.
