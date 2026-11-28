# NAV — navigation and shell (v3 step 1, phase A)

Contract: `docs/v3/SPEC-ETAPE1.md` §3. Port 8811. State: done; the app works with the new tabs (Collection · Séries ·
Scanner · Acheter · Investir), every old feature is reachable, every old address is redirected.

## 1. Files

| File | What |
|---|---|
| `js/core/router.js` | `ROOT`/`TABS` = collection, series, scan, **buy** (`#/acheter/sorties`), **invest** (`#/investir/portefeuille`). Route table of §3 (`#/collection/decks` → view `decks`, tab collection, tab root; `#/deck/:id` parent `#/collection/decks`; `#/acheter/(sorties\|scelle\|envies)` → `buy`; `#/sortie/:id` → `release`, tab buy, parent `#/acheter/sorties`; `#/produit/:id` → `product`, tab **null** (stays in the tab it is opened from), deep-link parent `#/acheter/scelle`; `#/investir/(portefeuille\|indices\|cotes\|outils)` → `invest`; `#/outil/:id` (`[\w-]+`) → `tool`, tab invest, parent `#/investir/outils`). New `export function redirect(hash)` (regex table, query kept unless stated), applied in `start()`, `go()`, `openRoot()`, `onPop()` (typed hash **and** old history entries), `show()`. Old stacks in sessionStorage (`cardex.nav`) and old history states are migrated (§4). `LEGACY` removed (replaced by `redirect`). |
| `js/main.js` | `FILES`/`TITLES`/`CSS_OF`/`IMG_VIEWS` for `buy` (acheter), `invest` (investir), `release` (sortie), `tool` (outil); `decks` title « Collection ». `CSS_OF` values may be arrays (loaded in parallel, in order). **`setTabBadge(tab, key, on, srText)`**, `tabBadge(tab, key?)`, `refreshWishBadge()` (replaces `refreshMarketBadge`/`hasMarketAlert`), event `cardex:tab-badge`. Link clicks, SW `navigate` messages, `__cardex.open()` and the boot skeleton go through `redirect()`. Idle preload: collection, sets, scan, buy, invest, decks. Primary tab touched with the keyboard that leads to another view (Collection › Decks): focus goes to the same tab in the new view. `window.__cardex` gains `setTabBadge`, `tabBadge`, `refreshWishBadge`. |
| `index.html` | Tab bar: Collection, Séries, Scanner, **Acheter** (shopping bag, inline copy), **Investir** (the old trending-up « market » icon); `.bdg` + `.bdg-sr` on both new tabs. Meta description mentions the release calendar. |
| `js/core/icons.js` | Added `bag`, `calendar`, `calendar-plus`, `wallet`, `calculator`, `store`, `percent`, `receipt`, `tag`, `chart` (Lucide or Lucide-style, stroke 1.75 from `.i`). `market` and `decks` kept (used elsewhere). |
| `js/components/ptabs.js` (new) | `paintTabs(slot, items, current, label)` (draw once, patch in place: href, `aria-current`, dot; focus kept; current tab scrolled into view when the row scrolls, 320 px). `collectionTabs(slot, current)` = Cartes · Pokédex · Doubles · Succès · Decks, shared by `collection.js` and `decks.js`. `rememberHref(key, href)` / `collectionHref(key)`: the Decks tab reopens the last period, season, search and filters. |
| `js/views/collection.js` | Tab row = `collectionTabs()` (refreshed on `resume` too). Nothing else. |
| `js/views/decks.js` | Route `#/collection/decks`, period in `periode=passees` (absent = actuelle); Collection tab row, then the « Méta actuelle / Saisons passées » segmented control (links with `data-replace`) as the **first item of the chips row** (kept while loading and on the error screen); bar title « Collection »; `tabHref()` builds `#/collection/decks?periode=…`; the `pointerdown` warm-up now listens to links to `#/collection/decks`; keyboard focus stays on the segmented control after a period change. |
| `js/views/deck.js` | Only the « Manquantes dans tes envies » link → `#/acheter/envies` (parent is in the router). |
| `js/views/marche.js` | **Deleted.** |
| `js/views/acheter.js`, `js/views/investir.js` (new) | Containers on the `marche.js` pattern (§3 below). Section `.mk-view`, one `.mk-sec` per sub-tab kept in the DOM, bar title Acheter / Investir, ← only when stacked over another screen, ⓘ action = `info()` of the section (Investir appends the §1.8 disclaimer to every ⓘ sheet). |
| `js/views/acheter/{scelle,envies}.js`, `js/views/investir/{cotes,portefeuille}.js` | Moved from `js/views/marche/{scelle,envies,cotes,monscelle}.js` (import paths unchanged: same depth). Changes, all needed for the app to work: own addresses (`href()` regexes and builders, « Tout voir » links) → new routes; Portefeuille's « Parcourir le catalogue » → `#/acheter/scelle` **without** `data-replace` (cross-tab link: main.js switches tab); Envies says « l’onglet Acheter porte un point » and gets `dot: () => inRange`; Scellé: **catalogue is now the default**, Pistes = `vue=pistes` (button order Catalogue · Pistes). |
| `js/views/acheter/sorties.js`, `js/views/investir/{indices,outils}.js` (new stubs) | Sub-modules with `info()` and the empty state « Bientôt disponible ». Indices has « Voir les pistes » → `#/acheter/scelle?vue=pistes` (the pistes stay reachable until INV moves them). `investir/outils.js` exports `DISCLAIMER` (exact §1.8 text). |
| `js/views/sortie.js`, `js/views/outil.js` (new stubs) | Views with `setBar({ back: true })`, ⓘ action (info sheet), empty state « Bientôt disponible ». Outil: title per id (Frais de vente, Prix par booster, Fiscalité; unknown id « Outil » + « Cet outil n’existe pas. »), disclaimer at the bottom (`.tl-disc`). |
| `css/views/{acheter,investir,sorties,outil}.css` (new) | Placeholders with a header comment (`outil.css` has the `.tl-disc` padding). |
| `sw.js` | `notificationclick` only: opens `./#/acheter/envies` when the notification has no URL or the old envies URL (`#/marche/envies`, `#wishlist`), else its URL. |
| `tools/tests/router_test.py` | Old scenarios moved to the new tabs (Marché → Acheter/Investir, `#wishlist` → `#/acheter/envies`, `#/decks/actuelle` → `#/collection/decks`, badge on Acheter); new function `v3()` = scenarios 100–109. |
| `tools/shotsteps/nav.json` (new) | 28 steps: every new route, ⓘ sheets, the old addresses, badges on and off. |

**marche.css decision:** kept **shared** (not split). It is the common sheet of the sealed catalogue, envies, cotes,
portfolio and product page (`mk-*` classes, `.mk-view` / `.mk-sec`). `CSS_OF` loads it first, then the view's own
sheet: buy = marche + acheter + sorties, invest = marche + investir, release = marche + sorties, tool = marche + outil,
product = marche + acheter. Per SPEC §2, ACH owns `marche.css` in phase B. Phase-B owners put new styles in their own
sheet; moving a rule out of `marche.css` is ACH's call.

## 2. Tests (port 8811)

| Command | Result |
|---|---|
| `python -P tools/tests/router_test.py --port 8811` | **212/212**, no JavaScript error: the 98 existing checks (moved to the new tabs) plus 114 new checks in scenarios 100–109 |
| `python -P tools/tests/store_test.py --port 8811` | 16/16 |
| `python -P tools/tests/data_test.py --port 8811` | 21/21 |
| `python -P tools/tests/sw_test.py --port 8811` | 12/12 |
| `python -P tools/market/test_market.py` | all pass |
| `python -P tools/tests/wave1_test.py --port 8811` | 17/18: the only failure is check 3, which asserts the **old** behaviour (`navigate` message to `#/marche/envies` stays on `#/marche/envies`, tab `market`); the app now gives `['#/acheter/envies', 'buy']` as §3 requires. Request to INT below. |
| `python -P tools/shots.py --port 8811 --only nav --width 390,1280 --themes light,dark` | 124 captures, 0 problem |
| same, `--width 320,768 --themes light` (decks, deck, Acheter, Investir, badges) | 12 captures, 0 problem |
| `python -P tools/shots.py --port 8811 --only V-DECK,nav-decks,nav-decks-passees,nav-ancien-decks --width 320,390,1280 --themes light,dark` | 162 captures, 0 problem (V-DECK still uses the old `#/decks/…` hashes: redirected) |
| `python -P tools/shots.py --port 8811 --only shell,V-CARD,V-COL,V-DECK,V-SCAN,V-SER,nav --width 390,1280 --themes light,dark` | **716 captures, 0 problem** (every step file except V-MKT; old `#/marche/…`, `#/decks/…` hashes in `shell.json` and `V-DECK.json` go through the redirects) |
| same with `--only V-MKT --width 390` | 35 captures, 7 problems = 5 steps that click `#v-market …` selectors (the view id no longer exists); the 26 other steps pass through the redirects |

Screenshots looked at: Collection row at 320 px (scrolled so Decks shows), Decks actuelle/passées with and without
search (390 px, 1280 px), Acheter Sorties (dark), Scellé catalogue (dark), Investir Portefeuille (1280), Indices,
Outils ⓘ sheet with the disclaimer, Fiscalité (1280 dark), badges on Acheter, Sorties, Envies and Investir; new icons
rendered at 32 px.

New scenarios (all pass): 100 tab bar (5 tabs, order, hrefs, icons, labels, roots, sub-tabs, replace without
history entry) · 101 Decks in Collection (shared row, segmented control, `periode`, remembered period, deep link
`#/deck/:id`, reload) · 102 re-tapping a tab returns to its stack root (Acheter › Scellé > produit, Investir > outil >
carte, Collection › Decks > deck), then scrolls to the top · 103 deep links `#/sortie/me07`, `#/outil/frais`,
`#/outil/booster`, `#/outil/fiscalite`, `#/produit/719691` (tab, ←, parent, then Collection) · 104 `#/sortie`,
`#/outil`, `#/produit` opened from **both** Acheter and Investir stay in that tab, Back returns to its root; a card
from Investir › Cotes stays in Investir · 105 `redirect()` on 17 cases (14 old addresses with their queries, 3
unchanged), each old address as a deep link (8), typed hash, `router.go`, a clicked `<a href="#/marche/…">` · 106 old
`cardex.nav` + old history states: a Marché stack (Cotes > carte) reloaded → Investir, Back fixes each old entry; a
Decks stack (passées > deck) → Collection, the old Marché memory (Envies > carte) → Acheter; an unreadable stack
(numbers, null, garbage) → no error, sensible screens · 107 `setTabBadge` (two keys on Acheter, sub-tab dots, `sr`
names, `cardex:tab-badge` event, a key removed, Investir dot, unknown tab ignored) · 108 ⓘ sheets of the stubs and
containers, disclaimer text exact on Investir and at the bottom of a tool, « Voir les pistes » · 109 SW `navigate`
message with the old envies URL.

## 3. APIs for phase B

### 3.1 `setTabBadge` (js/main.js)

```js
import { setTabBadge, tabBadge } from '../main.js';     // from a view or a view's sub-module only
setTabBadge(tab, key, on, srText)   // tab ∈ ROOT ('collection'|'series'|'scan'|'buy'|'invest'); key = any string
//  several keys per tab; the dot (.bdg) shows when at least one key is on; the tab's accessible name gets ", <srText>"
//  for each active key (« Acheter, une envie est dans ta fourchette, nouvelle sortie annoncée »).
//  No-op when nothing changes. Each change dispatches document 'cardex:badge' { detail: { tab, key, on } }.
tabBadge(tab)        // any key on?      tabBadge(tab, key)   // this key on?
// From a module that is not a view (data module, test page): do not import main.js (it boots the app); dispatch
document.dispatchEvent(new CustomEvent('cardex:tab-badge', { detail: { tab: 'buy', key: 'sorties', on: true, srText: 'nouvelle sortie annoncée' } }));
```
Keys in use: `buy`/`envies` (main.js, `refreshWishBadge()`: an envie is in its range; sr « une envie est dans ta
fourchette »). Reserved: `buy`/`sorties` (CAL: `calendar.unseen() > 0`, sr « nouvelle sortie annoncée »). The
containers show a dot on the sub-tab whose key equals the badge key (`#/acheter/<key>`, `#/investir/<key>`), so use
the sub-tab name as the key. main.js preloads `js/views/acheter.js` (and therefore `acheter/sorties.js`) at idle on
every start: CAL can compute `unseen()` at module evaluation (in `whenIdle`, like `investir/portefeuille.js` links
legacy sealed products) so the Acheter dot appears without opening the tab, then call it again after `markSeen()`.

### 3.2 Container / sub-module contract (js/views/acheter.js, js/views/investir.js)

```js
// js/views/acheter/<key>.js, js/views/investir/<key>.js — default export
{ mount(box, ctx),            // once; box = <div class="mk-sec" data-sec="<key>"> inside <section class="view mk-view">
  show(r),                    // route resolved to this sub-tab; r as in SPEC §3.1 (r.q, r.signal, r.m[1] = key); may be async
  resume?(r),                 // same address shown again from the view cache
  hide?(),                    // another sub-tab or another view is shown
  onChange?(events, visible), // collection events (all sub-modules get them; visible = this sub-tab on screen)
  info() → { title, body },   // ⓘ sheet (body: string | array of paragraphs | Safe); Investir appends DISCLAIMER
  actions?() → [action],      // at most ONE app-bar action ({ icon, label, onClick, pressed?, disabled?, badge? }); ⓘ is added after it
  href?() → '#/…',            // address of this sub-tab with its filters (the sub-tab link reopens them)
  dot?() → bool }             // extra condition for this sub-tab's dot (besides tabBadge(tab, key))
ctx = { refreshTabs(),        // repaint the sub-tabs (hrefs, dots)
        refreshBar(),         // set the app bar again (after actions() changed)
        signal() }            // AbortSignal of the last show/resume (pass to setBar/updateAction/setProgress)
```
Sub-tab order and labels are constants at the top of each container (`SECS`, `LABELS`, `DOT_LABEL`). Sub-modules are
imported statically by the container (the whole tab loads at idle). Root of Acheter = `#/acheter/sorties`, of
Investir = `#/investir/portefeuille`. Shared primary-tab painter: `js/components/ptabs.js` `paintTabs()`.

### 3.3 Other hooks
- `router.redirect(hash)`: the single old→new mapping; add a line to `REDIRECTS` for any future renamed route.
- `#/outil/:id` accepts any `[\w-]+` id: the tool view decides what an unknown id shows.
- `DISCLAIMER` is exported by `js/views/investir/outils.js` (imported by `investir.js` and `outil.js`); INV may move it
  to `js/features/invest.js` and update both imports (INV owns all three in phase B).
- `#/acheter/scelle?vue=pistes` shows the pistes until INV moves them; the Indices stub links to it.

## 4. Old stacks and old history entries (decisions)

- Reload with an old `cardex.nav`: each address goes through `redirect()`; the current stack keeps its depth (an
  unreadable entry takes the one below, or the tab root); other stacks are mapped to the tab of their (redirected)
  root, unreadable entries dropped, a stack without a tab root forgotten, and when two stacks land on the same tab
  the current-name one wins (old Decks memory is dropped in favour of Collection's).
- Old tab names: `decks` → collection; `market` → the tab of the redirected root of its stack (Acheter for
  Scellé/Envies, Investir for Cotes/Mon scellé), Investir when unknown. The choice is stored as `alias` in
  `cardex.nav` so later Back/Forward into old history entries (state `t: 'market'`) map the same way; those entries
  get their hash and `t` rewritten with `replaceState` when reached.
- Known edge: an old Decks stack becomes a Collection stack that still has the old base entry under it, so Back from
  the Decks root goes to Collection › Cartes before leaving the app (one extra step, only right after the update).

## 5. Decisions this spec did not take

- Decks: bar title « Collection » (same as the other sections of the row); labels « Méta actuelle » / « Saisons
  passées » kept for the segmented control (clearer than Actuelle / Passées); the control is the first item of the
  chips row (a separate row put the first deck at 265–293 px with search open, over the 260 px rule).
- Acheter › Scellé opens on the catalogue (redirect rule drops `vue`, so old catalogue links must land on it);
  `#/marche/scelle` without `vue` (old default = pistes) therefore opens the catalogue. `#/marche/scelle?vue=pistes…`
  → `#/investir/indices` drops the whole query (none of its parameters exist there).
- `#/decks/passees?…` → `#/collection/decks?periode=passees&…` (periode first, other parameters kept).
- `#/produit/:id` has no fixed tab (like the card page), so a product opened from Investir › Portefeuille stays in
  Investir; deep link → Acheter › Scellé.
- Collection › Decks keeps its last period/filters when reopened from the Collection row (`rememberHref`).
- Extra icons beyond the six required: `calendar-plus`, `receipt`, `tag`, `chart`.

## 6. Limitations

- Phase-A stubs: Sorties, Indices, Outils, Sortie, Outil show « Bientôt disponible ».
- Old shot step files still name old routes (`shell.json`, `V-DECK.json`: pass through the redirects) or old view ids
  (`V-MKT.json`: 5 steps use `#v-market` selectors and fail). See requests.
- `js/state/wishes.js` still writes `./#/marche/envies` in new notifications; `sw.js` and the router map it.

## 7. Requests to other owners

- **INT** (unowned files):
  - `tools/tests/wave1_test.py` line 103: expect `["#/acheter/envies", "buy"]` (label « message navigate -> #/acheter/envies (onglet Acheter) »).
  - `js/state/wishes.js` line 13: `URL_ENVIES = './#/acheter/envies'`; then `tools/tests/sw_test.py` line 431 expects `'./#/acheter/envies'`, and lines 560–561 can use `./#/acheter/envies` (they pass today with the old URL).
  - `tools/shotsteps/V-MKT.json`: `#v-market` → `#v-buy` (Scellé, Envies steps) or `#v-invest` (Cotes, Mon scellé); hashes → new routes; `mkt-pistes*` → `#/acheter/scelle?vue=pistes`; `mkt-catalogue*` drop `vue=catalogue`. Or retire it once ACH/INV ship `ach.json`/`inv.json`. `shell.json` and `V-DECK.json`: rename hashes to the new routes (they pass through redirects today).
  - `LISEZMOI.md`: tabs are now Collection, Séries, Scanner, Acheter, Investir; Decks is in Collection.
- **ACH**: `js/views/produit.js` line 201 `#/marche/scelle?vue=catalogue` → `#/acheter/scelle`; `js/views/carte/alert.js` line 142 `go('#/marche/envies')` → `go('#/acheter/envies')` (both work today through `redirect()`); Acheter › Scellé: remove the Pistes view and the `vue` parameter when INV has moved them (catalogue is already the default); wording of the alert price (« dès X € · toutes langues, tous états »).
- **INV**: `investir/portefeuille.js` still says « rendement » (label and ⓘ text) and « plus-value »: §1.8 wants « Évolution »; its ⓘ title is still « Mon scellé »; replace the Indices and Outils stubs and `outil.js`; move the pistes from `acheter/scelle.js` into Indices and change the Indices stub link.
- **CAL**: badge = `setTabBadge('buy', 'sorties', unseen() > 0, 'nouvelle sortie annoncée')` from `acheter/sorties.js` (see §3.1); replace the Sorties and Sortie stubs (`sortie.js` must keep `setBar({ back: true })`).
