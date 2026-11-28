# INT — integration and acceptance (v3 step 1)

Ports 8830–8839. HEAD 832b92c (phase A) + phase B and its reviews in the working tree. No git state change, no Node,
no shop site read, no Cardmarket download.

## Verdict: GO

Step 1 can be published (push to `main`). No blocking problem is left. Every test passes, every route of §3 holds at
320, 390, 768 and 1280 px in light and dark, no request reaches a shop, the wording rules hold, and the offline states
work with the service worker. The open items are minor, later, or manual checks for the owner (below).

Condition: the orchestrator commits **all** new files together (`data/calendar.json`, `data/calendar/`,
`calendar.ics`, `data/shops.json`, `data/invest/`, `tools/calendar/`, `tools/build_calendar.py`, the new JS/CSS
modules, tests and step files, `docs/v3/ÉTAPE1.md`). The workflow runs `git add` on `data/calendar`: the folder must
exist in the commit.

## 1. Requests addressed to INT (done)

| File | Change |
|---|---|
| `tools/tests/wave1_test.py` | Check 3 expects `["#/acheter/envies", "buy"]` after the `navigate` message. |
| `js/state/wishes.js` | `URL_ENVIES = './#/acheter/envies'`; the notification body says « Dès X € sur Cardmarket, toutes langues, tous états » (§1.8, ACH's request). |
| `tools/tests/sw_test.py` | Lines ~431 and ~560 use `./#/acheter/envies`; the notification text check also asks for « toutes langues, tous états »; the release test checks that `data/market/histx/` and `data/calendar/` stay out of the manifest while `data/calendar.json` is in. |
| `tools/shotsteps/V-MKT.json` | Ported, not retired: hashes → `#/investir/cotes`, `#/investir/portefeuille`, `#/acheter/scelle` (no `vue`), `#/acheter/envies`; `#v-market` → `#v-buy` / `#v-invest`; the 3 `mkt-pistes*` steps removed (covered by `inv.json`); `mkt-mon-scelle*` renamed `mkt-portefeuille*`. 28 steps. |
| `tools/shotsteps/shell.json`, `V-DECK.json` | Hashes on the new routes (`#/collection/decks?periode=passees…`, `#/investir/…`, `#/acheter/…`); `shell.json` keeps `#wishlist` on purpose (legacy link). |
| `js/views/collection/backup.js` | `entries()` uses `Number(d.v) >= 2`; counts `sales`; the toast adds « N ventes »; `salesSkipped` goes into the ignored count. Checked in the app: a sales-only v3 file now says « Import réussi : 1 vente » (was « Sauvegarde vide »). |
| `js/views/reglages.js` | Export line and « Tout effacer ? » add « N ventes »; « Tout effacer » is enabled when only sales exist; its row says « Cartes, scellé, produits suivis et ventes ». |
| `manifest.webmanifest` | Description mentions the release calendar (aligned with `index.html`). |
| `tools/release.py` | `data_manifest()` skips `data/market/histx/` and `data/calendar/` (`SKIP_DATA`): 722 entries instead of 1 051. Both still go to `_site`. |
| `.github/workflows/site.yml` | Step « Calendrier des sorties » exactly as CAL.md §6 (after « Cotes Cardmarket », same `deploy` condition, online on schedule or « Télécharger », `--offline` otherwise, exit 2 = warning, other non-zero fails); « Données versionnées » adds `data/market/histx data/market/index.json data/calendar.json data/calendar calendar.ics`; « Site » adds `cp calendar.ics _site/`; header comment. Checked: PyYAML 6.0.4 parses it; compared with `git show HEAD:…`, only these three steps differ, the triggers, env, caches and the deploy job are identical; every `run:` passes `bash -n`. Nothing pushed or triggered. `.cache/cal` was **not** added to the `actions/cache` path (it would change the cache version and lose the Cardmarket cache once). |
| `tools/tests/router_test.py` | 108: ⓘ titles « Portefeuille » etc., and « plus aucun écran provisoire » instead of « Bientôt disponible »; 108c/108d replaced: `#/marche/scelle?vue=pistes` → `#/investir/indices` with `.iv-pistes .mk-idea`. The typographic apostrophes in `DISC` (INV's grant) are kept: they are the decision. 215/215. |
| `LISEZMOI.md` | New tabs, calendar and subscription, Investir tools with the disclaimer, builders and hand-kept files. |
| `docs/v3/SPEC-ETAPE1.md` | Changelog (what moved, every decision). |
| `docs/v3/ÉTAPE1.md` | New: step 1 in plain French, test table, verified / not verified, PLAN §7, limits, owner checks. |

## 2. Integration fixes (cross-owner, minimal)

| File | Problem | Fix |
|---|---|---|
| `js/views/produit.js` (ACH) | R-INV, confirmed: a double tap on « Retirer de mon scellé » then « Annuler » lost the lot; a double « Ne plus suivre » gave a second toast whose « Annuler » dropped target and note. | One action per sheet (`done` flag) on the lot sheet (save and remove) and the follow sheet (save and unfollow); remove/unfollow close quietly if already done. Checked in the app: lot `{qty 2, cost 100}` and follow `{target 80, note}` restored, one toast each. |
| `js/views/investir/portefeuille.js` (INV) | R-ACH: the same objective used two rules with the same words (product page = cheapest offer, portfolio = cote). | Portfolio label « cote sous ton objectif » (row, accessible name, sheet hint, ⓘ); the product page keeps « En vente sous ton objectif ». |
| `css/views/investir.css` (INV) | My longer label overlapped the price at 320 px (seen in the screenshots). | `.row .iv-wnotes > .iv-under { max-width: 100%; white-space: normal; }`: it wraps. Re-shot at 320 light/dark. |
| `js/views/sortie.js` (CAL) | ACH's short product page (`#/produit/<id>` for calendar products missing from the catalogue, with « Où acheter » and Suivi) was linked from nowhere; §6 asks for a link « when the Cardmarket id is known ». | On a product's Sortie page, when the product is not in the catalogue but has a Cardmarket id that `byCardmarket()` maps back to this entry, a row « Où acheter et suivre » → `#/produit/<id>`. The list rows are unchanged (calendar_test asserts them). Checked on every entry with a Cardmarket id (11 rows added, 8 catalogue products unchanged), round trip and Back. |
| `js/data/sealed.js` (MK2) | `ideas()` source texts with advice wording (« plus belles plus-values », « la demande tient », « à surveiller avant d’acheter », « prennent souvent de la valeur », « une occasion pour certains »); `sortOptions()` « Plus-value depuis le premier prix ». | Neutral texts at the source, identical to what Indices displayed; « Évolution depuis le premier prix ». Indices' rewrite is now a no-op. |
| `css/base.css` (F1) | Chart range buttons « 30 j » / « 90 j » 42–43 px wide; `.sect a` « Tout voir » links 18 px tall everywhere. | `.chart .seg button { min-width: 44px }`; `.sect a, .sect .link` get `position: relative` and a 44 px `::after` touch area (same values as INV's local rule). |

Checked and left as is: CSS classes shared across sheets (`wtb-*` in acheter.css and carte.css, `mk-*` in marche.css and
investir/outil.css, `tl-disc`) are scoped and agree; no old route (`#/marche`, `#/decks/`, `v-market`, `vue=`) is left in
`js/`, `css/`, `sw.js` or `index.html` outside the router's redirect table; one `DISCLAIMER` (features/invest.js);
badge keys `buy/envies` and `buy/sorties` both light Acheter.

## 3. Acceptance (§7)

### Tests (final run after every fix: port 8838; market on 8830)

| Command | Result |
|---|---|
| `python -P tools/tests/router_test.py` | 215/215, no JavaScript error |
| `python -P tools/tests/store_test.py` | 16/16 |
| `python -P tools/tests/store_v3_test.py` | 14/14 |
| `python -P tools/tests/data_test.py` | 21/21 |
| `python -P tools/tests/sw_test.py` | 12/12 |
| `python -P tools/tests/wave1_test.py` | 18/18 (« RESULTAT OK »; check 3 now passes) |
| `python -P tools/tests/calendar_test.py` | 17/17 |
| `python -P tools/tests/invest_test.py` | 15/15 |
| `python -P tools/tests/ach_test.py` | 12/12 (1 079 requests logged, none to a shop) |
| `python -P tools/market/test_market.py` | all pass (186 checks) |
| `python -P tools/build_calendar.py --offline` | exit 0, « fichiers écrits : aucun (rien de changé) »; md5 of `calendar.json`, `auto.json`, `manual.json`, `calendar.ics` unchanged; run again with `socket.connect` patched to fail: 0 connection attempt. |
| `python -P tools/build_market.py --offline` | exit 0, 0 connection attempt (socket guard); `hist/`, `histx/`, `index.json`, `sealed.json`, prices unchanged (« 0 fichiers modifiés », « index.json inchangé »). `meta.json` was rolled back to the cached guide of 26/11 (`guide`), as MK2.md §6 point 5 describes: restored byte for byte from the committed version. `git diff data/` is empty afterwards. |
| `python -P tools/release.py` + `--check` on a CI-like copy of the site | `sw.js à jour (VERSION 014f52f57d, 105 fichiers)`; manifest 722 entries, 0 under `histx/` or `data/calendar/`, `data/calendar.json`, `data/shops.json`, `data/invest/refs.json` in. In the repo `sw.js` stays `VERSION = 'dev'` as at HEAD (CI stamps it); `--check` on the repo therefore says « pas à jour », as it did before this step. |

### Screens
- `tools/shots.py`, **all** step files (11 files, 265 steps), 320/390/768/1280 px, light (port 8831) and dark (8832):
  **2 × 1 060 captures, 0 problems** (only the allowed `data/manifest.json` 404). After my two late fixes (portfolio note,
  Sortie row), `--only inv,cal` again at the 4 widths × 2 themes: **2 × 444 captures, 0 problems**. shots.py does not
  detect overlaps: the 320 px overlap of « cote sous ton objectif » was found by looking at the screenshots.
- INT probe (`scratchpad/int/probe.py`): 28 addresses of §3 with their filters × 4 widths × 2 themes: **224/224**
  with no console or page error, no horizontal overflow, ← on every non-root route and never on a root, router root
  flag as expected, no « Bientôt disponible », title « … · Cardex ». **Back keeps the scroll: 56/56** (7 lists × 8
  passes: Scellé, Sorties, Sorties › Coffrets, Portefeuille, Outils, Cotes, Decks; scroll identical to the pixel).
  **Reload keeps route and filters: 64/64** (Sorties `type`, `passees`, Scellé `q`+`type`+`tri`, Indices `ere`+`type`,
  Decks `periode`+`saison`, booster `serie`, product `periode`, Sortie).
- Disclaimer (`disc_check.py`): exact §1.8 text with ’ in the ⓘ of Portefeuille, Indices, Cotes, Outils and of the
  three tools, and exactly equal at the bottom of Outils and of each tool.
- Screenshots I looked at: Sorties 320 light, 768 light with « S'abonner », Sortie me07 320 dark, Sortie me07-etb 320
  after my row, Portefeuille 320 light and the follows at 320 light/dark (overlap found and fixed), product page 320
  light (top, Suivi, Où acheter), Scellé 390 light and ETB list 320, Indices 1280 light, Fiscalité 320 dark, offline
  screens.

### Network
- App (probe, 8 passes, plus every shots run): hosts seen = `api.tcgdex.net`, `assets.tcgdex.net`,
  `tcgplayer-cdn.tcgplayer.com`, `cdn.jsdelivr.net` (Pokédex sprites). Every host of `data/shops.json`, Cardmarket,
  eBay, Vinted, Leboncoin and 30 other shop/source domains were watched and aborted: **0 request**.
- Builders: `build_calendar.py` contacts only the TPCi press RSS (and TCGdex within 7 days of a set date) when online;
  Cardmarket links in `cal_cm.py` are strings, never fetched; `build_market.py` uses Cardmarket's S3 files, TCGdex,
  tcgcsv and GitHub as before. No shop. Offline runs made no connection.

### Wording (§1.8)
- Grep of `js/`, `index.html`, `manifest.webmanifest`, `sw.js`, `data/calendar*.json`, `data/shops.json`,
  `data/invest/refs.json`, `data/refs/prix.json`, `calendar.ics`: no « placement », « rendement », « investis »,
  « achète », « vends », « bon plan », « opportunité », « prix conseillé », « potentiel ». « Conseil » only in
  negations (« pas des conseils », « aucun conseil ») and « Conseils de scan ». « Plus-value » only as the legal tax
  regime (Fiscalité, refs.json) and in code comments. « Chocobonplan » only as a cited source.
- Every « dès X € » is qualified (« toutes langues » in tight cells, the full sentence in ⓘ sheets and captions); the
  wish notification now too.
- Rendered text of 14 screens (Investir, tools, Acheter, Sortie, product, card): no forbidden word.

### Offline with the service worker (`offline.py`, copy of the site stamped by `release.py` as in CI)
- A: screens opened once online, then offline + reload: all 16 show their content, 0 error.
- B: only Collection opened online, then offline: Scellé, product pages, Indices and the three tools show « …
  indisponible » with « Réessayer »; Sorties and Sortie show content (the calendar is fetched at idle for the badge);
  0 JavaScript error. Back online, each screen comes back.

## 4. Open items

| Severity | File | Problem |
|---|---|---|
| minor | `data/calendar/manual.json`, `tools/calendar/cal_build.py` | Dateless « vu sur Cardmarket » entries (catch-all expansions) never become « sorti » and pile up under « Date à venir ». Decision for the orchestrator/owner: hide by hand at the weekly review, or an expiry rule (e.g. 120 days). |
| minor | `data/calendar/manual.json` | Pokémon Day 2027 collection (`cm-923874`) listed as « Vu sur Cardmarket » although France has not announced it. Decision: `{"id":"cm-923874","hidden":true}` or keep. |
| minor | `data/shops.json` | 10 of 13 shop patterns and the eBay/Vinted/Leboncoin ones never seen working; Ludum/Philibert/UltraJeux `checked` = home page read, no results page; Auchan `readable: true` vs its CGU art. 8 (decide before step 3). |
| minor | `data/invest/refs.json` | Unverified values (Cardmarket 5 % and the 25 € tracked rule, 19 %, Leboncoin fees, two La Poste rows, Livret A before 2023); 17,2 % shown as verified on INV's reading of CSS L136-8 IV. Owner to confirm. |
| minor | `js/components/wheretobuy.js` | Filtered Cardmarket link (`language=2&minCondition=2`) never opened; may not filter a results list. The plain link stays next to it. |
| later | `js/state/collection.js` | `watchSet` cannot set `since`: « Annuler » after « Ne plus suivre » restores the follow dated today. |
| later | `tools/market/sealed.py` | An unmapped expansion with international-only products is dropped as `int?`: ME07 preorders are not in Scellé before release (they have the short product page and the calendar). |
| later | `.github/workflows/site.yml` | First CI run of the calendar step not observed yet; read its job summary after the first scheduled run. |
| later | `data/market/histx/` | ~34 KB a day, all 332 files rewritten daily (about 14 MB after 400 days); compaction later. |
| later | `js/views/collection/backup.js` | A file whose only content is an invalid sale says « Aucune carte valide dans ce fichier · 1 élément ignoré » (wording, harmless). |

## 5. Owner checks (on the phone)
See `docs/v3/ÉTAPE1.md` « À vérifier sur ton téléphone » and the `ownerChecks` of this report.

## 6. Scratch scripts (outside the repo)
`C:\Users\lomif\AppData\Local\Temp\claude\f3478f947e9a2b1d\809dffbe-a208-457d-9d45-be0fedf28e32\scratchpad\int\`:
`probe.py`, `offline.py`, `disc_check.py`, `backup_check.py`, `dbl_check.py`, `sortie_check.py`, `run_tests.sh`,
`repl.py` (edits keeping line endings).
