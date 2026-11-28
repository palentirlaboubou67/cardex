# R-ACH: review of ACH (Acheter, où acheter, fiches produit et carte; SPEC-ETAPE1 §4.2, §5.3, §6)

## Verdict: OK, with six fixes

ACH's work meets the contract. `data/shops.json` and `wheretobuy.js` are safe. Queries are escaped and encoded, there are
no affiliate parameters, every link has `target="_blank" rel="noopener noreferrer"`, and the app sends no request to a
shop. Every screen follows the §1.8 money wording. The integration with CAL (`calendar.js`) and INV (`sell.js`, the
booster tool) works.

I fixed six real problems in ACH's files. The worst one: an optional file (`data/calendar.json` or `data/shops.json`)
on a slow network held the whole Scellé catalogue and the product page on skeletons for up to 15 s.

## 1. Fixed

| File | Problem | Fix |
|---|---|---|
| `js/views/acheter/scelle.js` | `load()` and `show()` awaited `calendar()` (CAL's `data/calendar.json`, optional) before the first render. A slow or hanging request kept the catalogue on skeletons until `net.data()` timed out (15 s). Measured with `calendar.json` held: no row after 6 s. Before this step, Scellé did not depend on that file. | The calendar is awaited for at most 800 ms (`calendarSoon`). If it arrives later, `lateCal()` redraws the list, and the rows get « À venir » (the `renderCat` key already includes `calMod`). With the file held, the rows now show after 0.87 s. With a test calendar module whose `load()` takes 2 s, the ETB row then reads « À venir · 6 févr. 2027 », and its accessible name too. |
| `js/views/produit.js` | `show()` awaited `wtb.load()` and `calendar()` before rendering. With `shops.json` held, the title had still not appeared after 6 s; with `calendar.json` held, the same. | Both are awaited for at most 800 ms. If they arrive later, `lateExtras()` does one of two things. When the release date changed, it redraws the page (with the badge and « Voir la sortie »). Otherwise it patches only « Où acheter ». The short page for a product missing from the catalogue still waits, because only the calendar can show it. Measured: title after 0.82 s (shops held) and 0.83 s (calendar held). After release: 14 links, no offline line, chart present. Late calendar: badge « À venir 6 févr. 2027 » and `#/sortie/me07-etb` added. |
| `js/views/carte.js` | A tap on « Acheter cette carte » awaited `wtb.load()`. On a slow network nothing happened for up to 15 s, with no feedback. | It now waits at most 800 ms, then opens the sheet. If the shop list is still missing, the sheet shows the Cardmarket links and the offline line. |
| `css/views/carte.css` | On the card page, the alert row's status line was cut by the ellipsis at 320 px: « Dans ta fourchette · dès 0… ». Both the price and « toutes langues » were hidden, against §1.8. | `.cp-wish .body > .s > span { white-space: normal; }`: the line wraps (« Dans ta fourchette · dès / 0,20 € · toutes langues »). Checked at 320 and 1280 px. |
| `js/components/wheretobuy.js` | `cmFiltered()` returned the URL unchanged when it had a `#fragment`. The row labelled « Offres en français, Near Mint ou mieux » then linked to the unfiltered search. No current caller passes a fragment, but the API allowed it. | The filters now go before the fragment (`…searchString=x&language=2&minCondition=2#frag`). The `language` and `minCondition` replacement is unchanged. |
| `js/views/produit.js` (two texts, and the « par booster » row) | 1. The ⓘ sheet and the Suivi sheet said « La fiche et ton portefeuille indiquent quand une offre passe sous ton objectif ». INV's portfolio compares the **cote** (`p.eur <= target`), not the offer. 2. For a product without a catalogue series (for example `#/produit/505920`, a Galar Power mini tin), « X € par booster · comparer la série » linked to `#/outil/booster`. The tool then opened on another series (Règne Delta), where the product does not appear. | 1. The texts now describe each screen as it works: the page compares the cheapest Cardmarket offer (all languages, all conditions), the portfolio compares the cote. 2. The row stays, but it only becomes a link when the product is international and its series is in the catalogue: these are the products the tool lists. Checked: `903956` opens `#/outil/booster?serie=me06` with the product listed, and `505920` shows « 24,70 € par booster · Cote ÷ 2 boosters » with no link. |

I re-tested after each fix (commands below). Every fix stays inside ACH's files.

## 2. How I checked (port 8825 only)

### Tests
| Command | Result |
|---|---|
| `python -P tools/tests/ach_test.py --port 8825` | 12/12 before, and 12/12 after each fix (1,082 requests logged, none to a shop) |
| `python -P tools/tests/store_test.py`, `store_v3_test.py`, `data_test.py`, `calendar_test.py`, `invest_test.py`, `sw_test.py` (`--port 8825`) | 16/16, 14/14, 21/21, 17/17, 15/15, 12/12 after the fixes |
| `python -P tools/market/test_market.py --port 8825` | All tests pass |
| `python -P tools/tests/wave1_test.py --port 8825` | Only the known check 3 fails (`#/marche/envies` expected; INT) |
| `python -P tools/tests/router_test.py --port 8825` | Same failures as ACH reported, none from ACH files: the six « 108 » stub checks (CAL and INV replaced the stubs), then 108c times out (the pistes moved to Investir) and stops the run. A scratch copy with only 108c–108d skipped ran to the end: **207/213**, and the 6 failures are the stub checks. 108e–108g and 109 (`navigate` message → Acheter › Envies) pass. |
| `python -P tools/shots.py --port 8825 --only ach,cal,inv --width 320,390,1280 --themes light,dark` (after the fixes) | **882 captures, 0 problems** |
| Scratch Playwright scripts (outside the repo): 16 extra screens × 320/390/1280 × light/dark, the follow sheet with 12 inputs, missing, slow and aborted `shops.json` and `calendar.json`, late calendar, integration, `wheretobuy` edge cases, high card prices at 320 px | 0 horizontal overflow and 0 console errors. The only errors were the 404s I forced on `shops.json`. |

### Spec points, one by one
- **§4.2 `data/shops.json`.**
  - Format as specified (plus `updated`).
  - 13 sealed-product shops and 4 single-card sites.
  - Every pattern is https with one `{q}`. Ids are unique and groups exist.
  - No affiliate or tracking parameter: ACH's test regex and my own reading agree.
- **§5.3 `buyLinksHTML`.**
  - It returns a Safe, and every link has `target` and `rel`. Accessible names begin with the visible name.
  - Injection is covered by ACH's test. Real names I tried:
    - « Loubards Pit & Paul 95/108 » gives `Loubards%20Pit%20%26%20Paul%2095%2F108`; Cardmarket gets the English name `Hooligans%20Jim%20%26%20Cas`;
    - « Miaouss d’Alola 8/12 » gives `d%27Alola`;
    - « A/B 50% » goes into the Cdiscount path as `A%2FB%2050%25.html`.
  - Unknown `kind` falls back to sealed, and an empty query gives empty searches without errors.
  - The filtered Cardmarket link = the plain link + `&language=2&minCondition=2`. It still has to be opened by hand (see §3).
- **§6 Acheter › Scellé.**
  - No pistes any more, and `vue=` is removed from the address.
  - Each row has « dès X € · toutes langues » on its own line, never cut at 320 px.
  - « À venir · date » shows with the real CAL module (ACH test 6), and with a calendar that arrives late (§1).
  - The sort label is « Évolution depuis le premier prix ».
  - The ⓘ explains « dès » in full.
- **§6 Envies.** With two wishes, one in range, at 320 and 1280 px:
  - the line « dès X € · toutes langues, tous états » and the accessible name « en vente dès 0,20 €, toutes langues, tous états »;
  - the credit line and the ⓘ, which mentions the French Near Mint link and no affiliation.
- **§6 Produit.**
  - « Où acheter »: Cardmarket, then shops by group (Officiel is empty, so hidden), one line « Vérifie le prix et le stock sur le site. », and an ⓘ.
  - Suivi sheet, with every input I tried:
    - refused: `0`, `-5`, `1e3`, `12,505`, `10000000`, `1.000,50`, `٣`;
    - accepted: `9 999 999,99`, `12 , 5`, `12,5 €`, `0,01`, ` 7 `.
  - « J'ai vendu » with INV's real `sell.js`, opened from Investir › Portefeuille:
    - the product page stays in the Investir tab;
    - the sheet reads « Tu en as 2 · acheté 150,00 € l'unité », quantity 1 to 2.
  - « X € par booster » links to `#/outil/booster?serie=me06`, and the tool lists the product.
  - Short pages for products missing from the catalogue:
    - checked for 924662 (preorder price with date and source), 924660, 920176 (« printemps 2027 »), 923874 and 923880 (« date à venir · date non officielle ») and 924644;
    - each has the name, the badge, the date, Suivi, Où acheter and « Voir la sortie ».
- **§6 Carte.**
  - The « dès » line is qualified, and is hidden for « prix toutes éditions ».
  - The kv grid has 3 cells. At 320 px it holds 4-digit prices (Dracaufeu 1st edition 2 454,76 € fills 83 of 83 px).
  - The sheet has 5 links: filtered and plain Cardmarket, then eBay, Vinted and Leboncoin with « <nom> <numéro> ».
- **§1.8 wording.**
  - No forbidden word in ACH's files (`placement`, `rendement`, `investis`, `achète`, `vends`, `bon plan`, `opportunité`, `conseill…`, `potentiel`, `plus-value`): the only hits are `signal` identifiers.
  - Every « dès » is qualified: rows use « · toutes langues », sentences and ⓘ sheets use the full form.
  - The preorder price on the short page gives its date and source.
- **Request log.** 0 requests to any host of `shops.json`, cardmarket.com, ebay, vinted, leboncoin, amazon, fnac… across ACH's test (1,082 requests) and all my runs.
- **Screenshots I looked at:**
  - Scellé at 320 px;
  - product pages at 320, 390 and 1280 px (top, « Où acheter » grid, Mon scellé with « J'ai vendu », Suivi with a long note, Suivi sheet);
  - short page at 320 px, dark;
  - Japanese product with no recent sale;
  - long product name at 320 px;
  - card page and buy sheet at 320 and 390 px, dark;
  - Envies with wishes at 320 px;
  - the card alert row before and after the fix;
  - INV's booster tool.

## 3. Open (not ACH's files, or decisions for the owner)
- **INV, `js/views/investir/portefeuille.js`:** a follow is « sous ton objectif » when the **cote** is at or below the target. On the product page it is « En vente sous ton objectif » when the **cheapest offer** (`low`) is. For example, with a target of 100 €, a low of 95 € and a cote of 162 €, the product page says « en vente sous ton objectif » and the portfolio says nothing. ACH's texts now describe both behaviours. INV (or INT) should pick one definition, or label them apart, for example « cote sous ton objectif ».
- **INT, `tools/tests/router_test.py`:**
  - 108 expects the phase-A stubs;
  - 108c and 108d expect the pistes at `#/acheter/scelle?vue=pistes`. They should use Investir › Indices now, or be removed;
  - 108c's timeout stops the run.
- **INT:**
  - `tools/tests/wave1_test.py` check 3 (known);
  - `sw.js` and `tools/release.py --check` at release.
- **Owner, by hand (as ACH asked):**
  - open one filtered Cardmarket link, and check that the French and Near Mint filters hold;
  - open one search link per shop whose `checked` is null.
  - Also, `checked` for Ludum, Philibert and UltraJeux is the date the pattern was read from the home page (JSON-LD, form). No results page was opened, while §4.2 says « seen working ».
- **Owner, before step 3:** `readable: true` for Auchan follows research B (« polite read »). Research C notes that Auchan's CGU art. 8 (12/06/2026) forbids commercial or AI extraction. Decide before Poké Stock reads it.
- **For information:**
  - CAL's Sortie page links products missing from the catalogue to `#/sortie/<child id>`, not to `#/produit/<id>`. ACH's short product page therefore opens only from a direct address. It still works, as checked above.
  - Minor items left as they are:
    - `cleanQuery()` removes bidi overrides but keeps the marks U+200E, U+200F and U+061C. This is the same rule as STATE's notes, and queries come from our own data;
    - the offline line « Liste des boutiques indisponible pour l'instant (hors ligne) » also shows when the file is only slow (over 800 ms) or missing from an old deploy;
    - a card price of 10 000 € or more would overflow its cell in the 3-cell grid at 320 px.
