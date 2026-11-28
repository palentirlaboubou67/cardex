# Cardex v3, step 1 — contract for every agent

Step 1 = everything in `docs/v3/PLAN.md` §5 « Étape 1 » (no server): new tabs **Acheter** and **Investir**, the release
calendar, the first investor tools, best-price wording and links. Steps 2–4 (server, push, stock, store reports) are
**out of scope**: build nothing for them except the hooks named here.

This file wins over everything else. When it is silent, `docs/refonte/SPEC.md` (the overhaul contract, still valid for
the existing app: §1 rules, §3.1 view contract, §4 design system, §5 module APIs, §8 price wording) and
`docs/refonte/WAVE1.md` §5 (how-to for view owners) apply. Research behind this step: `docs/v3/recherches/A…E`.

## 0. What the user asked (French, verbatim, 28/11/2026)

« faudrait donner un acces a un bot qui tiens au courant quand des entree de stock arrive en magasin physique et en
ligne les future collection qui arrive cartes coffreet et tout sous forme d'un calendrier je veux une appli pour suivre
ca collection et aidez les utilisateur a trouver ce qu'il cherchent au meilleur prix ca cest pour les collectionneur et
un aspect plus speculation pour ce qiu investissent avec tout les outil utiles pour eux afin qu'il sois bien aider dans
leur investissement »

Decisions: friends first, public later (build so it can open later) · alerts will be Cardex notifications (step 2) ·
the stock bot runs on the owner's PC (step 3) · in-store stock = user reports + retailer sites (step 4).

## 1. Ground rules (in addition to refonte SPEC §1)

1. Stack unchanged: static PWA, vanilla ES modules, **no build step, no npm, no Node**. Python 3.12 (`python -P`),
   Playwright/Chromium for tests. Builders that run in GitHub Actions are **stdlib-only**.
2. **No git state changes** (no commit, checkout, stash, reset, rebase, push). The orchestrator commits.
3. **File ownership** (§2): only edit files you own. Need a change elsewhere → "Requests to other owners" in your report.
4. **Own local port** (given in your task). Serve the repo root with `python -P -m http.server <port>` (or the
   existing test servers); never 8765, never another agent's port.
5. UI copy: French, tutoiement, sentence case, no "!", no emoji (refonte SPEC §1.5, FINAL-design §9 rules).
6. **Network etiquette.**
   - **Never read shop websites from code** (no scraping, no stock or price fetch from shops, from CI or from the app).
     Building a search link the user clicks is fine. At most one manual fetch of a shop's home page per agent to learn
     its search URL; never retry a 403 or a bot wall.
   - **Cardmarket files: do not download.** Use the local cache (`.cache/mk/`) and `python -P tools/build_market.py --offline`.
   - TPCi press RSS (`https://pokemon.gamespress.com/fr/News/RSS`): at most 2 fetches per agent, with ETag.
   - TCGdex ≤ 4 requests/s with back-off. Do not fetch Pokécardex, Pokébip, PokeBeach (they reserve text and data mining).
   - Never put personal information in a request.
7. Quality bar: test what you build in Chromium at 390×844 and 1280×800, light and dark; no console error; no
   horizontal overflow; look at your screenshots. Existing tests must keep passing (`tools/tests/*.py`,
   `tools/market/test_market.py`).
8. **Wording rules for money** (applies to every screen):
   - Never present anything as investment advice. Forbidden words: « placement », « rendement garanti », « investis »,
     « achète », « vends » as advice, « bon plan », « opportunité », buy/sell signals, scores of "potential".
   - « Évolution » (not « Rendement ») for gains. Every figure shows its date and source.
   - Card and sealed « dès X € » = Cardmarket `low`: always qualified « toutes langues, tous états » (short form in
     tight cells: « dès X € · toutes langues »; full sentence in the ⓘ sheet).
   - « prix constaté » for observed shop prices, « prix public indicatif » for list prices. Never « prix conseillé ».
   - Disclaimer (exact text, Investir ⓘ sheet and bottom of every tool):
     « Les cotes et évolutions affichées sont indicatives : elles viennent de ventes passées sur Cardmarket et ne
     préjugent pas des prix futurs. Les cartes et produits scellés ne sont pas des produits financiers : leur valeur peut
     baisser fortement et leur revente n'est jamais garantie. Cardex ne donne aucun conseil en investissement ni
     recommandation d'achat ou de vente ; les règles fiscales présentées sont générales, vérifie sur impots.gouv.fr ou
     auprès d'un professionnel. »
9. Final report = your last message, and the same text in `docs/v3/progress/<CODE>.md`: files built, how you tested
   (commands + results), numbers, limitations, requests to other owners, decisions this spec did not take.

## 2. Ownership

Phase A runs first (NAV, STATE, MK2), phase B after it (CAL, ACH, INV), then INT.

```
NAV   js/core/router.js, js/main.js, index.html, js/core/icons.js, js/core/appbar.js (only if needed),
      css/base.css (only shared additions), sw.js (notificationclick URL only), js/components/ptabs.js (new, if used),
      js/views/collection.js (ptab row only), js/views/decks.js + js/views/deck.js (header, params, parent only),
      js/views/marche.js (deleted), js/views/acheter.js + js/views/investir.js (created as working containers),
      moves: js/views/marche/{envies,scelle}.js → js/views/acheter/, js/views/marche/{cotes,monscelle}.js →
      js/views/investir/{cotes,portefeuille}.js (moved unchanged except import paths), stubs:
      js/views/acheter/sorties.js, js/views/investir/{indices,outils}.js, js/views/sortie.js, js/views/outil.js,
      css/views/{acheter,investir,sorties,outil}.css (placeholders; marche.css split or shared, NAV decides),
      tools/tests/router_test.py, tools/shotsteps/nav.json
STATE js/state/collection.js, js/state/prefs.js, tools/tests/store_test.py (+ new tests), tools/tests/f2/* if needed
MK2   tools/build_market.py, tools/market/*, data/market/* (format additions §4.4), js/data/sealed.js,
      data/refs/prix.json (new), tools/market/test_market.py
CAL   tools/build_calendar.py, tools/calendar/* (new), data/calendar.json, data/calendar/* , calendar.ics,
      js/data/calendar.js, js/views/acheter/sorties.js, js/views/sortie.js (+ js/views/sortie/*),
      css/views/sorties.css, tools/tests/calendar_test.py, tools/shotsteps/cal.json
ACH   js/views/acheter.js, js/views/acheter/{scelle,envies}.js, js/views/produit.js, js/views/carte.js
      (+ js/views/carte/*), js/components/wheretobuy.js (new), data/shops.json (new), css/views/acheter.css,
      css/views/carte.css, css/views/marche.css (if kept shared, ACH owns it in phase B), tools/shotsteps/ach.json
INV   js/views/investir.js, js/views/investir/*, js/views/outil.js (+ js/views/outil/*), js/features/invest.js (new),
      js/features/sell.js (new), data/invest/refs.json (new), css/views/investir.css, css/views/outil.css,
      tools/tests/invest_test.py, tools/shotsteps/inv.json
INT   anything, minimal edits only; .github/workflows/site.yml; LISEZMOI.md; this file's changelog; docs/v3/ÉTAPE1.md
```

## 3. Navigation (NAV)

Tabs, in this order (bottom bar; rail ≥ 900 px):
`collection` Collection · `series` Séries · `scan` Scanner · `buy` Acheter (shopping-bag icon) · `invest` Investir
(the current trending-up « market » icon). The Marché and Decks tabs disappear.

| Route | View | Tab | Parent (deep link) | Params |
|---|---|---|---|---|
| `#/collection/cartes\|pokedex\|doubles\|succes\|decks` | `collection` / `decks` for `decks` | collection | — | decks: `periode=actuelle\|passees`, `saison`, `q`, `filtre`, `tri` |
| `#/deck/:id` | `deck` | collection | `#/collection/decks` | |
| `#/acheter/sorties\|scelle\|envies` | `buy` | buy | — | sorties: `type`, `passees=1` · scelle: `q`, `type`, `tri`, `langue` |
| `#/sortie/:id` | `release` | buy | `#/acheter/sorties` | |
| `#/produit/:id` | `product` | stays in the current tab (like `card`) | `#/acheter/scelle` | `periode` |
| `#/investir/portefeuille\|indices\|cotes\|outils` | `invest` | invest | — | indices: `ere`, `type` |
| `#/outil/:id` (`frais`, `booster`, `fiscalite`) | `tool` | invest | `#/investir/outils` | booster: `serie` |

- Collection's primary tabs become Cartes · Pokédex · Doubles · Succès · Decks (the row may scroll horizontally on
  320 px, no overflow of the page). The decks view renders the same Collection tab row, then an Actuelle / Passées
  segmented control. `#/collection/decks` is a tab root (no ←).
- **Redirects** (old links, bookmarks, stored stacks, notifications), query string kept unless stated:
  `#/marche/cotes` → `#/investir/cotes` · `#/marche/mon-scelle` → `#/investir/portefeuille` ·
  `#/marche/envies` and `#wishlist` → `#/acheter/envies` · `#/marche/scelle?vue=pistes…` → `#/investir/indices` ·
  `#/marche/scelle…` → `#/acheter/scelle…` (drop `vue`) · `#/decks/actuelle` → `#/collection/decks` ·
  `#/decks/passees` → `#/collection/decks?periode=passees`. Stacks saved in sessionStorage with old routes are mapped
  or dropped, never crash.
- Containers `acheter.js` and `investir.js` follow the `marche.js` pattern (one section per sub-tab kept in the DOM,
  sub-module API `{mount(box, ctx), show(r), resume?(r), hide?(), onChange?(events, visible), info() → {title, body},
  actions?(), href?()}`, `ctx = {refreshTabs, refreshBar, signal}`). Sub-tabs: Acheter = Sorties · Scellé · Envies
  (root `#/acheter/sorties`); Investir = Portefeuille · Indices · Cotes · Outils (root `#/investir/portefeuille`).
- **Badges.** The envie-in-range badge (event `cardex:badge`) moves to the Acheter tab and the Envies sub-tab. A second
  source: `js/data/calendar.js` `unseen()` (§5.1) → dot on the Sorties sub-tab and on the Acheter tab
  (sr text « nouvelle sortie annoncée »). NAV exposes it as `setTabBadge(tab, key, on, srText)` in main.js (several
  keys per tab, dot shown if any) and documents it; CAL calls it.
- `sw.js` notificationclick opens `./#/acheter/envies`.
- Titles: Acheter, Investir, Sortie, Outil. View names in `FILES`/`TITLES`/`CSS_OF`/`IMG_VIEWS` updated.
- NAV moves the existing sub-modules so the app works at the end of phase A with the new tabs (Scellé pistes still
  inside `acheter/scelle.js` until INV moves them; the stubs show an empty state « Bientôt disponible »).

## 4. Data contracts

### 4.1 `data/calendar.json` (CAL, committed, rebuilt daily in CI)
```json
{"v":1,"built":"2026-11-28T04:20:00Z",
 "entries":[{"id":"me07-etb","parent":"me07","name":{"fr":"Coffret Dresseur d'élite Méga-Évolution – Poings Fluides","en":"…"},
   "type":"etb","region":"fr","date":{"value":"2027-02-06","precision":"day","label":null},
   "extraDates":{"prerelease":"2027-01-23"},"status":"annonce","confidence":"officiel",
   "msrp":{"eur":null},"sources":[{"url":"https://…","kind":"officiel","seen":"2026-11-19"}],
   "links":{"tcgdexSet":null,"cardmarketExpansion":6974,"cardmarket":[924662]},
   "precommandeCardmarket":"2026-11-26","auto":false,"updated":"2026-11-28"}],
 "events":[{"seq":1,"at":"2026-11-19","id":"me07","kind":"annonce"}]}
```
- `type` ∈ sealed kinds (`box halfbox etb bundle prerelease tin blister booster deck kit coffret case`) plus `set`,
  `event`, `promo`. `status` ∈ `annonce precommande sorti`. `confidence` ∈ `officiel revendeur rumeur marketplace`.
- `date.precision` ∈ `day month quarter year none`; value `YYYY-MM-DD`, `YYYY-MM`, `YYYY-Qn`, `YYYY` or null; `label`
  free text (« printemps 2027 »). Sort by the earliest possible day; `none` last.
- `msrp.eur` only when a source states it. No estimates in the calendar (the UI may show `data/refs/prix.json`
  figures for the type, labelled as such).
- `events`: monotonic `seq`, kinds `annonce precommande date sortie`, last 200 kept.
- Sources of truth: `data/calendar/manual.json` (hand-kept entries and overrides, committed) + `data/calendar/auto.json`
  (detector state: RSS GUIDs seen, Cardmarket expansions/products first seen, preorder dates, previous dates, event
  log; committed). The builder merges them; manual fields always win; the builder never deletes a manual entry.
- Detectors (research A §3): TPCi press RSS (new item about the JCC → official entry or candidate, date parsed from
  French text); Cardmarket nonsingles diff from the cached catalogue (new `int` expansion or product → `marketplace`
  entry « date pas encore connue », Asian and US-only lines filtered); price guide first non-null `low` for a linked
  upcoming product → `precommande` event; set present in `data/sets.json` (or TCGdex `/v2/fr/sets/<id>` checked at most
  once a day within 7 days of its date) → `sorti`. A date change → `date` event.
- Seed `manual.json` with the verified entries of research A §2 (Poings Fluides ME07 and its products, avant-premières
  23/01/2027, Fnac 30ᵉ anniversaire coffrets 09/12/2026, Collection Tournoi Premium Méga-Rayquaza-ex « printemps
  2027 », Règne Delta ME06 06/11/2026 as `sorti`; the McDonald's Happy Meal only if a primary or press source confirms
  it, else `rumeur`). Do not add items announced only for the US or Japan.
- `calendar.ics` at the repo root (RFC 5545, CRLF, all-day `VALUE=DATE` events for `day` precision only, stable
  `UID:<id>@cardex`, French SUMMARY, DESCRIPTION with status, confidence and the first source, `X-WR-CALNAME:Cardex –
  sorties`). Upcoming entries plus the last 60 days.
- `tools/build_calendar.py [--offline] [--no-rss]`: exit 0 written, 2 nothing written (source broken, previous files
  kept), never shrinks `auto.json` history. `--offline` = no network at all (tests, local).

### 4.2 `data/shops.json` (ACH, committed, hand-kept)
```json
{"v":1,"groups":[{"id":"tcg","label":"Boutiques spécialisées"},{"id":"gsa","label":"Grandes enseignes"},{"id":"off","label":"Officiel"}],
 "shops":[{"id":"leclerc","name":"E.Leclerc","group":"gsa","for":["sealed"],"search":"https://www.e.leclerc/recherche?q={q}",
   "checked":"2026-11-28","readable":true}],
 "singles":[{"id":"cardmarket","name":"Cardmarket","search":"…{q}…"},{"id":"ebay","name":"eBay"},{"id":"vinted","name":"Vinted"},{"id":"leboncoin","name":"Leboncoin"}]}
```
`readable` = the Poké Stock bot may read it in step 3 (research B §1 « polite read »). `checked` = search URL pattern
seen working (date) or null. Links open with `target="_blank" rel="noopener noreferrer"`. No affiliate parameters.

### 4.3 `data/invest/refs.json` (INV, committed, hand-kept, every value with `src` URL and `verified` bool)
Livret A rate history (at least from 2023, current 1,7 % from 01/08/2026 to 31/01/2027), INSEE CPI monthly index
(base 2015 or 2025, say which) from 2023, Cardmarket private-seller fee rule, eBay.fr and Vinted seller fees, La Poste
tables 2026 and from 01/01/2027 (research E §4), tax parameters (taxe forfaitaire 6 % + CRDS 0,5 %, 5 000 € threshold,
plus-values 19 % + prélèvements sociaux **verify 17,2 % vs 18,6 %**, abattement 5 %/year after the 2nd year, DAC7 30
sales / 2 000 €). Unverified values are used but the UI says « taux indicatif, à vérifier ».

### 4.4 Market additions (MK2)
- `sealed.json` products gain `nb` (boosters in the product: display 36, half box 18, ETB 9, bundle 6, tripack 3, mini
  tin 2, blister by name, else null) and `fs` (`dateAdded` from the Cardmarket catalogue, `YYYY-MM-DD`, or null).
- `data/market/histx/<shard>.json` (committed, appended daily from now, no backfill): `{"d":[…],"a1":{"id":[cents…]},
  "lo":{"id":[cents…]}}` same sharding as `hist/`, daily points kept 400 days (compaction later).
- `data/market/index.json` (committed, rebuilt daily): sealed index by era (`bloc` of the product's set in
  `data/sets.json`) and type group (`all`, `box`, `etb`), base 100 on the first hist date, chained geometric mean of
  price relatives of products present on both dates, `l=int` only, excluding cases, single boosters and frozen trends
  (unchanged > 30 days at that date). `{"v":1,"base":"2024-12-30","eras":{"sv":{"name":"Écarlate et Violet",
  "all":{"d":[…],"v":[…],"n":[…]}}}}` (`n` = products counted). Eras with fewer than 5 products are dropped.
- `data/refs/prix.json` (hand-kept): per kind, `pp` (prix public indicatif) and `constate` (observed shop price) with
  sources and dates (research A §2 ME06 figures and research E §3; they disagree — keep both, labelled).
- `js/data/sealed.js` gains: `index()` → index.json, `prixRefs()` → prix.json, `boosters(product)` → nb, and keeps its
  current API. Readers tolerate missing new files (old deploys).

### 4.5 State additions (STATE) — schema v3 inside `cardex.collection.v1`, migration v2 → v3 pure, tested
```js
// follows with a target and a note (watchList() / watching() / toggleWatch() unchanged for callers)
watchGet(id) → { since: 'YYYY-MM-DD', target: euros | null, note: string } | null
watchSet(id, { target, note })                 // creates the follow if absent; emits { type: 'watch', id }
// sales journal (in the export, validated on import)
salesAll() → [{ id, at: 'YYYY-MM-DD', kind: 'sealed' | 'card', ref, finish?, name, qty, price /* € received, total */,
                fees, ship, platform: 'cardmarket'|'ebay'|'vinted'|'leboncoin'|'main-propre'|'autre', cost /* € paid for the sold units */ }]
saleAdd(entry) → id;  saleUpdate(id, patch);  saleDel(id)          // emit { type: 'sales' }
sellSealed(productId, { qty, price, fees, ship, platform, at }) → saleId
//   atomically: lowers the owned qty, moves cost × qty/owned into the sale's `cost`, records the sale
```
Prefs keys added (prefs.js, documented): `calFollow` (array of calendar ids), `calSeen` (last event seq seen),
`calType` (last filter), `investEra`, `toolInputs` (last calculator inputs, per tool). Prefs are not exported.

## 5. Module APIs

### 5.1 `js/data/calendar.js` (CAL)
```js
export async function load() → { entries, events, built }            // data/calendar.json via net.data()
export function entry(id) → entry | undefined                        // after load()
export function children(id) → [entry…]                              // products of a set entry
export function byCardmarket(idProduct) → entry | undefined
export function dateLabel(entry) → '6 févr. 2027' | 'février 2027' | '2ᵉ trimestre 2027' | 'printemps 2027' | 'date à venir'
export function unseen() → number                                     // events newer than prefs.calSeen: every 'annonce', plus others for followed ids
export function markSeen() {}
export function follow(id, on) {}  export const followed = id => bool  // prefs.calFollow
export function icsFor(entry) → string                                // one-event .ics for « Ajouter à mon agenda »
export const FEED = 'calendar.ics'                                     // webcal:// + location.host + path
```

### 5.2 `js/features/invest.js` (INV, pure functions, unit-tested)
`xirr(flows /* [{d, v}] */)`, `annualized(value, cost, days)`, `livretA(flows, rates, until)`,
`deflate(value, cpiFrom, cpiTo)`, `netResale(value, feeRule, ship)`, `perBooster(product)`,
`taxCompare({ price, cost, since, at, nature /* 'collection'|'meuble' */ }, refs)` → `{ exempt, forfait, plusValues, abattement }`,
`dac7(sales, year, refs)` → per platform `{ count, total, reached }`.
`js/features/sell.js`: `openSellSheet({ kind, ref, name, maxQty, unitCost, finish? })` → Promise<saleId | null>
(used by the product page and the portfolio).

### 5.3 `js/components/wheretobuy.js` (ACH)
`buyLinksHTML({ kind: 'sealed' | 'card', query, cardmarket /* url */ })` → Safe (grouped rows of links).
Cardmarket filtered link for cards (French, NM and better): build it from research B §3; Cardmarket blocks automated
checks, so mark it « à vérifier à la main » in your report and keep the plain search link as the fallback.

## 6. Screens (short wireframes; design system = refonte SPEC §4, same components)

- **Acheter › Sorties** (CAL): summary line (« Prochaine sortie : Poings Fluides · 6 févr. 2027 »), type chips (Tout,
  Extensions, Coffrets, Événements), list grouped by month (`none` precision under « Date à venir »), each row: set
  logo or type pictogram, French name, date label, status badge, confidence when not official, « dès X € (vendeurs
  Cardmarket) » when a linked product has a price. « Sorties passées » toggle. App-bar action: « S'abonner »
  (sheet: webcal link for iPhone, Google Agenda link for Android, copy URL). Opening the tab marks events seen.
- **Sortie** (`#/sortie/:id`, CAL): title, dates (sortie, avant-premières), status and confidence, products of the set
  (each links to `#/produit/<cardmarket id>` when known), prix public if stated (else the `refs/prix.json` figure for
  the type, labelled), Cardmarket preorder price with date, sources (links), « Suivre » toggle, « Ajouter à mon agenda ».
- **Acheter › Scellé** (ACH): the current catalogue without the pistes; « dès X € · toutes langues »; products whose
  calendar entry is not `sorti` show « À venir · 6 févr. 2027 ».
- **Acheter › Envies** (ACH): unchanged except wording (« dès X € · toutes langues, tous états » for the alert price).
- **Produit** (ACH): adds « Où acheter » (Cardmarket + shop search links by group, one line « Vérifie le prix et le
  stock sur le site »), « Suivre » with objectif de prix and note (sheet), « J'ai vendu » when owned
  (`openSellSheet`), the calendar date when not yet released, « X € par booster » with a link to `#/outil/booster`.
- **Carte** (ACH): price cell wording; « Acheter cette carte » row → sheet with the single-card links (Cardmarket
  filtered, eBay, Vinted, Leboncoin search with « <nom> <numéro> »).
- **Investir › Portefeuille** (INV): summary header (valeur, investi, évolution € and %), then rows: évolution
  annualisée (only when the oldest lot is ≥ 365 days old, else « après un an de détention »), « Sur un Livret A : X € »,
  « En euros constants : X € », « Valeur nette après frais de revente : X € », collection cards value (link to
  Collection). Owned products list (value, cost, évolution, « Vendu » action, edit lot), Ventes (journal, totals per
  year, évolution réalisée), Suivis (objectif, « sous ton objectif », « plus bas depuis le … », « ±X % en 7 jours »;
  in-app only in step 1). Old TCGplayer leftovers row kept.
- **Investir › Indices** (INV): chart per era (`lineChart`), type segmented control (Tous, Displays, Coffrets Dresseur
  d'élite), table of eras (since base, 30 days), ⓘ method and the sparse-data note (one point in 12/2024, one in 06/2026,
  daily since 09/09/2026); below, the « Pistes » sections moved from Scellé (wording: « pistes, pas des conseils »).
- **Investir › Cotes** (INV): the current Cotes section, wording « Évolution ».
- **Investir › Outils** (INV): rows Frais de vente, Prix par booster, Fiscalité. `#/outil/frais`: price, platform,
  shipping method (table by date), shipping paid by the buyer, packaging → net received and effective fee.
  `#/outil/booster`: pick a set → its products with price, boosters, € per booster, × prix constaté, sorted.
  `#/outil/fiscalite`: sale price, purchase price or « inconnu », dates, nature (with an ⓘ on what an objet de
  collection is) → exemption test, taxe forfaitaire vs plus-values with abattement, and the DAC7 counter per platform
  from the sales journal. Links to the official pages. Disclaimer at the bottom of every tool.
- Every new screen: ⓘ info sheet, empty state, offline state, skeletons, first content ≤ 260 px from the top on tab
  roots, 44 px targets, accessible names, `content-visibility` on repeated rows.

## 7. Acceptance (INT checks)

- All existing tests pass; new tests pass: `tools/tests/calendar_test.py`, `tools/tests/invest_test.py`, store v3
  tests, router scenarios with the new tabs and every redirect of §3.
- Every route of §3 at 320, 390, 768, 1280 px, light and dark: no console error, no horizontal overflow, ← on every
  non-root route, Back returns with scroll, reload restores route and filters.
- `python -P tools/build_calendar.py --offline` and `python -P tools/build_market.py --offline` rebuild without
  network; `python -P tools/release.py --check` style checks unchanged.
- No request to any shop domain from the app or the builders (check the Playwright request log).
- Wording rules §1.8 respected on every screen (INT greps the forbidden words).

## Changelog
(INT and the orchestrator add what moved here.)

Changes made by the phase A and B owners, their reviews and INT (28/11/2026). The sections above stay the contract;
this list says what moved and which decisions were taken. Reports: `docs/v3/progress/*.md`; state, test results and
limits: `docs/v3/ÉTAPE1.md`.

**§1.8 Wording**
- Disclaimer: the §1.8 text word for word, with **typographic apostrophes** (« n’est », « d’achat », « d’un »), like
  the rest of the app. One copy: `DISCLAIMER` in `js/features/invest.js` (re-exported by `js/views/investir/outils.js`);
  `router_test.py` 108/108b and `invest_test.py` compare against it. It closes every Investir ⓘ sheet (`.iv-disc`) and
  the bottom of Investir › Outils and of every tool (`.tl-disc`).
- « Plus-value » stays only as the legal name of the tax regime (Fiscalité). `js/data/sealed.js` `ideas()` texts and
  `sortOptions()` are neutral at the source (« Les plus fortes évolutions », « Évolution depuis le premier prix »;
  no « demande tient », « à surveiller avant d’acheter », « occasion »); Indices still rewrites them (no-op now).
- Objective of a followed product, two rules, two labels: the product page compares the cheapest Cardmarket offer
  (« En vente sous ton objectif · dès X € · toutes langues »), the portfolio compares the cote (« cote sous ton
  objectif »). Both ⓘ texts say which.
- Wish notifications (`js/state/wishes.js`): « Dès X € sur Cardmarket, toutes langues, tous états » and URL
  `./#/acheter/envies`.

**§2 Ownership and files**
- `tools/calendar/` has no `__init__.py` and its modules are `cal_*.py` (a `calendar` package would shadow the stdlib
  module that `email`/`urllib` import).
- `js/views/investir/refs.js` (INV) loads `data/invest/refs.json`; `js/features/invest.js` stays pure.
- `js/views/sortie/common.js` (CAL) and `js/views/outil/{frais,booster,fiscalite}.js` (INV) are sub-modules of their views.
- `css/views/marche.css` stays shared by Acheter, Investir, Sortie, Outil and the product page (`CSS_OF` loads it first).
- Shot steps: `V-MKT.json` ported to the new routes (`#v-buy`, `#v-invest`; the pistes steps removed, `inv.json` covers
  them); `shell.json` and `V-DECK.json` use the new routes (`shell.json` keeps `#wishlist` on purpose).
- `tools/release.py`: `data/manifest.json` skips `data/market/histx/` and `data/calendar/` (no screen reads them;
  722 entries instead of 1 051). They are still published.

**§3 Navigation**
- Decks: bar title « Collection »; the segmented control keeps the labels **« Méta actuelle / Saisons passées »**
  (spec: Actuelle / Passées) and is the first item of the chips row (first deck ≤ 260 px with the search open).
- Acheter › Scellé opens on the catalogue; the pistes moved to **Investir › Indices**; `vue` is gone
  (`#/marche/scelle?vue=pistes…` → `#/investir/indices`, any other `vue` is dropped from the address).
- `#/produit/:id` has no fixed tab (like the card page); deep link → Acheter › Scellé underneath. `#/outil/:id`
  accepts any `[\w-]+` id; an unknown one shows « Outil introuvable » and « Voir les outils ».
- Badges: keys `buy/envies` (main.js) and `buy/sorties` (CAL, `calendar.refreshBadge()` at idle and after
  `markSeen()`); `setTabBadge(tab, key, on, srText)` or the `cardex:tab-badge` event from non-view modules.
- Old stacks in sessionStorage and old history entries are mapped through `router.redirect()`; right after the update
  an old Decks stack costs one extra Back step (accepted).

**§4.1 Calendar**
- Additive fields: `cm {low, d}` (lowest offer of the entry's own products, from the guide), `note`,
  `extraDates.end`, `links.jp`, `msrp.src {name, url, seen}` (required with `msrp.eur`), `region: "int"` (« vu sur
  Cardmarket » entries). Dates may be written in French in `manual.json`.
- **Baseline rule** (first run, no `auto.json`): every product of the cached catalogue is recorded as seen; only a
  product added in the 30 days before the catalogue date, international, of an expansion unknown to `cm-map.json` or a
  catch-all one, and not already held by a manual entry, becomes an entry (2 on the real data). Baseline events = the
  annonces of upcoming top-level entries (dated by their first source) and the précommandes already open.
- Statuses: a passed day gives `sorti` only for `officiel` and `revendeur` (never a rumour); a « disponible
  aujourd’hui » press release gives `sorti`; children inherit date, sources and `sorti`; a detected set becomes
  `sorti` once `cm-map.json` maps its expansion to a set of `data/sets.json`. A rumour or marketplace entry whose date
  has passed shows « Non confirmée ». No précommande for event/promo families.
- `unseen()` without `calSeen` counts the last 30 days; `icsFor()` returns '' without a known day; `byCardmarket()`
  ignores sale/promo families. ICS: day precision only, rumours `STATUS:TENTATIVE`, `REFRESH-INTERVAL` P1D.
- The RSS feed is not a « broken source »: unreachable → warning, exit 0. Broken Cardmarket cache, invalid
  `manual.json`/`auto.json`, missing `sets.json`/`cm-map.json` → exit 2.
- Seed: McDonald's = `rumeur`, Fnac 30ᵉ = `revendeur`, Méga-Rayquaza = `officiel` (« printemps 2027 »), ME06 `sorti`
  with the Pokécardex prix publics. Not decided (see ÉTAPE1): expiry of dateless « vu sur Cardmarket » entries. Decided on
  29/11 (orchestrator): the US-only Pokémon Day 2027 collection is hidden (`{"id":"cm-923874","hidden":true}`);
  calendar_test.py builds its fixtures from manual.json without such hidden overrides. `*.ics text eol=crlf` added
  to .gitattributes so the checked-out calendar.ics keeps CRLF (RFC 5545).

**§4.2 Shops**
- `checked` for Ludum, Philibert and UltraJeux = the day the search pattern was read on the shop's home page (no
  results page opened); the other patterns are `null`. Filtered Cardmarket link = plain search + `&language=2&minCondition=2`,
  never opened (to check by hand); the plain link stays next to it.

**§4.4 Market**
- `histx` stores **`av`** (Cardmarket `avg`) next to `a1` and `lo`: the price guide has no `avg1` for sealed products,
  so `a1` stays empty. A missing column reads as all `null`.
- Index: outlier relatives dropped; « fewer than 5 products » = median `n` below 5; `box` includes half displays;
  `built` = last history date. Investir › Indices hides the 30-day change below 8 products and shows each series' own
  base date.
- `nb` goes beyond the list: single booster 1; ETB 8 or 10 before Écarlate et Violet; Pokémon Center / « Plus » ETBs,
  « Enhanced » displays and Japanese boxes `null`.
- `data/refs/prix.json`: keys = sealed kinds plus `tripack`; `pp` and `constate` both kept, each with its source.

**§4.5 State**
- **`cost` of a sealed lot is a unit price** (as before v3). `sellSealed` moves `unit × qty` into `sale.cost`; the lot
  keeps its unit price. Sales carry an optional `bought` (the lot's purchase date, for `taxCompare` and the realised
  évolution).
- Follow details live in `watchMeta` next to the `watch` id list (still readable by pre-v3 code); `since` of a follow
  migrated from v2 = the day of the document's `savedAt`. `watchSet` cannot set `since` (« Annuler » after « Ne plus
  suivre » restores the follow with today's date).
- `importText()` returns `salesSkipped` separately; Réglages and the import toast now count ventes.

**§5 APIs**
- `js/data/calendar.js` adds `refreshBadge()`, `loaded()`, `bounds()`, `sortKey()`, `isPast()`, `today()`,
  `feedUrls()`, `GROUPS`, `TYPES`. `js/components/wheretobuy.js` adds `load()`, `cmFiltered()`, `searchUrl()`.
  `js/features/sell.js` adds `parseEur()`; `openSellSheet` never rejects and allows one sale per sheet.
- `xirr`/`livretA` sign convention: v < 0 money paid, v > 0 money received; `livretA` returns the balance with the
  interest of completed quinzaines, ceiling ignored. `taxCompare` returns `gain, years, threshold, forfaitRate, pvRate`
  too. Social levies on plus-values: **17,2 %** (INV's reading of CSS L136-8 IV, to be confirmed by the owner).
- DAC7: one journal entry = one sale; amount = price − platform fees; only Cardmarket, eBay, Vinted, Leboncoin count.

**§6 Screens**
- Product page: short version for calendar products missing from the catalogue (`#/produit/924662`); « X € par
  booster » links to the booster tool only for an international product whose set is in the catalogue; one action per
  sheet (double tap) on « Mon scellé », « Retirer de mon scellé », « Suivi » and « Ne plus suivre ».
- Card page: « Voir sur Cardmarket » becomes « Acheter cette carte » (sheet: filtered and plain Cardmarket, eBay,
  Vinted, Leboncoin). The « Prix bas » cell becomes the qualified line « En vente dès X € · toutes langues, tous états ».
- Sorties: in « Tout », products released the same day as their set fold into the set row; set rows show no « dès »
  price; « Prochaine sortie » = next official upcoming set. Sortie: bar title « Sortie », type and set as subtitle.
- Shared touch targets (`css/base.css`): `.sect a` / `.sect .link` get a 44 px touch area; chart range buttons are
  at least 44 px wide.

**CI (`.github/workflows/site.yml`)**
- New step « Calendrier des sorties » after « Cotes Cardmarket » (same `deploy` condition): online on schedule or when
  « Télécharger » is ticked, `--offline` otherwise; exit 2 is a warning, any other non-zero code fails the job.
- « Données versionnées » also adds `data/market/histx data/market/index.json data/calendar.json data/calendar
  calendar.ics`; « Site » copies `calendar.ics` into `_site`.
- `.cache/cal` is **not** added to the Cardmarket `actions/cache` path: changing the path list changes the cache
  version, and the first push run would lose the Cardmarket cache (no deploy until the next scheduled run). Offline
  runs therefore skip the RSS feed, which is harmless (GUIDs already seen are in `auto.json`).
