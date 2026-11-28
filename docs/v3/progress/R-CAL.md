# R-CAL: review of CAL (release calendar, SPEC-ETAPE1 §4.1, §5.1, §6 Sorties and Sortie)

## Verdict: OK, with five fixes

CAL's work meets the contract:
- **Builder:** stdlib only. Exit codes 0, 2 and 1 behave as described. `auto.json` never shrinks. An identical rerun writes nothing.
- **Data:** the seed matches research A §2. `calendar.json` and `calendar.ics` follow §4.1.
- **JS:** the module has the exact §5.1 API.
- **Screens:** both screens are complete (ⓘ, empty, offline, skeleton, first content at 113 px).
- **Network:** the app sends no request to any shop or source domain.

I found five real problems and fixed them in CAL's files:
- one builder gap: a detected expansion never became « sorti »;
- two wording breaks of §1.8: the « toutes langues » qualifier was cut, and « prix public » appeared without « indicatif »;
- two display problems: a wrong « À venir » status, and prices and names cut at 320 px, a width CAL had not tested.

## 1. Fixed

| File | Problem | Fix |
|---|---|---|
| `js/views/acheter/sorties.js`, `css/views/sorties.css` | In the Sorties list, the « dès X € (vendeurs Cardmarket) · toutes langues » text was the last item of a line clamped to two lines. When a product row also names its set (type chips), the qualifier was cut at **390 px**: « Coffrets 30ᵉ Anniversaire en exclusivité sur fnac.com · dès 309,99 € (vendeurs… ». At 320 px it was cut on the ME07 Display row too, and the price vanished entirely on the Mewtwo row. This breaks §1.8. CAL's test only checked the ME07 Display at 390. | The price has its own line (`.s.cal-meta.cal-low`), never clamped. The other details keep their two-line clamp. The price is still in the row's accessible name. |
| `js/views/sortie.js`, `js/views/sortie/common.js`, `css/views/sorties.css` | On the Sortie page at 320 px, product rows cut « prix public indicatif 215,6… » (one-line ellipsis) and clamped the « dès » line. | The date-and-price line wraps (`cal-wrap`), and the « dès » line uses the unclamped `cal-low`. `lowShort()` now keeps « ·&nbsp;toutes&nbsp;langues » together with non-breaking spaces, so it never splits across two lines. |
| `js/views/sortie/common.js`, `js/views/sortie.js`, `css/views/sorties.css` | §1.8 says list prices are « prix public indicatif ». CAL wrote plain « Prix public 215,64 € » for a price a source states, and kept « prix public indicatif » for the stand-in figure from `refs/prix.json`. As a result, ME07 product rows read « prix public indicatif 55,99 € » without saying that this is Règne Delta's price. | Every list price now reads « prix public indicatif ». The stand-in figure names its set: « prix public indicatif de Règne Delta : 55,99 € » (`ppLabel()` / `ppShort()`; captions, the price block title and the ⓘ text `PP_LONG` follow). The price block title wraps (`.t.cal-wrapt`). |
| `tools/calendar/cal_build.py`, `tools/build_calendar.py` | A set found by the Cardmarket detector (`cm-e<exp>`) **never became « sorti »**. `resolve()` looked for the entry id (`cm-e6999`) in `data/sets.json`, and never for the TCGdex series that `cm-map.json` `exps` maps the expansion to once it is released. I reproduced it: the entry and its products stayed « annonce · date à venir » forever, even after `exps["6999"] = "tb1"` and `tb1` appeared in `sets.json`. | `resolve()` also maps the entry's `cardmarketExpansion` through `cm-map` `exps` (`ctx.exp_sets`). When the series is released and the entry has no date (and `manual.json` gives none), it takes the series date from `data/sets.json` (`ctx.set_dates`). This happens before inheritance, so its products follow. Result: `sorti`, `tcgdexSet` set, and `date` + `sortie` events. Manual entries are unchanged. An offline rebuild of today's real data is still byte-identical. |
| `js/views/sortie/common.js` (`statusText`) | A rumour whose start day has passed but whose end date has not still said « À venir ». Example: the McDonald's promotion from 5 December to 21 January, shown with « 4 déc. 2026 · À venir ». « Non confirmée » only appeared after the end date. | For a rumour or a « vu sur Cardmarket » entry, the status becomes « Non confirmée » once its date has passed. Official and retailer entries are unchanged: the builder turns them « sorti » on the day. Checked with the clock at 10/12/2026. |
| `css/views/sorties.css` | At 320 px, two-line titles lost the part that tells products apart (« Coffret Collection Ultra-Premium 30ᵉ… », Mentali-ex missing; « Collection Tournoi Premium… »). The « Prochaine sortie » subtitle cut the avant-premières date (« 23 jan… »). | Titles of calendar rows and product rows can now take three lines. Nothing changes at 390 or 1280 px today. The summary subtitle wraps. |
| `tools/tests/calendar_test.py` | It did not cover the cases above. | Day 4 of `t_next_days` now maps the detected expansion 6999 to `tb1` and checks « sorti », the TCGdex link, the `sets.json` date and the products. The screens test checks « prix public indicatif » on ME06 (stated price) and « prix public indicatif de Règne Delta : 55,99 € » on the ME07 ETB, and that « prix public » never appears without « indicatif ». |

## 2. How I checked

### Tests (port 8824)

| Command | Result |
|---|---|
| `python -P tools/tests/calendar_test.py --port 8824` | 17/17 before my fixes; **17/17** after them, with the new checks. The real `data/calendar.json`, `auto.json`, `manual.json` and `calendar.ics` are byte-identical before and after every run (md5). |
| `python -P tools/tests/ach_test.py --port 8824` | 12/12, using CAL's real module through ACH's product page |
| `python -P tools/tests/invest_test.py --port 8824` | 15/15 |
| `store_test` · `store_v3_test` · `data_test` · `sw_test` | 16/16 · 14/14 · 21/21 · 12/12 |
| `python -P tools/market/test_market.py --port 8824` | all pass |
| `python -P tools/tests/wave1_test.py --port 8824` | same single failure as before (`navigate` → `#/acheter/envies`, INT) |
| `python -P tools/tests/router_test.py --port 8824` | Same as CAL reported: check 108 fails on the six phase-A « Bientôt disponible » stub assertions, then the run times out at 108c. NAV's file; see §4. |
| `python -P tools/shots.py --port 8824 --only cal --width 320,390,1280 --themes light,dark` | 174 captures, 0 problems (before the fixes) |
| `python -P tools/shots.py --port 8824 --only cal,nav-acheter-sorties,nav-acheter-info,nav-acheter-info-fermee,nav-sortie --width 320,390,1280 --themes light,dark` | **204 captures, 0 problems** (after the fixes) |
| Offline rebuild of the real data in a temporary copy (`build_calendar.py --offline --root <copy> --today 2026-11-28`) | « aucun (rien de changé) »; the three files are byte-identical. With `--today 2026-11-29`: nothing to change. With `--today 2026-12-10`: one event (`sortie fnac-30e`), McDonald's stays « annonce » as a rumour. |

### My own Chromium run (Playwright script, not in the repo)

The script is `rcal_ui.py` in my scratchpad.

**Setup:**
- 22 routes: Sorties with every chip, Sorties passées, 12 Sortie pages, an unknown id, ACH's `#/produit/903955`, `924662`, `895577`, and `#/acheter/scelle`.
- The « S'abonner » sheet and both ⓘ sheets.
- 320×844, 390×844 and 1280×800, light and dark; clock fixed at 28/11/2026, plus a pass at 10/12/2026.
- Every request outside 127.0.0.1 is logged, then aborted.

**Results after the fixes:**
- No JavaScript error and no horizontal overflow.
- Nothing cut in the calendar rows, titles or captions, and no target under 44 px.
- First content at 113 px.
- **Network log:** only `api.tcgdex.net` (fetch) and image hosts (`assets.tcgdex.net`, `tcgplayer-cdn.tcgplayer.com`). None of the domains in `data/shops.json`, and none of the sources (Pokécardex, Fnac, pokemon.com, gamespress, Google Agenda), was contacted.
- **§1.8 wording on every screen and sheet:**
  - none of the forbidden words (« placement », « rendement », « investis », « achète », « vends », « bon plan », « opportunité », « potentiel », « prix conseillé »);
  - every « dès X € » line carries « toutes langues ». The only exceptions are the Sortie price titles « Dès X € sur Cardmarket », whose subtitle in the same row gives the full sentence « toutes langues et tous états ».

**Screenshots I looked at:**
- Sorties at 320, 390 and 1280, light and dark; the Coffrets chip before and after the fix;
- Sortie `me07` (320 light, 1280 dark), `me07-etb` and `fnac-30e` (320);
- ACH's product page for the ME07 ETB at 320. It reads CAL's module: « À venir · 6 févr. 2027 · en précommande » and « En précommande dès 89,99 € · toutes langues, tous états (vendeurs Cardmarket, 26 nov.) ».

Blank boxes in full-page captures are rows below the fold with `content-visibility: auto`, which a full-page screenshot does not paint. That is not a bug.

### Spec points, one by one

- **§4.1 format:**
  - the fields, types, statuses, confidences, precisions and sort are as specified, and `none` sorts last;
  - events have a monotonic `seq` and keep the last 200 visible ones;
  - the additive fields (`cm`, `note`, `extraDates.end`, `links.jp`, `msrp.src`, `region: "int"`) are tolerated by the reader;
  - `msrp.eur` is set only with a source (Pokécardex).
- **Seed:**
  - matches research A §2: ME06 « sorti » with its Pokécardex prices, ME07 on 06/02/2027 with avant-premières on 23/01, Fnac on 09/12 as « revendeur », Méga-Rayquaza « printemps 2027 », McDonald's as « rumeur »;
  - nothing US-only or Japan-only was seeded; the Pokémon Center ETB, the sleeved booster and the checklane blisters were left out.
- **Detectors:**
  - the RSS reader filters JCC Pocket and Live and reads the date from the text;
  - the baseline produces 2 entries on the real 5,199-product catalogue;
  - Asian, US-only and unknown lines are filtered;
  - a first offer gives « précommande », but not for the Fnac sale;
  - `data/sets.json` gives « sorti »; that now also works for detected sets;
  - TCGdex is checked at most once a day within 7 days, and only online.
- **`calendar.ics`:**
  - CRLF line endings, folding at 75 octets (UTF-8 safe), `UID:<id>@cardex`, `DTSTART;VALUE=DATE`, `X-WR-CALNAME:Cardex – sorties`;
  - French SUMMARY; DESCRIPTION with status, confidence and the first source;
  - upcoming entries plus the last 60 days; rumours are TENTATIVE.
- **§5.1 API:** exact. `unseen()` counts every « annonce », plus the other kinds for followed ids or a followed parent. Without `calSeen` it counts the last 30 days. `markSeen()` and `follow()` dispatch `cardex:tab-badge`, and the Acheter dot goes off when Sorties opens (CAL's test, re-run).
- **§6 Sorties:** summary line, type chips, months, « Date à venir » last, logo or pictogram, status badge, confidence when not official, « dès X € (vendeurs Cardmarket) », Sorties passées, and « S'abonner » (webcal, Google Agenda `cid=`, copy). Opening the tab marks events as seen.
- **§6 Sortie:** dates (sortie, avant-premières, Live, end of a promotion), status and confidence, products linked to `#/produit/<id>` when they are in `sealed.json`, prix public indicatif with its source, the Cardmarket offer with its date, sources, « Suivre », and « Ajouter à mon agenda » (disabled without a known day).

## 3. Not changed (checked, CAL's choice kept)

- **Set rows show no « dès » price.** The lowest linked offer of a set would be a single booster, so a « dès » on the set row would mislead. Product rows and the Sortie page show it.
- **Rebuilt event log.** If `auto.json` were ever deleted by hand, `seq` would restart at 1 and returning users would see no dot until it passed their `calSeen`. I did not add a « seq went backwards » reset to `unseen()`: an older cached `calendar.json` (offline) would then light the dot by mistake, which is worse. The builder already refuses to shrink `auto.json`.
- **Méga-Rayquaza is `officiel`** with press sources only. TPCi's press feed does not cover it, but research A records the announcement of 29/10 and the spec seeds it as such.

## 4. Open (not CAL's files, or a decision for the orchestrator)

| Owner | File | Problem |
|---|---|---|
| INT | `.github/workflows/site.yml` | CAL's request (CAL.md §6) is not applied yet. Until it is, CI never rebuilds the calendar and `calendar.ics` is not copied to `_site`. The « S'abonner » links (webcal and Google Agenda) therefore return 404 on the public site. I checked the request against the real workflow, and it fits: it runs after `id: market`, tolerates exits 0 and 2, adds `git add` for `data/calendar.json data/calendar/auto.json calendar.ics`, and `cp calendar.ics _site/`. |
| INT (NAV's file) | `tools/tests/router_test.py` check 108 | It still asserts the phase-A « Bientôt disponible » stub text on `#/acheter/sorties` and `#/sortie/me07` (and on INV's screens), then times out at 108c. Their ⓘ titles « Sorties » and « Sortie » are still right. Someone has also edited this file in the working tree (typographic apostrophes in the 108 disclaimer string), although it is NAV's file; INT should check that. |
| INT | `tools/tests/wave1_test.py` line 103 | Known: it expects the old `#/marche/envies` after the `navigate` message. |
| Orchestrator / CAL (decision) | `tools/calendar/cal_build.py`, `data/calendar/manual.json` | « Vu sur Cardmarket » entries from catch-all expansions (`cm-923874` Pokémon Day 2027, `cm-6231-wonderful-waters`) have no date and no released series, so no rule ever makes them « sorti ». They will stay under « Date à venir » after release, and every new catch-all product line will join them. Options: hide them by hand at the weekly review (`{"id": …, "hidden": true}`), or add an expiry rule, for example « marketplace entry without a date, first seen more than 120 days ago → hidden ». Research A says Cardmarket lists products about 11 weeks ahead. The spec does not decide this. |
| Orchestrator (decision) | `data/calendar/manual.json` | Pokémon Day 2027 Collection: research A says « France not announced » (US 29/01). The detector lists it honestly as « Vu sur Cardmarket ». To follow « do not add items announced only for the US », add `{"id":"cm-923874","hidden":true}`. |
| MK2 via INT (optional) | `tools/market/sealed.py` | CAL's request stands: classify an unmapped expansion that has international-only products as `int`, so that ME07 preorders get a product page before release. |

## 5. Files I changed

- `tools/calendar/cal_build.py`
- `tools/build_calendar.py`
- `js/views/acheter/sorties.js`
- `js/views/sortie.js`
- `js/views/sortie/common.js`
- `css/views/sorties.css`
- `tools/tests/calendar_test.py`
- `docs/v3/progress/R-CAL.md` (this file)

`data/calendar.json`, `data/calendar/auto.json`, `data/calendar/manual.json` and `calendar.ics` are unchanged. No git command that changes state was run.
