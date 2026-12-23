# License marketplace

Owner direction, December 22, 2026. Built by `license_market.py` into `national/`; run from `build_national.py`.

| Page | What it does |
|---|---|
| `cannabis-licenses-for-sale.html` | Listings with filters, or an honest empty state |
| `cannabis-license-listing-<id>.html` | One live listing |
| `post-cannabis-license.html` | The form: for sale, wanted, operating partner, court sale |
| `cannabis-license-check.html` | Looks a license up in our dated copies of the states' lists |
| `cannabis-license-marketplace-rules.html` | How listings are checked, limits, ground rules |
| `cannabis-license-brokers.html` | Broker profiles and where brokers need a license |
| `cannabis-license-transfer-rules.html`, `<state>-cannabis-license-transfer.html` | Transfer rules, each claim sourced |

## Data

- `data/license-market.json`: listings, brokers, the paid switch. **Public file.** No private names, numbers, contacts or proposed prices.
- `data/license-transfer-rules/<ST>.json`: one per researched state. Every claim names a source; `gaps` lists what no source settled.
- `data/license-broker-law.json`: where a broker needs a license.
- `data/license-check/<ST>.json`: generated from `data/licensees/` and `data/sources/ohio-dispensaries.json`. Never hand-edit.

## Handling a submission

**Look in the form's spam folder too.** Wix files an entry as spam, with no email alert, when the sender's network or address is on its blocklist (a VPN can do it), and deletes it after 30 days. The sender still sees "Thank you". Restoring one sends the usual alert.

The form saves to the shared Wix form ("Website submissions (all sites)", type `License marketplace: ...`), which emails the owner.

1. **State list.** `python3 scripts/license_market.py check MN LICENSE-NUMBER`. No match: look on the regulator's own site, then ask for the certificate. Refuse a license the law says can't move (Minnesota hemp edible, Ohio provisional).
2. **Holder.** Contact the license holder through a phone, email or address the state or the business publishes, never the one on the form. Minnesota's workbook lists a contact for each site; the pipeline leaves it out of the public ledger, so open the workbook itself. No published contact: ask for the certificate and a regulator document naming the person. Not settled: don't publish.
3. **Broker.** Holder's written authority, and the broker's license looked up where the state needs one (`data/license-broker-law.json`).
4. **Preview.** Send the poster the page. Publish on their yes.
5. **Publish.** Add the listing to `data/license-market.json`, run `python3 build_national.py`, the tests, push. `until` is at most 60 days after `confirmed_on`.
6. **Private listings.** Leave `license_number` and `business_name` out, set `confidential: true`, and keep the number outside this repository. Re-check it by hand when the state's list refreshes.

**Testing the form.** Open `post-cannabis-license.html?test=1`. The confirm boxes are off, the entry arrives typed `TEST License marketplace: ...`, and it is never a listing. Delete it afterwards.

Taking one down: set `status` to `ended`. Keep the record. A live listing whose license goes inactive or leaves our copy of the list is dropped by the next build on its own.

## What keeps it a publisher

Several states count someone who, for a fee, lists or promotes a business for sale as a broker. So:

- The poster's words run as written. No rewriting, scoring, pricing or recommending.
- The poster's own contact details are on the page. No relay inbox, matching or introductions.
- No real estate for sale or lease in a listing. No offers of shares or returns.
- No commission, success fee or fee per lead. Any future fee is a flat advertising fee, due whether or not anything sells.
- Paying never buys a check, a position or acceptance.

## Money

`paid.on` is `false`. Nothing shows a price or a pay link until the owner sets prices, `on` is `true`, and every plan has a name, price and https `pay_url`; `check_market` enforces it. `held_states` are states whose statutes could reach a site paid to run a business-for-sale ad. No paid listing there without a lawyer's or regulator's written answer. A paid spot in the listings would also need the owner to change the no-paid-placement rule in `AGENTS.md`.
