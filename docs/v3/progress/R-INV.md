# R-INV — review of INV (Investir: portfolio, indices, cotes, tools; v3 step 1, phase B)

Port 8826. Read-only git only. Date: 28/11/2026.

## Verdict: OK with open issues. Seven real problems fixed in INV's files, with regression checks for the two that touch data.

INV's work meets SPEC-ETAPE1 §4.3, §5.2 and the Investir parts of §6. The pure functions are correct on the hand cases.
The screens hold at 320, 390 and 1280 px in both themes. The disclaimer is exact, and no request reaches a shop.

I found and fixed:
- one calculation bug (`livretA` dropped recent deposits);
- one data bug (a double tap recorded a sale twice);
- some smaller problems: undo after a double tap, an id type change, a source credited to the wrong shop, unverified rates shown as facts, the offline retry, and 44 px targets.

What is left open is in files INV does not own (router_test 108, ACH's product page, F1's chart, base `.sect a`, sealed.js texts), plus
the manual checks of unverified rates.

## What I checked

- SPEC-ETAPE1 in full; NAV, STATE and MK2 reports (and R-NAV); refonte SPEC §1, §3.1, §4, §5.1, §5.5, §8, §12.
- `git diff HEAD` / `git status` of every INV file, plus the integration points:
  - `js/views/produit.js` (ACH) calls `openSellSheet` and links to `#/outil/booster?serie=`;
  - `acheter/scelle.js` (ACH) accepts the pistes' `tri` / `type=suivis` links;
  - `js/main.js` `CSS_OF` and `sell.js`'s `ensureCss()` load the same href.
- Every spec point one by one:

| Spec point | Result |
|---|---|
| §5.2 `invest.js`: `xirr`, `annualized`, `livretA`, `deflate`, `netResale`, `perBooster`, `taxCompare`, `dac7`, pure | Met. **`livretA` fixed** (below). Probed: same-day flows, total loss, zero value, leap-day anniversaries, purchase after the sale, 22-year cap, non-numeric prices in `dac7`. |
| §5.2 `openSellSheet` → `Promise<saleId \| null>`, never rejects | Met. **Double submit fixed** (below). Invalid input gives `null`; Escape gives `null`; « Annuler » restores the lot. |
| §4.3 `refs.json`: Livret A from 2023 (1,7 % from 01/08/2026), CPI with base stated, fees, La Poste 2026/2027, tax, DAC7; `src` + `verified` | Met. The 2008–2022 Livret A rates are marked unverified and match my own knowledge of the history. 17,2 % vs 18,6 %: INV's reading of CSS L136-8 IV is plausible and documented in the file, but the owner should confirm it (open). |
| §6 Portefeuille: header, annualised (≥ 365 days), Livret A, constant euros, net after fees, cards, products, sales per year, follows, TCGplayer row | Met. **Livret A row was wrong** for lots bought in the last 15 days (fixed in `invest.js`). |
| §6 Indices: chart per era, Tous/Displays/ETB, table of eras, ⓘ method + sparse note, pistes « pistes, pas des conseils » | Met. Era and type are read from the address: deep links `?ere=sv&type=etb` and `?ere=pl` work; choosing Épée et Bouclier › Displays writes `?ere=swsh&type=box`, which survives a reload. The era is also kept in `prefs.investEra`. The old `#/marche/scelle?vue=pistes` reaches Indices with its pistes (router scratch run). |
| §6 Cotes: wording « Évolution » | Met. |
| §6 Outils + `#/outil/frais`, `booster`, `fiscalite`; disclaimer at the bottom of every tool | Met. Frais checked by hand (60 € + 3,84 € − 3,00 € − 1,52 € − 0,80 € = 58,52 €, 2,5 %). Fiscalité checked by hand (6 000 €, 6 years: 390 € vs 1 158,40 €). |
| §1.8 wording | Met on every INV screen after the fixes. No forbidden word. « Plus-value » appears only as the legal tax term in Fiscalité and in the source of `sealed.ideas()` (rewritten before display). « dès X € · toutes langues » is in the objective sheet, **and now has its full sentence in the ⓘ** (added). Each figure has its date and source; **the booster caption credited the wrong source** (fixed). |
| §4.3 unverified values say « taux indicatif, à vérifier » | Met in the results. **Two ⓘ texts stated unverified values as facts** (fixed). |
| Every screen: ⓘ, empty, offline, skeleton, ≤ 260 px, 44 px targets, accessible names, `content-visibility` | Met after the fixes. Offline was tested on Portefeuille, Indices, a tool page (Frais; the same loader in `outil.js` serves all three tools), and Prix par booster with the catalogue down, each followed by « Réessayer ». Cotes (wording only) was not tested offline. **Four targets were under 44 px** (fixed in INV's CSS); two remain in F1's chart (open). |
| No request to a shop domain (Playwright request log) | Met. The only external hosts were `api.tcgdex.net`, `assets.tcgdex.net` and `tcgplayer-cdn.tcgplayer.com` (images). No host from `data/shops.json`, `help.cardmarket.com` or `laposte.fr` was requested. |

## Problems fixed (INV's files)

1. **`js/features/invest.js` `livretA`: a deposit made less than one quinzaine before `until` vanished from the balance.**
   - The final loop added only moves with `t ≤ until`. A deposit's `t` is the start of the *next* quinzaine, which can fall after `until`.
   - Examples:
     - 100 € on 25/11/2026, read on 28/11, gave **0**;
     - a lot bought on 20/11 was missing from « Sur un Livret A » (portfolio: 158,74 € instead of 374,38 €).
   - Every kept flow is dated ≤ `until`, so the remaining moves are now always added, without interest.
   - Regression check in `invest_test.py` « livretA »:
     - deposits 3 days and 0 days before reading;
     - an old deposit plus a recent one (+100 € exactly).
2. **`js/features/sell.js`: a double tap on « Enregistrer la vente » recorded two sales.**
   - The sheet closes through `history.back()`, then a 210 ms animation, so the form stays live.
   - App test, lot of 3: one double click left 1 and added 2 sales; a repeated Enter did the same.
   - Now one sale per sheet (`if (saleId != null) return`).
   - Regression check « openSellSheet : double appui » (two `requestSubmit()` in one task): it fails without the guard and passes with it.
3. **`js/views/investir/portefeuille.js`, lot and watch sheets: double taps.**
   - « Retirer de mon scellé » tapped twice gave a second toast whose « Annuler » restored nothing, so the lot was lost.
   - « Ne plus suivre » tapped twice followed the product again.
   - Now one action per sheet. « Retirer » closes quietly if the lot is already gone.
   - Tested in the app: remove, then Annuler, restores the lot; unwatch, then Annuler, restores the follow with its target and note.
4. **`portefeuille.js`: « Modifier le lot » and the undo of « Ne plus suivre » stored the product id as a string.**
   - The id came from `dataset`. The product page stores numbers, so the data silently changed type, and so did later `sale.ref`.
   - The sheets now use the id as stored. Tested: ids stay numbers after edit, remove, undo and unwatch-undo.
5. **`js/views/outil/booster.js`: the caption credited every prix constaté to Fnac/Cultura (Chocobonplan).**
   - But the display multiple uses Play-in's 239,90 €, and the bundle's 36 € is approximate (`approx: true`) without saying so.
   - The caption is now built from the reference prices the list uses, with one sentence per source (kinds, set, date, where, source).
   - « environ » appears before an approximate price.
6. **Unverified values stated as facts in ⓘ texts** (`outil/frais.js`, `outil/fiscalite.js`):
   - « Leboncoin ne prend rien »;
   - « envoi suivi au-dessus de 25 € »;
   - « 19 % ».

   The marks now come from `refs.json` (`feeVerified`, `trackedOver.verified`, `plusValues.ir.verified`). They disappear by themselves once the owner sets `verified: true`.
7. **Smaller ones:**
   - **Portfolio refs retry.** After `refs.json` failed once (offline), the rows said « Taux indisponibles hors ligne » until a reload. The fast path now retries quietly, and the rows fill in when the file comes back (tested with a 503, then recovery).
   - **Portefeuille ⓘ.** It now gives the full « dès X € » sentence (§1.8: « toutes langues, tous états » in the ⓘ sheet).
   - **44 px targets in Indices** (`css/views/investir.css`):
     - era chips « XY » / « EX » (41–42 px wide → `min-width: 44px`);
     - the pistes banner (40 px tall → 44);
     - the « Tout voir » links (18 px tall → 44 px touch area, look unchanged).

Not changed (working, or a choice that is reasonable):
- The ⋯ menu for lot actions.
- XIRR on remaining lots only.
- « Valeur nette après frais » computed on complete lots only (the note under the rows says so).
- `perBooster` on `l === 'int'` only.
- The 30-day change hidden below 8 products.
- Pistes following `prefs.sealedLang`.

## Tests (port 8826)

| Command | Result |
|---|---|
| `python -P tools/tests/invest_test.py --port 8826` | 14/14 before; **15/15** after (new « double appui »; « livretA » extended). No JavaScript error. |
| `python -P tools/tests/store_test.py` / `store_v3_test.py` / `data_test.py` / `sw_test.py` `--port 8826` | 16/16 · 14/14 · 21/21 · 12/12 |
| `python -P tools/tests/ach_test.py --port 8826` / `calendar_test.py` | 12/12 · 17/17 |
| `python -P tools/market/test_market.py --port 8826` | all pass |
| `python -P tools/tests/wave1_test.py --port 8826` | only the known check 3 fails (`#/acheter/envies`, INT) |
| `python -P tools/tests/router_test.py --port 8826` | stops at 108c, as INV reported: the stub's « Voir les pistes » link is gone. A scratch copy with 108c/108d replaced by « `#/marche/scelle?vue=pistes` → `#/investir/indices` with its pistes » gives **209/215**, with no JavaScript error. The 6 failures are 108's phase-A stub expectations: 4 INV (« Mon scellé », « Bientôt disponible » on Indices, Outils, Fiscalité) and 2 CAL. In all 6, the disclaimer part of the check passes. |
| My UI probe, real app: 26 steps (empty, filled, ⓘ, sale sheet, lot sheet, objective sheet, Indices ×3 + table + pistes + ⓘ, Cotes, Outils, Frais ×3, Booster ×3, Fiscalité ×3, unknown tool) × 320/390/1280 × light/dark | **0 problems**: no overflow, no console error, no failed local request, first content ≤ 260 px on roots, ← only on tool pages, exact disclaimer at the bottom of each tool and in each ⓘ. External hosts: TCGdex and the TCGplayer image CDN only. Small targets left: the chart's « 30 j » / « 90 j » (42–43 px wide, F1's `chart.js`). |
| My offline probe | 503 on `refs.json`: Livret A row « Taux indisponibles hors ligne », then filled after recovery; the tool shows « Outil indisponible » + « Réessayer » + disclaimer, then the form. 503 on `index.json`: « Indice indisponible » while the pistes still show; « Réessayer » brings the index. 503 on `sealed.json`: Portefeuille and Prix par booster show « Catalogue indisponible »; « Réessayer » brings 8 rows. |
| My integration probe, ACH product page, 320 px dark | « J'ai vendu » sheet styled; fees pre-filled (38,00 € = 5 % of 760 €); sale of 2 recorded (`cost` 99,80, `bought` 2024-03-01); toast; the sale is in Portefeuille. « Voir la fiche » from the ⋯ menu stays in Investir; Back returns to Portefeuille. |
| My double-tap probe (app) | Sale, Enter ×2, remove, unwatch: one action each; « Annuler » restores; ids stay numbers. |
| `python -P tools/shots.py --port 8826 --only <15 INV steps> --width 390 --themes light` (Portefeuille, ⓘ, sale sheet, objective sheet, Indices, pistes, Frais + ⓘ, Booster, Fiscalité + objet de collection ⓘ) | **38 captures, 0 problems** (the only 404 is the permitted `data/manifest.json`). The full 492-capture run was stopped: the machine was shared with other reviewers' runs, at about 1 capture a minute. My own probe covers every INV screen at 320/390/1280 × light/dark. |

Screenshots I looked at:
- 390 light: Portefeuille (top and bottom), sale sheet, Indices, Frais (Cardmarket untracked), Booster (Règne Delta, caption), Fiscalité (top and bottom);
- 320 dark: Portefeuille, eras table, pistes;
- 320 light: objective sheet;
- 1280: Portefeuille dark, Indices light, Fiscalité meuble dark, Portefeuille ⓘ light;
- 320 dark: sale sheet on ACH's product page.

No layout problem.

## Open (outside INV's files, or for the owner)

- **INT / NAV, `tools/tests/router_test.py` scenario 108** (INV's request, confirmed):
  - drop the « Bientôt disponible » condition for Indices, Outils and Fiscalité (and CAL's two);
  - expect the ⓘ title « Portefeuille »;
  - replace 108c/108d. This replacement passes:
    ```python
    p.evaluate("h => window.__cardex.open(h)", "#/marche/scelle?vue=pistes"); settle(p, 400)
    ck("108c ancien lien des pistes -> Investir › Indices", p, hash="#/investir/indices", tab="invest", back=False)
    p.wait_for_selector('#v-invest .iv-pistes .mk-idea', state='attached', timeout=15000)
    ```
- **ACH, `js/views/produit.js` (same pattern as fix 3).**
  - « Retirer de mon scellé » (line ~296) has no guard. A double tap shows a second toast whose « Annuler » does `sealedSet(id, {})`, which does nothing, so the lot is lost. **Confirmed in the app:** on `#/produit/719691`, a double click on « Retirer de mon scellé » then « Annuler » leaves no lot.
  - « Ne plus suivre » (line ~342) is guarded by `watching()`. But the second toast's « Annuler » re-creates the follow without its target and note.
  - The « Enregistrer » submit of the same sheets can also run twice (harmless today, two toasts).
  - Suggested fix: a `done` flag per sheet, as in `portefeuille.js`.
- **F1 / INT, `js/components/chart.js`:** the range buttons « 30 j » / « 90 j » are 42–43 px wide (44 px wanted). Suggested fix: `min-width: 44px`.
- **INT / F1, `css/base.css` `.sect a`:** « Tout voir » links are 18 px tall everywhere in the app. INV's Indices now has a 44 px touch area through `investir.css`. The same `::after` rule could go in base.
- **MK2 / INT, `js/data/sealed.js` `ideas()`:** the source texts still say « plus belles plus-values », « la demande tient dans la durée », « à surveiller avant d'acheter », « prennent souvent de la valeur », « une occasion pour certains ». Indices rewrites them before display, but INT's §1.8 grep will find them in the data module (INV and ACH asked too).
- **STATE (low):** `watchSet` cannot set `since`. So « Annuler » after « Ne plus suivre » brings the follow back with today's date (portfolio and product page). A `since` key accepted only when it is a valid date would fix it.
- **INT, `tools/tests/wave1_test.py` check 3:** known.
- **The owner, by hand (unchanged from INV's list):** confirm these, then set `verified: true` in `data/invest/refs.json`:
  - Cardmarket's 5 % and the « suivi au-dessus de 25 € » rule (help.cardmarket.com);
  - the 19 % (BOFiP 3788);
  - Leboncoin's seller fees;
  - the two La Poste rows from research E.

  Also have the 17,2 % reading confirmed (CSS L136-8 IV keeps 9,2 % CSG for 150 U–150 UC plus-values). The UI shows it as verified, with INV's reasoning in the Fiscalité ⓘ.

## Notes

- A loaded tool page has no `[data-content]` marker (only its skeleton and empty states do). This is harmless, because tool pages are not tab roots, but a probe that waits for `[data-content]` times out there.
- Other reviewers' screenshot runs were sharing the machine. `shots.py` was very slow (1 to 5 captures a minute), so the full 3-width run was stopped and replaced by a 15-step subset at 390 px. My own probe, with external hosts blocked, covers every screen at every width and theme with the same checks.
- Scratch scripts (not in the repo): `appkit.py`, `probe_pure.py`, `probe_dbl.py`, `probe_ui.py`, `probe_offline.py`, `probe_info.py`, `probe_ach.py`, `probe_reload.py`, `router_scratch.py`, in the session scratchpad `rinv/`.
