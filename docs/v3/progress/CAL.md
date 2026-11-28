# CAL — calendrier des sorties (v3 étape 1, phase B)

Contract: SPEC-ETAPE1 §4.1, §5.1 and the Sorties / Sortie screens of §6. Port 8814. State: done. The builder, the
data module, both screens, the tests and the shot steps are all in place. Real files are built from the local cache
(baseline on 28/11/2026).

## 1. Files

| File | What |
|---|---|
| `tools/build_calendar.py` | The CLI: `[--offline] [--no-rss]`, plus `--root`, `--mk-cache`, `--cache`, `--rss-file`, `--today` and `--min-rows` (tests). Stdlib only. It reads the Cardmarket catalogue and price guide that the market step leaves in `.cache/mk/cm/`, and never downloads them. Exit codes: 0 = written or nothing to change; 2 = nothing written and previous files kept; 1 = bug. It writes the job summary to `$GITHUB_STEP_SUMMARY`. |
| `tools/calendar/cal_dates.py` | French date parser. It returns `{value, precision, label}`, plus bounds, sort key and label. |
| `tools/calendar/cal_rss.py` | TPCi press RSS reader. It parses the feed, filters JCC items (Pocket and Live excluded), and reads the product name and release date from the text (never the dateline). It makes one request per run. |
| `tools/calendar/cal_cm.py` | Cardmarket detectors: the nonsingles diff and the first offers (lows). |
| `tools/calendar/cal_ics.py` | ICS writer (RFC 5545). |
| `tools/calendar/cal_build.py` | Validates `manual.json`, merges it with the detected entries, computes statuses, precommandes and events, and writes readable JSON (one entry per line). |
| `tools/calendar/fixtures/` | `press-2026-11-28.xml` (the real feed, fetched once). Cardmarket fixtures (70 products and their guide rows), `cm-map.json` and `sets.json` slices. `make_fixtures.py` regenerates them from the local cache. |
| `data/calendar/manual.json` | Hand-kept seed (research A §2): 7 top-level entries and 21 entries in all, each with sources. |
| `data/calendar/auto.json` | Detector state: RSS GUIDs, Cardmarket products and expansions seen, first lows, previous state per entry, event log. Generated; it never shrinks. |
| `data/calendar.json` | The app's file. Generated. |
| `calendar.ics` | Generated, at the repo root. |
| `js/data/calendar.js` | The exact §5.1 API, plus `refreshBadge()`, `loaded()`, `bounds()`, `sortKey()`, `isPast()`, `today()`, `feedUrls()`, `foldLine()`, `GROUPS` and `TYPES`. |
| `js/main.js` | Only the granted line in `idleTasks()`: `import('./data/calendar.js').then(m => m.refreshBadge()).catch(() => {})`. |
| `js/views/acheter/sorties.js` | Replaces the stub. It keeps the sub-module contract. |
| `js/views/sortie.js` | Replaces the stub. It keeps `setBar({ back: true })`. |
| `js/views/sortie/common.js` | Shared pieces: labels, lead visual, badges, prices, the « S'abonner » sheet, the .ics download, source rows. |
| `css/views/sorties.css` | All classes are prefixed `cal-`. |
| `tools/tests/calendar_test.py` | 17 tests (§3). |
| `tools/shotsteps/cal.json` | 24 steps. |

### 1.1 Data that goes beyond the §4.1 example (additive; readers tolerate them)

- **`cm: {low, d}`** is the lowest current Cardmarket offer for the entry's own linked products, taken from the guide.
  - The UI uses it only when the product is not in `sealed.json`.
  - Today's ME07 products are missing from `sealed.json`. MK2 classifies an unmapped expansion as `int?` and drops it (see §6).
- **`note`** is free text (≤ 400 characters).
- **`extraDates.end`** is the end of a promo period (McDonald's).
- **`links.jp`** is the Japanese set code.
- **`msrp.src {name, url, seen}`** is required when `msrp.eur` is set.
- **`region: "int"`** marks the « vu sur Cardmarket » entries.

### 1.2 JS API (for ACH and INV)

```js
import * as cal from '../data/calendar.js';
await cal.load()            // { entries, events, built }; rejects NetError offline without a copy (next call retries)
cal.entry(id); cal.children(id)        // children in product order (display, demi, ETB, bundle…, avant-premières last)
cal.byCardmarket(924662)    // -> me07-etb; ignores entries of an event/promo family (Fnac sale: products already on sale)
cal.dateLabel(e)            // '6 févr. 2027' | 'février 2027' | '2ᵉ trimestre 2027' | 'printemps 2027' | '2027' | 'date à venir'
cal.unseen(); cal.markSeen(); cal.follow(id, on); cal.followed(id)
cal.icsFor(e, { url? })     // one-event VCALENDAR; '' when the day is not known
cal.FEED                    // 'calendar.ics'; cal.feedUrls() -> { https, webcal, google }
cal.refreshBadge()          // loads, then dispatches 'cardex:tab-badge' {tab:'buy', key:'sorties', on, srText:'nouvelle sortie annoncée'}
```

- An entry always has `date` (with precision `none` when unknown), `status`, `confidence`, `links.cardmarket` (an array), `extraDates` (an object), `msrp.eur`, `cm` (or null) and `note` (or null).
- `unseen()` counts the events whose `seq` is greater than `prefs.calSeen`:
  - every `annonce`;
  - the other kinds only for followed ids, or ids whose parent is followed.
- Without `calSeen` (first visit), only the events of the last 30 days count.

## 2. Rules I chose

**First-run baseline.** It applies when there is no `auto.json`.
- Every product of today's catalogue is recorded as seen: 5,199 ids and 696 expansions.
- A product becomes an entry only if all of these hold:
  - it was added in the 30 days before the catalogue date;
  - its expansion is unknown to `cm-map.json` (an expansion mapped to a TCGdex set is released, because TCGdex only has released sets) or is one of the international catch-all expansions of `sealed.EXP_LANG`;
  - it is international;
  - its expansion is not already held by a hand-kept entry.
- Result on the real cache: 2 entries (« Coffret Pokémon Day 2027 » and « Mini Tins Wonderful Waters », the 5 tins grouped). Flowing Fists is already held by `me07`.

**International line.** An unknown expansion counts as international only if it has a product that exists only in the international ranges:
- ETB, booster bundle, Build & Battle, sleeved booster, checklane, « N-Pack Blister », premium, poster or binder collection, mini tin.

It counts as Asian when `sealed.lang_hint`, `EXP_LANG` or a name marker says so (Plus Bundle, Special Set, S-Ch, CSV…, JP, Special Deck Set…). Otherwise it is unknown and skipped. The following are always skipped:
- coins, lots, card sets and accessories;
- cases and displays sold to shops;
- US-only products: Valentine, Costco, Walmart, Target, Sam's Club, Dollar Tree/General, Best Buy, GameStop, Trick or Trade;
- Pokémon Center products.

What happened on the real data:
- Aura Storm (6978): Asian, skipped.
- Valentine's (6968): US-only, skipped.
- Aura Seeker (JP) and the Special Deck Set (JP): unknown, skipped.
- Sleeved boosters of old series (25/11): released series, skipped.

**After the baseline:**
- A new product of an expansion held by an entry becomes a `cm-<id>` child of that entry (marketplace, no event).
- A new international expansion becomes `cm-e<exp>` (type `set`, English name, « date à venir », annonce event) with `cm-<id>` children.
- New catch-all products are grouped by the text before « : » into `cm-<exp>-<line>`.
- `manual.json` can hide any detected entry or complete it with the same id. It also has an `ignore` list for Cardmarket ids, expansions and RSS GUIDs.

**Statuses** (`manual.json` wins when it sets one):
- `sorti` when any of these holds:
  - the set is in `data/sets.json`;
  - TCGdex has the set (checked once a day within 7 days of its date, online only);
  - the press release says « disponible aujourd'hui » for this entry;
  - the day-precision date has passed and the confidence is officiel or revendeur (a rumour never becomes `sorti` by date alone);
  - the parent is released on the same day.
- `precommande` as soon as a linked product has a guide `low` > 0.02. This is recorded only while the entry is upcoming, and never for an event or promo family. A set takes the earliest date of its children.
- `annonce` otherwise.

**Events:**
- The baseline produces only:
  - the annonces of upcoming top-level entries, dated by their first source (`me07` on 2026-11-19, as in the spec example);
  - the précommandes already open (2026-11-26, from the guide).
- Afterwards, events are dated on the run day:
  - `annonce`: a new top-level entry. Children get no annonce event.
  - `precommande`: a product's first offer.
  - `date` and `sortie`: only for entries with their own date. Products that follow their set give no extra event.

**Dates** (`cal_dates.py`):
- day, month, quarter and year;
- seasons are filed in a quarter for sorting and keep their text as `label`: printemps Q2, été Q3, automne Q4, hiver Q1;
- début AAAA → Q1, mi-AAAA → Q2, fin AAAA → Q4, semestres;
- « début / fin / courant <mois> » → the month, with its label;
- a day without a year takes the first occurrence no more than 7 days before the release's own date;
- `manual.json` accepts dates written in French (« samedi 13 février 2027 »).

**RSS:**
- The feed sends neither ETag nor Last-Modified. The builder still sends If-None-Match and If-Modified-Since when it has them, and keeps a SHA-256 of the body.
- An item becomes an official `tpci-<slug>` entry only if all of these hold: it is about the JCC, it announces something, it gives a future date, the name can be read, and no existing entry matches it (by source URL or name).
- Otherwise the item is listed in `auto.json rss.candidates` and the job summary, for review by hand.
- An unreachable or unreadable feed is a warning, not exit 2.

**Seed decisions:**
- McDonald's is a **rumeur**. I fetched the Journal du Geek article once: its URL says « confirme », but the article body attributes the dates to a leak relayed by Pokékalos.
- The Fnac sale is `revendeur`: its source is Fnac's own site about its own sale.
- The Méga-Rayquaza collection is `officiel` (announced 29 Oct) with press sources, date « printemps 2027 ».
- ME06 is `sorti`. Its children carry the Pokécardex prix publics (5,99 / 17,99 / 35,99 / 55,99 / 107,82 / 215,64 €), each with its source.
- ME07 has 8 children. The Pokémon Center ETB, sleeved booster and checklane blisters are left out (not sold in France).
- Nothing announced only for the US or Japan is included: no Valentine's box, US Pokémon Day, MEGA×MEGA Parade or « dernière vague » 30ᵉ.

**Screens:**
- In « Tout », the products released the same day as their set are folded into the set row (« 7 produits »). Rows with their own date (avant-premières) stay separate.
- The type chips show every entry of their type.
- Status badges: « À venir », « Précommandes », « Disponible », and « Non confirmée » for a passed, unconfirmed date. Confidence is shown when it is not official: « Rumeur », « Annonce d'un revendeur », « Vu sur Cardmarket ».
- « Prochaine sortie » is the next official upcoming set, otherwise the next official entry.
- The Sortie bar title stays « Sortie » (NAV's TITLES; router test 103), with the type and set as subtitle.
- Price wording:
  - rows: « dès X € (vendeurs Cardmarket) · toutes langues », wrapping on 2 lines, never cut;
  - full sentence with the date in the captions and the ⓘ sheets;
  - « prix public » with its source;
  - « prix public indicatif » = `prixRefs().kinds[refKind].pp`, with basis (Règne Delta), source and date.

## 3. Tests (port 8814)

| Command | Result |
|---|---|
| `python -P tools/tests/calendar_test.py --port 8814` | **17/17** in about 7 s |
| `python -P tools/shots.py --port 8814 --only cal --width 390,1280 --themes light,dark` | **116 captures, 0 problems** |
| `python -P tools/shots.py --port 8814 --only nav-acheter-sorties,nav-acheter-info,nav-acheter-info-fermee,nav-sortie --width 390,1280 --themes light,dark` | 20 captures, 0 problems |
| `python -P tools/tests/store_test.py` / `store_v3_test.py` / `data_test.py` / `sw_test.py` (`--port 8814`) | 16/16 · 14/14 · 21/21 · 12/12 |
| `python -P tools/market/test_market.py --port 8814` | all pass |
| `python -P tools/tests/wave1_test.py --port 8814` | Same single failure as before phase B (« navigate -> #/marche/envies », already requested from INT by NAV, STATE and MK2). |
| `python -P tools/tests/router_test.py --port 8814` | 202 PASS, 6 FAIL, then a crash. The 6 failures are the phase-A **stub** assertions of check 108: they expect « Bientôt disponible » on 6 screens, 2 of them mine (`#/acheter/sorties`, `#/sortie/me07`). Their ⓘ titles still match. The crash is at 108c, which clicks the Indices stub button (INV replaced it), so 109 did not run. Check 103 (`#/sortie/me07`, title « Sortie · Cardex ») passes. See §6. |
| Scratch Playwright script (not in the repo) | 13 routes × 390/1280 × light/dark. 0 console errors, 0 overflow. The only external request is the existing `api.tcgdex.net/v2/fr/sets` (catalog.js). No shop domain is contacted. |

What `calendar_test.py` covers:
1. French dates (24 phrasings, including « 6 février 2027 », « printemps 2027 », « début 2027 », « 2ᵉ trimestre 2027 », « fin janvier 2027 »), the year inferred from the release date, bounds and sort.
2. The RSS fixture: 20 items, 5 JCC items; Pocket and Pokopia excluded; the « Z » pubDate; name and date; « disponible aujourd'hui »; the U+2011 hyphen.
3. The offline baseline on fixtures: expected entries, statuses, inherited date and sources, `cm`, filtered lines, sort order, baseline events.
4. No flood at baseline:
   - fixtures: 2 entries;
   - real cache: 2 entries out of 5,199 products.
5. A second identical run rewrites no file.
6. Days 2 to 4:
   - a new ME07 tin becomes a child;
   - a new international expansion appears; Asian, unknown and US products are filtered;
   - a first offer gives a précommande;
   - a French date in `manual.json` gives one `date` event and children follow;
   - the set appears in `sets.json` and gives `sortie`, with no per-product events; a passed day gives `sortie` for revendeur entries but never for a rumour;
   - `seq` strictly increases.
7. `manual.json` wins and hides or completes detected entries. Manual entries survive a catalogue without their products and an empty `auto.json`. An invalid status gives exit 2 with a precise message.
8. With 261 events: 200 in `calendar.json`, all 261 kept in `auto.json`.
9. Exit 2 keeps the previous files:
   - truncated catalogue;
   - unreadable JSON;
   - cache missing;
   - unreadable `auto.json` (kept as is).

   An unreadable feed gives exit 0 with a warning.
10. `auto.json` never shrinks (products, expansions, lows, GUIDs, events, entries, prev). The guard raises if a run would shrink it.
11. ICS:
   - CRLF only, no bare LF;
   - lines of 75 octets or less, folded UTF-8-safe and reversible;
   - unique `UID:<id>@cardex`;
   - `DTSTART;VALUE=DATE` and `DTEND` the next day;
   - DTSTAMP in UTC;
   - escaping;
   - only day precision; products folded into their set;
   - the 60-day window.
12. The repo seed is valid: sources are https, every price has its source, McDonald's is a rumeur, nothing US or JP only.
13. JS API in Chromium (clock fixed at 28/11/2026):
   - `load`, `entry`, `children` order, `byCardmarket` (number or string, sale family ignored), `dateLabel` (8 cases), `isPast`;
   - `unseen` / `markSeen` / `follow`; the `cardex:tab-badge` event lit, then turned off;
   - `icsFor` (CRLF, folding, fields; '' for a quarter) and `feedUrls` (webcal and the encoded Google cid);
   - trapped data cleaned (bad ids, types, dates such as 30 February, non-https sources, non-integer ids, a string price, a missing parent);
   - a missing file: NetError `notfound`, and `refreshBadge()` returns false without throwing.
14. The real app (390 light, 1280 dark):
   - the Acheter dot is lit at boot, with sr text « nouvelle sortie annoncée », and goes off when Sorties opens;
   - first content at 260 px or less, no overflow, rows in order, accessible names;
   - the Coffrets chip shows « dès 89,99 € (vendeurs Cardmarket) · toutes langues »;
   - Sorties passées;
   - « S'abonner » sheet with 3 choices (webcal URL, Google `cid=webcal%3A%2F%2F…`, copy);
   - Sortie: product links go to `#/produit/<id>` only when the product is in `sealed.json` (ME06 → `#/produit/903955`; ME07 products → their own `#/sortie/…` page); the .ics download (`cardex-me07.ics`); Suivre is saved in `prefs.calFollow`; « prix public indicatif 55,99 € » with its basis; no forbidden word; unknown id gives « Sortie introuvable »;
   - offline: « Fiche indisponible » and « Calendrier indisponible », then « Réessayer » after a slow load brings the list back.

Screenshots I looked at:
- Sorties at 390 light, both before and after the fixes, and at 1280 dark (two columns);
- the Coffrets chip;
- Sortie `me07` (390 light), `me07-etb`, `fnac-30e` and `cm-6231-wonderful-waters` at 390 light, `mcdo-30-ans` at 390 dark, `me06` at 1280 light;
- the « S'abonner » sheet;
- offline at 390 dark, and the skeleton.

After looking, I fixed these:
- the `toutes langues` qualifier was cut off; the line now wraps;
- the redundant kicker;
- the source and date of each price;
- the credit line now appears only when relevant;
- the « Liens » section title;
- the parent name repeated in the product name.

Integration with ACH (checked in Chromium):
- the Sortie → `#/produit/903955` → Back round trip works;
- ACH's `#/produit/924662` (ME07 ETB, not in `sealed.json`) shows « À venir · 6 févr. 2027 · en précommande dès 89,99 € », read from my module (`byCardmarket`, `dateLabel`, `status`, `cm`).

INV's `openSellSheet` is not used by CAL.

## 4. Numbers

- **Entries:** 23 in `data/calendar.json`:
  - 7 top-level: me06, McDonald's, Fnac, me07, Méga-Rayquaza, and 2 « vu sur Cardmarket »;
  - 16 products.
- **Events:** 11 (6 annonces, 5 précommandes for ME07 display, ETB, tripack, 1-pack and booster on 26/11).
- **ICS:** 5 events (ME06, McDonald's, Fnac, ME07 avant-premières, ME07).

| File | Raw | Gzip |
|---|---|---|
| `data/calendar.json` | 21.5 KB | 2.8 KB |
| `calendar.ics` | 3.5 KB | 1.3 KB |
| `data/calendar/auto.json` | 57 KB | 16.6 KB |
| `manual.json` | 9.7 KB | 2.7 KB |
| JS (`calendar.js` + `sorties.js` + `sortie.js` + `common.js`) | 53 KB | 20 KB |
| `sorties.css` | 6.3 KB | 2 KB |

- `auto.json` is mostly the list of seen product ids. The app never fetches it.
- The JS loads with the Acheter tab at idle.
- A builder run on the real cache (16 MB guide) takes 0.3 s.
- Network used for this task:
  - the RSS feed: **2 fetches** (one saved as the fixture, one live builder run to check the online path: 200, same SHA);
  - one read of the Journal du Geek article.
- Cardmarket, TCGdex and shops: no requests.

## 5. Limitations

- **ME07 products are not in `sealed.json` yet.** MK2's `classify()` drops the unmapped expansion 6974 as `int?`. Today the Sortie page therefore links them to their own `#/sortie/…` pages, and « dès » comes from the calendar's `cm`. They will link to `#/produit` once TCGdex publishes me07 and `cm-map` maps 6974.
- **Marketplace names are half English** (« Mini Tins Wonderful Waters », « Coffret Pokémon Day 2027 »). The UI says « nom anglais » when there is no French name. A French name can be set in `manual.json`.
- **RSS name extraction** only knows series-prefixed names (« Méga-Évolution – … »). Other announcements become candidates in the job summary.
- **The TCGdex daily check** has a code path but was never exercised live: no set falls within 7 days today.
- **Subscription:**
  - `webcal://` and Google Agenda need the public https site; locally they point to 127.0.0.1;
  - Google Agenda refreshes subscribed calendars slowly (often 12 to 24 h);
  - the feed's `REFRESH-INTERVAL` is P1D.
- **First visit:** `unseen()` only counts the last 30 days, so a returning user who never opened Sorties sees no dot for old news.
- **Pokémon Day 2027 Collection:** research A says « France not announced ». It is listed as « vu sur Cardmarket » (honest, low confidence). Hide it with `{"id":"cm-923874","hidden":true}` in `manual.json` if preferred.

## 6. Requests to other owners

**INT: `.github/workflows/site.yml`.** This is the exact change.

1. **New step**, right after « Cotes Cardmarket » (`id: market`) and before « Données versionnées »:
   ```yaml
      - name: Calendrier des sorties
        if: steps.market.outputs.deploy == 'true'
        run: |
          # planifié ou « Télécharger » coché : fil RSS des communiqués officiels (une requête) ; sinon hors ligne
          # 0 = écrit ou rien à changer ; 2 = source cassée, fichiers précédents gardés (le site part quand même)
          set +e
          if [ "${{ github.event_name }}" = "schedule" ] || [ "${{ inputs.download }}" = "true" ]; then
            python tools/build_calendar.py
          else
            python tools/build_calendar.py --offline
          fi
          code=$?
          set -e
          if [ "$code" = "2" ]; then echo "::warning::calendrier : source indisponible, fichiers précédents gardés"; fi
          if [ "$code" != "0" ] && [ "$code" != "2" ]; then exit "$code"; fi
   ```
   Tolerated exit codes: **0 and 2**. Exit 1 (a bug) fails the job. The step writes its summary to `$GITHUB_STEP_SUMMARY`.
2. **« Données versionnées »:** add **`data/calendar.json data/calendar/auto.json calendar.ics`** to the `git add -A --` list. `data/calendar/manual.json` is hand-kept and CI never changes it.
3. **« Site »:** add **`cp calendar.ics _site/`** after the existing `cp -r …` line. `data/calendar.json` already goes with `data`.
4. Optional:
   - add `.cache/cal` to the `path:` of the `mk-` actions/cache, so offline (push) runs can reread the last feed copy. Without it they skip the RSS, which is harmless: the GUIDs already seen are in `auto.json`;
   - in `tools/release.py` `data_manifest()`, skip `data/calendar/`. `manual.json` and `auto.json` are never read by the app (2 manifest entries, 66 KB in `_site`).

**INT: `tools/tests/router_test.py`** (NAV's file):
- Check 108 asserts the phase-A stub text « Bientôt disponible ». For `#/acheter/sorties` and `#/sortie/me07`, drop that condition. The ⓘ titles « Sorties » and « Sortie » are still right and pass.
- The same applies to INV's screens. Check 108c clicks the Indices stub button, which INV replaced; it crashes the run before 109.

**INT:**
- `LISEZMOI.md` can mention the calendar and the subscription (`webcal://<site>/calendar.ics`).
- `wave1_test.py` line 103: same request as NAV, STATE and MK2.

**MK2 files, via INT, optional:** `tools/market/sealed.classify()` could treat an unmapped expansion as `int` when one of its products is international-only (the same rule as `cal_cm.INT_ONLY`). Upcoming products such as the ME07 ETB, already on preorder at 89,99 €, would then appear in Acheter › Scellé and have a `#/produit` page before release.

**ACH:** nothing needed. `byCardmarket()` ignores the Fnac sale's products, which are already on the market, so Scellé won't show « À venir » on them. `entry.cm` gives the guide's lowest offer for a product missing from `sealed.json`.

## 7. Decisions this spec did not take

1. `tools/calendar/` has **no `__init__.py`** and its modules are named `cal_*`. Otherwise `import calendar` (stdlib, also imported by `email` / `urllib`) would resolve to our folder whenever `tools/` is on `sys.path`, as in `build_market.py`.
2. The baseline window, the international-line markers, the US and Pokémon Center filter, cases excluded, and grouping of catch-all lines (§2).
3. Status rules beyond the spec:
   - a passed day gives `sorti` for officiel and revendeur only;
   - a « disponible aujourd'hui » press release gives `sorti`;
   - children inherit the date, the sources and `sorti` from their set;
   - no précommande for event or promo families.
4. Event rules: no annonce for children; dated by first source at baseline; no `date` or `sortie` events at baseline.
5. `unseen()` without `calSeen` covers the last 30 days. `icsFor()` returns `''` without a known day. `byCardmarket()` skips sale and promo families.
6. Additive fields `cm`, `note`, `extraDates.end`, `links.jp`, `msrp.src` and `region: "int"`. Dates may be written in French in `manual.json`.
7. Screen choices (§2): folded products in « Tout », status and confidence labels, « Prochaine sortie » = the next official set, bar title « Sortie » with the type as subtitle, « Copier l'adresse » copies the https URL.
8. The confidence of the seed entries (McDonald's rumeur, Fnac revendeur, Méga-Rayquaza officiel), and which ME07 and ME06 products are listed.
9. The RSS feed is not a « source broken » case (warning, exit 0). A broken Cardmarket cache, an invalid `manual.json` or `auto.json`, or a missing `sets.json` or `cm-map.json` gives exit 2.
