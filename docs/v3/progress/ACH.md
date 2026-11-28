# ACH — Acheter, meilleur prix, où acheter, fiches produit et carte (v3 étape 1, phase B)

Contract: `docs/v3/SPEC-ETAPE1.md` §4.2, §5.3 and the Acheter › Scellé, Acheter › Envies, Produit and Carte parts of §6.
Port 8815. Status: done. `tools/tests/ach_test.py` passes 12/12. `tools/shots.py --only ach` gives 216 captures with 0 problems. No request reaches a shop.

## 1. Files

| File | What |
|---|---|
| `data/shops.json` (new) | §4.2 format. 3 groups: `tcg` Boutiques spécialisées, `gsa` Grandes enseignes, `off` Officiel (no shop yet, so the UI hides it). 13 sealed-product shops and 4 single-card sites (Cardmarket, eBay, Vinted, Leboncoin). No affiliate parameter. 3,055 B (709 B gzip). Details in §3. |
| `js/components/wheretobuy.js` (new) | §5.3. `load()` reads `data/shops.json` through `net.data()`; it returns null if the file is missing or offline and retries on the next call. `buyLinksHTML({ kind, query, cardmarket })` returns a Safe. Also `cmFiltered(url)`, `searchUrl(pattern, query)`, `safeUrl(u)`, `cleanQuery(q)`, `okPattern(p)`, `NOTE`, `CM_FILTER`, `loaded()`. Details in §2. |
| `js/views/acheter/scelle.js` | The Pistes view, the `vue` parameter, the rails and their code are removed (INV moved them). An old address with `vue=` is cleaned with `setParams`. Each row: the cote at the end, then an « À venir » line when it applies, then a line « dès X € · toutes langues ». That line uses non-breaking spaces: at 320 px it wraps before « · toutes langues » and is never truncated. A product whose calendar entry is not `sorti` shows « À venir · <dateLabel> » in place of the year. The sort label is « Évolution depuis le premier prix ». ⓘ text rewritten. Exports `calendar()` (lazy load of CAL's module, optional), `soonOf(p)`, `soonText`, `lowText`. |
| `js/views/acheter/envies.js` | Alert price on its own line: « dès X € · toutes langues, tous états ». Same wording in the accessible name, the credit line and the ⓘ text (which also says to check language and condition, and that there is no affiliation). The Cardmarket link has `rel="noopener noreferrer"`. |
| `js/views/produit.js` | See §4. Adds the calendar date, « X € par booster », « J'ai vendu », Suivi with a sheet, « Où acheter », a short page for calendar products missing from the catalogue, an ⓘ in the ⋯ menu and on « Où acheter ». Line 201 now links to `#/acheter/scelle`. « plus-value » and « rendement » are replaced by « évolution » in the accessible name. Fixes the app-bar star (§7.8). |
| `js/views/carte.js` | Price cell: « Prix bas » is no longer an unqualified cell. A separate line reads « En vente dès X € · toutes langues, tous états », and the kv grid has 3 cells. The « Voir sur Cardmarket » row becomes « Acheter cette carte », which opens a sheet (§5). ⓘ text updated. `wheretobuy` is preloaded at idle. |
| `js/views/carte/alert.js` | `go('#/acheter/envies')`. « dès » is qualified everywhere: rows use « · toutes langues », the sheet and toast use the full form. Header comment updated (Acheter › Envies). |
| `css/views/marche.css` | MK2's cover bug fixed: `.row .sq:has(> .p-gen) { position: relative; … }`. The header comment now says the sheet is shared by Acheter and Investir. The pistes rules are kept because INV reuses them in Investir › Indices. |
| `css/views/acheter.css` | Catalogue lines (`ach-low`, `ach-soon`), Envies (`ach-wlow`), product page (`ach-soonline`, `ach-badge`, `ach-pb`, `ach-follow`, `ach-underl`, follow form) and « Où acheter » (`wtb-*`: shops in two 48 px columns with hairlines). |
| `css/views/carte.css` | `cp-low`, `cp-kv3`, `cp-buy`, and the buy sheet (`cp-buyfor`, `wtb-*` inside `.sheet`). |
| `tools/tests/ach_test.py` (new) | 12 checks (§6). |
| `tools/shotsteps/ach.json` (new) | 26 steps (§6). |

I did not change `js/views/acheter.js`: the container already shows each section's `info()`. Each of my two sections ends its ⓘ with « Liens directs, sans affiliation : Cardex ne vend rien et ne touche aucune commission. »

## 2. `js/components/wheretobuy.js` (API for other owners)

```js
import * as wtb from '../components/wheretobuy.js';
await wtb.load();                       // → { v, groups, shops, singles } validated | null (missing / offline; never rejects on NetError)
wtb.buyLinksHTML({ kind: 'sealed', query: 'Pokémon Display Règne Delta', cardmarket: sealed.cmUrl(p) })   // → Safe
wtb.buyLinksHTML({ kind: 'card', query: 'Pikachu 025/165', cardmarket: '<plain Cardmarket search url>' })
wtb.cmFiltered(url)    // url + '&language=2&minCondition=2' (existing values replaced, rest of the url untouched)
wtb.searchUrl('https://x.fr/s?q={q}', q)   // encodeURIComponent(cleanQuery(q)); '' if the result is not a valid https url
```

The output is a fragment with no wrapper:
- one `group` with the Cardmarket row or rows;
- then, for each group, a `sect` and a `group`;
- then `<p class="caption wtb-note">Vérifie le prix et le stock sur le site.</p>`.

So it fits in a page container or straight into a sheet body. The shop group gets `wtb-grid` (two columns, styled in acheter.css) when it has 4 or more links. Every link has `target="_blank" rel="noopener noreferrer"` and an accessible name that ends with « (s'ouvre dans un nouvel onglet) ».

Safety:
- **The query** is cleaned: control and bidi characters are removed, ’ becomes ', spaces are collapsed and it is cut at 120 characters. It is then encoded into the url and escaped in the text.
- **A `cardmarket` argument** that is not a valid https url is ignored, and the Cardmarket search is built instead.
- **Shop entries** are kept only if their pattern is https, contains `{q}` and gives a valid url once filled. The id must match `[a-z0-9-]`, the group must exist, ids must be unique, and names are escaped.

If `data/shops.json` is missing, only the Cardmarket rows show, followed by « Liste des boutiques indisponible pour l'instant (hors ligne). »

**Cardmarket filtered link: « à vérifier à la main ».**
- The link is `…/Products/Search?searchString=<English name>&language=2&minCondition=2`. Research B §3 gives `language=2` (French) and `minCondition=2` (Near Mint or better), from community docs.
- Cardmarket blocks automated checks, so I did not open it.
- Research B says these filters do nothing on a results list. They can only apply if Cardmarket redirects a one-match search to the product page and keeps the parameters.
- Cardmarket's card slugs are not in our data, so a direct product link cannot be built.
- The row says « Cardmarket · vérifie les filtres sur la page ». The plain search link (« Toutes les offres · toutes langues, tous états ») stays as the fallback.
- **Someone must open one filtered link in a browser before step 1 ships.**

## 3. `data/shops.json`

| Shop | Group | Pattern | `checked` | `readable` | How the pattern was found |
|---|---|---|---|---|---|
| Ludum | tcg | `https://www.ludum.fr/rechercher?search_query={q}` | 2026-11-28 | true | home page (JSON-LD SearchAction) |
| Philibert | tcg | `https://www.philibertnet.com/fr/recherche?s={q}` | 2026-11-28 | false | home page (search field `name="s"`, `data-url="/fr/recherche"`) |
| UltraJeux | tcg | `https://www.ultrajeux.com/search3.php?text={q}` | 2026-11-28 | false | home page (`<form action="search3.php">`, `name="text"`) |
| LorenZone | tcg | `https://lorenzone.fr/search?q={q}` | null | true | Shopify default search (research B: Shopify shop); not fetched |
| E.Leclerc | gsa | `https://www.e.leclerc/recherche?q={q}` | null | true | the SPEC §4.2 example. The home page is an Angular shell with no form |
| Auchan | gsa | `https://www.auchan.fr/recherche?text={q}` | null | true | known pattern; not fetched (CGU art. 8 forbids AI extraction) |
| Carrefour | gsa | `https://www.carrefour.fr/s?q={q}` | null | false | known pattern; not fetched (403, research C) |
| Fnac | gsa | `https://www.fnac.com/SearchResult/ResultList.aspx?Search={q}` | null | false | known pattern; not fetched (403) |
| Cultura | gsa | `https://www.cultura.com/search/results?search_query={q}` | null | false | known pattern; not fetched (403, DataDome) |
| Micromania | gsa | `https://www.micromania.fr/search?q={q}` | null | false | known pattern (Salesforce Commerce default); not fetched (challenge page) |
| Smyths Toys | gsa | `https://www.smythstoys.com/fr/fr-fr/search/?text={q}` | null | false | known pattern (SAP Commerce default); not fetched (bot wall) |
| Cdiscount | gsa | `https://www.cdiscount.com/search/10/{q}.html` | null | false | known pattern; not fetched (Poké Stock blocked) |
| Amazon | gsa | `https://www.amazon.fr/s?k={q}` | null | false | known pattern; not fetched |
| Cardmarket, eBay, Vinted, Leboncoin (`singles`) | — | `…/Products/Search?searchString={q}`, `ebay.fr/sch/i.html?_nkw={q}`, `vinted.fr/catalog?search_text={q}`, `leboncoin.fr/recherche?text={q}` | null | false | Cardmarket: existing app link (SPEC §8); others: known patterns, not fetched |

- `readable` follows research B §1: « polite read » means true; « link only » or « test once » means false.
- **Manual fetches:** six home pages, each fetched once, with no retry. The user agent was generic and no personal data was sent. They were Leclerc, Ludum, Philibert, UltraJeux, Investcollect and Play-in (307, not followed).
- **Left out:**
  - JouéClub: its robots.txt has `anthropic-ai: Disallow /`, so I did not fetch it, and I don't know its search URL.
  - La Grande Récré: browser check.
  - King Jouet and Maxi Toys: robots.txt answers 403.
  - Investcollect: search is Algolia JavaScript only, with no URL.
  - Play-in: redirect, pattern unknown.
  - Pokémon Center: bot wall, and no French search URL I could confirm.
  - Intermarché, Action and Lidl: store stock or no online sale.
- The owner can add these by hand, and the format accepts them.

## 4. Product page (`#/produit/:id`)

Order: photo, title, meta, « À venir » badge and date (« · en précommande », « · date non officielle »), then:
1. the cote and the line « En vente dès X € · toutes langues, tous états »;
2. the chart, then the stats and kv lines;
3. **« X € par booster »**: cote ÷ `sealed.boosters(p)`, shown only when nb > 1 and there is a cote. It links to `#/outil/booster?serie=<sid>`;
4. **Mon scellé**: the existing lot row, then, when the product is owned, **« J'ai vendu »**. That row calls `openSellSheet({ kind: 'sealed', ref, name, maxQty, unitCost })` from INV's `js/features/sell.js`, imported on tap. If the module is missing, a toast says so;
5. **Suivi**: « Suivre ce produit », or « Objectif 150,00 € · Suivi depuis le … », plus « En vente sous ton objectif · dès X € · toutes langues » when `low ≤ target`, plus the note. Tapping opens a sheet:
   - « Objectif de prix (€) » accepts « 12,50 », « 12.5 » and « 1 000 », and may be left empty;
   - « Note », up to 200 characters;
   - the hint shows « dès … », qualified, and the cote;
   - the error message is « Indique un objectif en euros (ex. 150,00), ou laisse le champ vide. »;
   - « Ne plus suivre » has « Annuler ».

   Saving calls `col.watchSet`. The star in the app bar still toggles the follow, and its toast « Produit suivi » has an « Objectif » action;
6. **Où acheter**, with ⓘ: `buyLinksHTML` with the query « Pokémon <type> <nom> » and Cardmarket from `sealed.cmUrl(p)`;
7. **Liens**: « Voir la sortie » (`#/sortie/<calendar entry id>`) and « Voir la série »;
8. the credit line.

**Product missing from the catalogue but present in the calendar.** CAL links ME07 products, for example `#/produit/924662`. Instead of « Produit introuvable », the page shows a short version:
- the calendar name, escaped;
- « Pas encore dans le catalogue Cardmarket de Cardex », the badge and the date;
- CAL's Cardmarket preorder price as « En précommande dès X € · toutes langues, tous états (vendeurs Cardmarket, <date>) »;
- Suivi, Où acheter and « Voir la sortie ».

**Calendar.** It goes through a lazy `import('../../data/calendar.js')` shared with Scellé:
- `load()`, `byCardmarket()` and `dateLabel()`, all optional. If the module is missing or offline, the pages show without dates.
- Upcoming means a calendar entry whose status is not `sorti`. As a fallback, a catalogue `rel` date after today also counts.
- CAL's `byCardmarket` leaves out products of sale events (Fnac 30ᵉ), which are already released. So with today's data, no catalogue product is « À venir ». The ME07 products are not in the catalogue yet, so their links open the short page.

## 5. Card page (`#/carte/:id`)
- The kv grid shows Moy. 7 j · Moy. 30 j · Hier. Below the price, a line reads « En vente dès **0,02 €** · toutes langues, tous états », and it is hidden for « prix toutes éditions ». The ⓘ sheet explains « dès » in full.
- A row « Acheter cette carte » (bag icon) opens a sheet with:
  - a line with the name, set and number;
  - Cardmarket: « Offres en français, Near Mint ou mieux » (filtered) and « Toutes les offres » (plain);
  - « Autres sites »: eBay, Vinted and Leboncoin, searching « <nom> <numéro imprimé> », for example « Pikachu 025/165 »;
  - the help line.
- The Cardmarket search uses the English name once TCGdex has given it, otherwise the French name, as before.

## 6. Tests (port 8815)

| Command | Result |
|---|---|
| `python -P tools/tests/ach_test.py --port 8815` | **12/12** in 6.6 s, with 1,067 requests logged and none to a shop |
| `python -P tools/shots.py --port 8815 --only ach --width 320,390,1280 --themes light,dark` | **216 captures, 0 problems** |
| same, `--width 390,1280` (earlier run, before CAL wrote `data/calendar.json`) | 144 captures; the 34 problems were all the 404 of the then-missing `data/calendar.json` |
| `python -P tools/tests/router_test.py --port 8815` | 201 PASS, 7 FAIL, then the run stops at 108c. None of the failures come from ACH files; see §8 |
| `python -P tools/tests/store_test.py --port 8815` | 16/16 |
| `python -P tools/tests/store_v3_test.py --port 8815` | 14/14 |
| `python -P tools/tests/data_test.py --port 8815` | 21/21 |
| `python -P tools/tests/sw_test.py --port 8815` | 11/12 on the first run (« données ?h= : séries hors ligne », the known flaky check), then **12/12** |
| `python -P tools/tests/wave1_test.py --port 8815` | 1 known failure: check 3 still expects `#/marche/envies` (INT) |
| `python -P tools/market/test_market.py --port 8815` | all pass |
| scratch smoke test (`scratchpad/ach/smoke.py`): 10–14 screens at 320, 390, 768 and 1280 px, light and dark | 0 horizontal overflow, 0 console errors once CAL's files existed, 0 shop requests |

`ach_test.py` checks:
1. **`data/shops.json`:**
   - each pattern is https with a single `{q}`;
   - no affiliate or tracking parameter (Amazon `tag`, Awin `awc`, eBay `mkcid`/`campid`, CJ, Impact, `utm_*`…);
   - groups are known, ids are unique, `checked` is a date or null, `readable` is a boolean;
   - Cardmarket, eBay, Vinted and Leboncoin are present.
2. **`buyLinksHTML` for sealed products, with an injected query** (`"><img onerror>`, `</a><script>`, `javascript:`, `&`, `’`):
   - no element is injected and nothing runs;
   - every href is https and the query is encoded in it (it contains no `<` or `"`);
   - each link has `target="_blank"` and `rel="noopener noreferrer"`, and its accessible name mentions the new tab;
   - the groups (Officiel, empty, is hidden) and the help line are right;
   - a trapped `cardmarket` argument is replaced by the built search, and a valid one is kept.
3. **`buyLinksHTML` for cards:**
   - filtered url = plain url + `&language=2&minCondition=2`, and the plain fallback is present;
   - eBay, Vinted and Leboncoin get « Pikachu%20025%2F165 »;
   - without a `cardmarket` argument, both links are built;
   - `cmFiltered('javascript:…')` gives '';
   - `&`, `=` and `#` are encoded.
4. **A trapped `data/shops.json`** (served by the test server): http, `javascript:`, `data:`, no `{q}`, unknown group, duplicates and non-objects are all dropped, and names are escaped. **A missing file**: `load()` gives null, the two Cardmarket links remain, and the offline line and help line show.
5. **« À venir » with a test calendar module** (the §5.1 contract):
   - the catalogue row reads « À venir · 6 févr. 2027 » and so does its accessible name;
   - every « dès » line matches `dès X € · toutes langues`;
   - a `sorti` product has no label;
   - the product page shows the badge, the date and `#/sortie/me07-etb`;
   - the short page for 924662 shows the escaped name, the date, the status, the confidence, the links and Suivi.
6. **« À venir » with CAL's real module** and a test `data/calendar.json`: the row equals `'À venir · ' + calendar.dateLabel(entry)`.
7. **Suivi round trip:**
   - « abc » is refused and nothing is saved;
   - « 12,50 » plus the note `Pour Noël <b>x</b>` gives `watchGet` → `{target: 12.5, note: 'Pour Noël <b>x</b>'}`;
   - the row reads « Objectif 12,50 € », the note stays text, and the star is pressed;
   - when the sheet reopens, its fields show « 12,50 » and the note;
   - « 1 000 » is read as 1000 and the row says « En vente sous ton objectif · dès … · toutes langues »;
   - an empty objective clears it to null, and the row reads « Suivi, sans objectif de prix »;
   - « Ne plus suivre » leaves the product unfollowed and the star unpressed.
8. **« J'ai vendu »:**
   - not owned: no button;
   - `sealedSet(qty 2, cost 50)`: the button appears, and `openSellSheet` (a test module) receives `{kind:'sealed', ref, name, maxQty:2, unitCost:50}`;
   - lot removed: the button goes away;
   - with INV's real module, the sale sheet opens.
9. **Card page:** the « dès » line is qualified, the kv grid has 3 cells, and the sheet has 5 links (filtered and plain Cardmarket, then eBay, Vinted and Leboncoin with « Pikachu 025/165 »), all with target and rel.
10. **Offline:** with `sealed.json` returning 503, Scellé shows « Catalogue indisponible » and the product page shows « Fiche indisponible ». Once the file is back, « Réessayer » restores the page.
11. **Star after the same product address is reopened:** the star follows the follow (regression for §7.8).
12. **Request log:** across all pages, no request goes to any host of `shops.json`, cardmarket.com, ebay.fr, vinted.fr or leboncoin.fr.

`tools/shotsteps/ach.json` covers:
- Scellé: the catalogue, `type=etb`, a search, the empty state, ⓘ, and the old `vue=pistes`;
- Envies and its ⓘ;
- the product page, « Où acheter » and its ⓘ, the Suivi sheet before and after saving, an owned product and the INV sell sheet;
- « introuvable »;
- the card page, the buy sheet and the price ⓘ.

Screenshots I looked at:
- Scellé at 320, 390 and 1280 px, light and dark: the cover bug is fixed and « dès » is never cut;
- the ⓘ sheet;
- Envies with two wishes at 320 px;
- the product page at 390 and 1280 px (top, Où acheter, Suivi sheet, saved follow, owned with « J'ai vendu », the INV sale sheet);
- the short page for ME07 at 390 px, light and dark;
- the card page, its buy sheet and its price ⓘ;
- `#/sortie/me07` (CAL).

## 7. Decisions the spec did not take
1. **Scellé rows** keep the cote (trend) at the end, so the price sort stays consistent, and add « dès X € · toutes langues » on its own line. « À venir · date » replaces the year.
2. **« À venir »** also covers a catalogue `rel` date after today when no calendar entry exists.
3. **The short product page** for calendar products missing from the catalogue (§4), rather than « Produit introuvable ».
4. **The card page** replaces « Voir sur Cardmarket » with « Acheter cette carte ». The sheet keeps the plain Cardmarket link, so nothing is lost. The « Prix bas » cell becomes a qualified line.
5. **Queries:** sealed products use « Pokémon <type> <nom> » (dash and brackets removed); cards use « <nom> <numéro imprimé> ». Cardmarket keeps its own search by the English name.
6. **`shops[].for` is `sealed` only.** Single cards use `singles`. A shop whose `for` contains `card` would also appear in the card sheet.
7. **« X € par booster »** uses the cote. It is hidden for single boosters (nb 1) and when there is no cote.
8. **Star bug, already in the code before.** When main.js reopens the same product address without calling the view, the view's signal is aborted, so `updateAction` was ignored and the star no longer followed the follow. `produit.js` now uses the same rule as the card page: a product page that is still shown keeps control of its bar.
9. **« Ne plus suivre »** offers « Annuler », which restores the objective and the note. The follow date becomes today, because that is how `watchSet` creates a follow.
10. **The suggested alert maximum** on the card page (`suggestOf`, 90 % of the « dès » price) is unchanged. It can be very low on cheap cards (« Me prévenir sous 0,01 € »).

## 8. Requests to other owners
- **INT, `tools/tests/router_test.py`.** None of these failures come from ACH files:
  - 103 expects the title « Sortie · Cardex », but CAL's page now says « Extension »;
  - 108 expects the phase-A stubs (« Bientôt disponible », Portefeuille's ⓘ titled « Mon scellé »), which CAL and INV have replaced;
  - **108c/108d** click the Indices stub's « Voir les pistes » and expect `#/acheter/scelle?vue=pistes` with `.mk-pistes`. The pistes are now in Investir (INV), and Acheter › Scellé has no `vue` any more. The `wait_for_selector` timeout at 108c stops the run, so **108e–108g and 109 did not run**.
- **INT, `tools/shotsteps/nav.json` and `V-MKT.json`.** `nav-acheter-pistes` (`#/acheter/scelle?vue=pistes`) now shows the catalogue and cleans the address. The `mkt-pistes*` steps can be retired.
- **INT, `tools/tests/wave1_test.py` check 3** (known; see the NAV, STATE and MK2 reports).
- **INT, `sw.js`.** `python -P tools/release.py --check` says « sw.js n'est pas à jour ». The shell files changed (all agents), so this is for the release step at integration.
- **MK2 or INT, `js/data/sealed.js`.**
  - `sortOptions()` still labels `mult` « Plus-value depuis le premier prix ». Acheter › Scellé shows « Évolution depuis le premier prix » instead, but other callers would see the old label.
  - The pistes texts in `ideas()` (« à surveiller avant d'acheter », « une occasion pour certains, un signal d'alerte pour d'autres ») are now shown by INV in Indices. Check them against §1.8.
- **INT, `js/state/wishes.js`.** Wish notifications could add « toutes langues, tous états » to the price (§1.8). The file is not mine.
- **The owner, by hand:**
  - open one filtered Cardmarket link, for example `https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString=Pikachu&language=2&minCondition=2`, and check whether the French and Near Mint filters hold;
  - check the patterns whose `checked` is null by opening one link of each;
  - add JouéClub, La Grande Récré, King Jouet and Pokémon Center once their search URLs are known.

## 9. Limitations
- Cardex never reads the shops, so « Où acheter » gives links only, with no price or stock. That is the step-1 design; Poké Stock comes in step 3.
- 10 of the 13 shop patterns, and those of eBay, Vinted and Leboncoin, come from known site conventions and were not seen working (`checked: null`).
- The Cardmarket filter may not apply (§2). The plain link is the fallback.
- No product in today's catalogue is « À venir »: the ME07 products are not in the cached Cardmarket catalogue yet. When they arrive, the catalogue rows will show the label by themselves.
- In development, a missing `js/data/calendar.js` or `data/calendar.json` gives one 404 per Scellé or product view; both exist now. In production, net.js reads the manifest and makes no request for a file that is absent.
