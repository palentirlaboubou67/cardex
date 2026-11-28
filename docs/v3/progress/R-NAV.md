# R-NAV — review of NAV (navigation and shell, v3 step 1, phase A)

Port 8821. Read-only git only.

## Verdict: OK with open issues. §3 is met; one real problem is fixed in NAV's files.

NAV's work matches SPEC-ETAPE1 §3:
- five tabs in the right order and with the right icons;
- Decks inside Collection, as a tab root;
- the routes of the table, with the right tabs and deep-link parents;
- `#/produit` stays in the tab it is opened from;
- every redirect, including stored stacks and old history entries;
- badges through `setTabBadge`;
- the `notificationclick` URL in the service worker;
- titles;
- working Acheter and Investir containers with the moved sub-modules and the stubs.

I found one real problem, in `js/views/outil.js`, and fixed it there. It now has a regression check in
`tools/tests/router_test.py`. The items I left open are in files NAV does not own.

## What I checked

- SPEC-ETAPE1 in full; refonte SPEC §1, §3, §3.1, §4, §5.1, §7 and both changelogs.
- `git diff` and `git status`:
  - the router, `main.js`, `index.html`, `icons.js` and `sw.js`;
  - `collection.js`, `decks.js` and `deck.js`;
  - `ptabs.js`, the two containers and the five stubs;
  - the four moved sub-modules, compared line by line with `git show HEAD:js/views/marche/*.js`. They differ only in their routes, their wording and the default view of Scellé.
- Leftover old addresses (`#/marche`, `#/decks`, `#wishlist`, `market`, `v-market`) in `js/`, `css/`, `sw.js`, `index.html`, the manifest and the workflows. The only ones left are in files NAV does not own: see « Open ».

§3, point by point:

| Point | Result |
|---|---|
| Tabs Collection · Séries · Scanner · Acheter (bag) · Investir (trending-up) | Met. The rail at 1280 px has the same five tabs. |
| Route table: views, tabs, deep-link parents | Met. Deep links to `#/sortie`, `#/outil` (3 ids) and `#/produit` put the parent underneath, then Collection. |
| `#/produit/:id` stays in the current tab | Met, after a reload too: opened from Investir, it stays in Investir and ← leads to Portefeuille. |
| Collection row with 5 tabs, scrolling at 320 px | Met: the row scrolls, the page does not, and the current tab is scrolled into view. |
| Decks: shared row, then the period control | Met. The control is the first item of the chips row, and its labels stay « Méta actuelle / Saisons passées » (see « Decisions »). |
| `#/collection/decks` is a tab root, without ← | Met. |
| Redirects, query kept, `vue` dropped, pistes → indices | Met. `redirect()` gives the expected result for the 17 cases, and the redirects also work from a deep link, a typed hash, `router.go`, a clicked link and the service worker's `navigate` message. |
| Old stacks in sessionStorage | Met: they are mapped, or dropped when unreadable, and never crash. I tested Forward into entries of the old version with the router not running when those entries were written: Marché catalogue › product goes to Acheter, Mon scellé › product goes to Investir, the Decks stack goes to Collection. |
| Containers on the `marche.js` pattern, sub-module API, `ctx` | Met. |
| Badges: Envies on Acheter, several keys, `setTabBadge` documented | Met. A key set before Acheter is first shown is drawn on the sub-tab when Acheter opens. |
| `sw.js` notificationclick → `./#/acheter/envies` | Met. Old envies URLs are mapped too. |
| Titles; `FILES` / `TITLES` / `CSS_OF` / `IMG_VIEWS` | Met. |
| Stubs: ⓘ, « Bientôt disponible », disclaimer on Investir and on tools | Met, except for unknown tool ids (fixed, below). |
| §1.8 wording in NAV's new copy | Met: no forbidden word in NAV's files. Portefeuille's « rendement » belongs to INV (open). |

## Problems fixed (in NAV's files)

1. **`js/views/outil.js`: an unknown tool id gave contradictory copy.**
   - Before: `#/outil/<unknown>` showed « Bientôt disponible » above « Cet outil n'existe pas. », and its ⓘ said « Cet
     outil arrive bientôt. ».
   - Also, `TOOLS[id]` was a plain object lookup, and the route accepts `[\w-]+`. So `#/outil/constructor` (or `toString`) used a
     function from the object prototype as the bar title.
   - Now:
     - the lookup is own-property only;
     - an unknown id shows « Outil introuvable » (bar title and empty state), « Cet outil n'existe pas. » and a
       « Voir les outils » button. Like the deck page's « Voir les decks », the button goes back to the list, the
       parent a deep link puts underneath;
     - the ⓘ sheet says the tool does not exist and lists the three tools, followed by the disclaimer;
     - the disclaimer stays at the bottom.
   - Regression check: `router_test.py` 108e–108g.

## Tests (port 8821)

| Command | Result |
|---|---|
| `python -P tools/tests/router_test.py --port 8821` | **212/212** before the fix; **215/215** after it (new 108e–108g). No JavaScript error. |
| `python -P tools/tests/store_test.py --port 8821` | 16/16 |
| `python -P tools/tests/store_v3_test.py --port 8821` | 14/14 |
| `python -P tools/tests/data_test.py --port 8821` | 21/21 |
| `python -P tools/tests/sw_test.py --port 8821` | 12/12 |
| `python -P tools/market/test_market.py` | all pass |
| `python -P tools/tests/wave1_test.py --port 8821` | 17/18. The only failure is check 3, which still expects `#/marche/envies` and tab `market`: INT's file (open). A first run also failed 5 and 6a on a transient TCGdex response without CORS headers (live network); a rerun passed them. |
| My probe: 16 routes × 320/390/768/1280 px × light/dark (768 light only) | 0 problems. It checks: `scrollWidth === innerWidth`, ← on non-root routes only, first content ≤ 260 px on tab roots (highest: Scellé catalogue, 241 px), the current sub-tab visible in its row, and no console error. |
| My probe: keyboard | Enter on Collection › Decks puts the focus on Decks in the new view. Enter on « Saisons passées » keeps the focus on the control. Enter on Decks › Cartes puts the focus on Cartes. |
| My probe: typed unknown hashes (`#/outil/`, `#/sortie/`, `#/acheter`, `#/investir`, `#/marche`, `#/decks`, `#/collection/decks/x`) | All cancelled: the screen does not change. |
| `python -P tools/shots.py --only nav --width 1280 --themes light,dark` | 62 captures, 0 problems. The only 404 is `data/manifest.json`, which is expected locally. |
| `python -P tools/shots.py --only nav,shell --width 320,390,1280 --themes light,dark` | Stopped after 194 captures (320 px both themes, most of 390 px): the shell steps were too slow on this machine. The output is buffered, so I have no count of problems for this run. The 320 and 390 px widths are covered by my probe above and by NAV's runs. |
| Fixed unknown tool, 320 px light and dark, 1280 px dark | Page width = viewport width, title « Outil introuvable · Cardex », no console error. Screen and ⓘ sheet checked. |

Screenshots I looked at:
- 320 px, light and dark:
  - the Collection row;
  - Decks, actuelle and passées;
  - Acheter › Sorties and Scellé › Pistes;
  - Envies, reached by the old `#wishlist`;
  - the Frais de vente tool, and the unknown tool before and after the fix;
  - the ⓘ sheet with the disclaimer;
  - the badges: dots on Sorties, Envies, Acheter and Investir.
- 1280 px dark: the rail with Investir, and Decks.

None showed a layout problem.

## Open (outside NAV's ownership, or a decision)

- **INT** `tools/tests/wave1_test.py` line 103: expect `["#/acheter/envies", "buy"]`. This is the only failing check.
- **INT** `js/state/wishes.js` line 13: `URL_ENVIES = './#/marche/envies'`.
  - The service worker and the router redirect it, so it works.
  - Switch it to `./#/acheter/envies`, with `sw_test.py` line 431 (and lines 560–561) to match.
- **INT** `tools/shotsteps/V-MKT.json`: 5 steps use `#v-market` selectors. Also move `shell.json` and `V-DECK.json` to the new
  routes; they pass today through the redirects. `LISEZMOI.md`: describe the new tabs.
- **INT** `manifest.webmanifest` description still says « scan, séries, cotes Cardmarket en euros, decks », while
  `index.html` mentions the release calendar. Aligning them is optional.
- **ACH** `js/views/produit.js` line 201 (`#/marche/scelle?vue=catalogue`) and `js/views/carte/alert.js` line 142
  (`go('#/marche/envies')`). Both work today through `redirect()`; move them to the new routes.
- **INV**
  - `investir/portefeuille.js` still says « rendement » and « plus-value », and its ⓘ title is « Mon scellé »;
    §1.8 wants « Évolution ».
  - It must replace the Indices and Outils stubs and `outil.js`.
- **Decision (orchestrator/INT): disclaimer apostrophes.**
  - `DISCLAIMER` copies §1.8 byte for byte, with ASCII apostrophes (« n'est », « d'achat », « d'un »). The rest of the
    app uses ’, so in the Investir ⓘ sheet « d’envoi » and « n'est » sit side by side.
  - I left it, because « exact text » is the contract and later checks (INV, INT) may compare against the spec
    text. If ’ is preferred, change it in `investir/outils.js` and in `router_test.py` (`DISC`) together.
- **Decision:** spec §3 says « an Actuelle / Passées segmented control ». NAV kept « Méta actuelle / Saisons passées ».
  This is clearer, and the control fits at 320 px. Accepted; tell INT if the short labels were meant literally.
- **Known edge (NAV §4):** right after the update, an old Decks stack adds one extra Back step before leaving the app. It does
  not crash and does not lose the user. Accepted.
