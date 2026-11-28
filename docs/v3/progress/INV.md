# INV — Investir: portfolio, indices, cotes, tools (v3 step 1, phase B)

Contract: `docs/v3/SPEC-ETAPE1.md` §4.3, §5.2 and the Investir parts of §6. Port 8816. Status: done.

- `tools/tests/invest_test.py`: **14/14**.
- `tools/shots.py --only inv` (320, 390 and 1280 px, light and dark): **492 captures, 0 problems**.
- The existing tests pass, except the phase-A stub checks of `router_test.py` scenario 108 (see §6) and the known `wave1_test.py` check 3.
- No request reaches a shop.

## 1. Files

| File | What |
|---|---|
| `js/features/invest.js` (new) | §5.2, pure functions, no network or storage: `xirr`, `annualized`, `livretA`, `deflate`, `netResale` (+ `fee`), `perBooster`, `taxCompare`, `dac7`. Helpers `dayMs`, `days`, `fullYears`, `val`, `todayLocal`. Also **`DISCLAIMER`** (§1.8 text with typographic apostrophes), moved here from `investir/outils.js` (which re-exports it). |
| `js/features/sell.js` (new) | §5.2 `openSellSheet({ kind, ref, name, maxQty, unitCost, finish? })` → `Promise<saleId \| null>`, never rejects. Also `parseEur(s, def)` (« 1 900,00 » → 1900, '' → def, invalid → NaN). Details in §2. |
| `js/views/investir/refs.js` (new) | Loader for `data/invest/refs.json`: `refs()` (null when the file is missing, rejects offline and retries on the next call), `cpiAt`, `cpiLast`, `feeRule`, `feeVerified`, `postageAt`, `checkText`, `PLATFORM_LABEL` (labels of `col.PLATFORMS`), `UNVERIFIED` (« taux indicatif, à vérifier »). It sits here, not in `invest.js`, to keep `invest.js` pure. |
| `data/invest/refs.json` (new) | §4.3, hand-kept. Every value has `src` (https) and `verified`. Details in §3. 35 KB raw, 4.2 KB gzip. |
| `js/views/investir.js` | ⓘ sheet = the section's text, then the disclaimer in its own paragraph (`.iv-disc`). `DISCLAIMER` now comes from `features/invest.js`. |
| `js/views/investir/portefeuille.js` | Rewritten (§4.1). |
| `js/views/investir/indices.js` | Stub replaced (§4.2): index by era, eras table, method, and the pistes moved from `git show HEAD:js/views/acheter/scelle.js`. The stub's « Voir les pistes » link is gone. |
| `js/views/investir/cotes.js` | Wording only: « Évolution » (summary line, accessible names, ⓘ text, which also says the figure describes the past). |
| `js/views/investir/outils.js` | Stub replaced: 3 rows (Frais de vente, Prix par booster, Fiscalité), one line saying the calculations stay on the device, disclaimer at the bottom. Exports `TOOLS` and re-exports `DISCLAIMER`. |
| `js/views/outil.js` | Tool page: loads `refs()` with a skeleton, offline state with « Réessayer », then hands the body to the tool. ⓘ = tool text + disclaimer. Disclaimer at the bottom of every tool (`.tl-disc`). Unknown id: « Outil introuvable », « Voir les outils » (NAV/R-NAV behaviour kept). Last inputs go to `prefs.toolInputs[id]` (debounced 300 ms). |
| `js/views/outil/frais.js`, `booster.js`, `fiscalite.js` (new) | The three tools (§4.4). |
| `css/views/investir.css`, `css/views/outil.css` | Styles (`iv-*`, `sl-*`, `tl-*`). `marche.css` untouched. |
| `tools/tests/invest_test.py` (new) | 14 checks (§5). |
| `tools/shotsteps/inv.json` (new) | 31 steps (§5). |
| `tools/tests/router_test.py` | Grant: only the `DISC` constant, now with ’. |

## 2. APIs for other owners

```js
// js/features/sell.js — used by js/views/produit.js (ACH, dynamic import) and the portfolio
openSellSheet({ kind: 'sealed' | 'card', ref, name, maxQty, unitCost /* € per unit | null */, finish /* cards */ })
//   → Promise<saleId | null>   null = closed without a sale, or invalid input (console.warn, no sheet).
//   Not owned any more → toast, null. maxQty is capped to what is owned, and re-read at submit time.
//   Fields:
//     - Quantité (1..max);
//     - Prix de vente total (« 1 900,00 » accepted);
//     - Plateforme (col.PLATFORMS, last one remembered in prefs.toolInputs.sell);
//     - Frais de la plateforme (estimated from refs until the person types: Cardmarket 5 %);
//     - Envoi payé par toi;
//     - Vendu le (≤ today).
//   Live line: « Net reçu X € · évolution ±Y € (±Z %) ».
//   sealed → col.sellSealed (one write); card → col.saleAdd + col.setQty(finish, qty − sold) in the same microtask.
//   Store errors (RangeError « Tu n’en as que 2 », TypeError) are shown in the sheet, never thrown.
//   Success: sheet closes, toast « Vente enregistrée » + « Annuler » (sale removed, lot or card quantity restored).
//   The sheet loads css/views/investir.css itself (the product page does not load it).

// js/features/invest.js (pure; dates 'YYYY-MM-DD'; rates returned as fractions)
xirr([{ d, v }])                      // v < 0 purchase, v > 0 value/sale → annual rate | null (Newton, then bisection)
annualized(value, cost, days)         // (value/cost)^(365/days) − 1 | null
livretA(flows, rates, until)          // same sign convention; rates = [{ from, pct }] → balance (cents) | null
deflate(value, cpiFrom, cpiTo)        // value × cpiTo / cpiFrom
fee(value, { pct, fixed?, min? })     // netResale(value, feeRule, ship) = value − fee − ship
perBooster({ eur, nb })               // eur / nb | null
taxCompare({ price, cost, since, at, nature: 'collection' | 'meuble' }, refs)
//   → { exempt, forfait, plusValues, abattement, gain, years, threshold, forfaitRate, pvRate }
dac7(sales, year, refs)               // → { cardmarket|ebay|vinted|leboncoin: { count, total, reached } }
DISCLAIMER
```

## 3. `data/invest/refs.json`: values and their checks (28/11/2026)

Budget used: 9 web searches. Pages read:
- service-public F2365;
- Banque de France « Cadre juridique » PDF (June 2026);
- Légifrance CSS L136-8 and CGI 150 VK;
- La Poste « tarif lettre suivie »;
- eBay.fr's help page for private sellers;
- Vinted's price list;
- the INSEE series through its SDMX API (one `curl`, generic user agent).

economie.gouv.fr and bofip.impots.gouv.fr answered 403 to the fetcher. I did not retry; their content came from official search snippets.

| Value | Figure | Source | verified |
|---|---|---|---|
| Livret A current | **1,7 % from 01/08/2026 to 31/01/2027** | service-public F2365 (arrêté du 28/07/2026) | true |
| Livret A 2025–2026 | 2,4 % 01/02/2025 · 1,7 % 01/08/2025 · 1,5 % 01/02/2026 | Banque de France, Cadre juridique (June 2026) | true |
| Livret A 2023 | 3 % from 01/02/2023 | Banque de France, annual report 2023 (search result on banque-france.fr) | true |
| Livret A 2008–2022 | 14 earlier changes (4 % in 08/2008 … 2 % in 08/2022) | from memory, BdF 2022 report given as the place to check | **false** |
| Livret A rules | quinzaines (1st and 16th), deposit counts from the next quinzaine, withdrawal from the start of its quinzaine, interest added on 31/12, ceiling 22 950 € | service-public F2365 | (text) |
| INSEE CPI | monthly, **base 2025 = 100**, idbank **011814630** (« Ensemble des ménages – France – Ensemble »), 2015-01 → 2026-11. Nov. 2026 = 102,78 is provisional and flagged `provisional`. The base-2025 average of 2025 is 100 (tested). | insee.fr series 011814630 | true |
| Cardmarket private seller | 5 % of the item price, not of shipping; tracked shipping above 25 € | help.cardmarket.com (blocks automated reads, as research E says) | **false** |
| eBay.fr private seller | 0 (EEA sellers; fees above 150 listings a month or shipping outside the euro zone) | ebay.fr help page id 4822 (updated 01/09/2026) | true |
| Vinted | 0 for the seller; the buyer pays the Vinted fee (usually 5 % + 0,70 €) | vinted.fr/pricelist | true |
| Leboncoin | 0 for the seller | none read | **false** |
| La Poste 2026 → 2027 | Lettre verte 20 g 1,52 → 1,67; Lettre verte suivie 20/100/250/500 g 2,02/3,60/5,74/7,91 → 2,17/3,84/6,26/8,48; R1 20 g 6,11 → 6,47; Colissimo 250 g 5,49 → 5,79, 1 kg 9,59 → 10,09 | laposte.fr pages | true |
| La Poste, two rows | Lettre verte 100 g 3,10 → 3,34; Colissimo 500 g 7,59 → 7,99 | research E only | **false** |
| Threshold | 5 000 € (per object or set sold together) | BOFiP 4151 | true |
| Taxe forfaitaire | 6 % (CGI 150 VK, 2° of 150 VI) + CRDS 0,5 % | Légifrance 150 VK; economie.gouv.fr « Vente d’objets précieux » | true |
| Plus-values, tax | 19 % | BOFiP 3788 (403 to the fetcher) | **false** |
| Plus-values, social levies | **17,2 %** (see below) | Légifrance CSS L136-8 (version in force 28/11/2026) and L136-7 | true |
| Abattement | 5 % per full year beyond the 2nd (exempt after 22 years) | BOFiP 3788 (search snippet) | true |
| DAC7 | reported when 30 sales or more, or more than 2 000 €, in a year; both limits must be under to be excluded | Légifrance CGI 1649 ter C, impots.gouv.fr « Revenus de plateformes collaboratives », BOFiP 13729 | true |

**17,2 % or 18,6 %: settled at 17,2 % from the text.**
- The LFSS 2026 sets CSG at 10,6 % for L136-6 and L136-7 (L136-8, I, 2°).
- But L136-8 **IV** keeps 9,2 % for « les plus-values mentionnées au 2° du I de l'article L. 136-7 ».
- L136-7 I 2° is « les plus-values mentionnées aux articles 150 U à 150 UC du CGI », and that range includes biens meubles (150 UA).
- So CSG 9,2 % + 7,5 % solidarity levy + 0,5 % CRDS = 17,2 %.
- The tax-free threshold and the abattement are the same for both regimes. An adviser should still confirm it; the UI keeps the general « vérifie sur impots.gouv.fr » disclaimer.

## 4. Screens

### 4.1 Investir › Portefeuille
- **Header:**
  - value of the sealed lots (cote × qty);
  - « Évolution ±X € (±Y %) » against what was paid;
  - « Payé X € · N produits · n sans cote · n sans prix d’achat ».
  - « Rendement » and « plus-value » are gone from the copy and the accessible names.
- **Performance** (complete lots only: cost, date and cote known; the others are counted in a note):
  - **Évolution annualisée**: XIRR on the purchase dates, shown only when the oldest lot is 365 days old or more. Otherwise « Après un an de détention : ton plus ancien achat a N jours ».
  - **Sur un Livret A: X €**: same amounts, same dates, real rates. « taux anciens : taux indicatif, à vérifier » appears when a pre-2023 rate is used.
  - **En euros constants: X €**: what was paid, in euros of the last CPI month, flagged « mois provisoire ».
  - **Valeur nette après frais de revente: X €**: Cardmarket commission, « taux indicatif, à vérifier »; shipping is paid by the buyer.
  - **Cartes de ta collection**: `col.stats().value`, loading the price files at idle if needed; links to `#/collection/cartes`.
- **Mes produits:** row = link to the product, plus a ⋯ button (44 px) that opens a menu:
  - « J’ai vendu » (`openSellSheet`);
  - « Modifier le lot » (qty, unit cost, date; or « Retirer de mon scellé », with « Annuler »);
  - « Voir la fiche ».
- **Ventes:**
  - total realised évolution;
  - per year: count, net received and realised évolution (€ and %);
  - rows: name, date · platform · qty, net received, realised évolution (« coût inconnu » without a cost);
  - ⋯ → « Supprimer cette vente » (« Annuler » puts it back);
  - pages of 20.
- **Suivis:**
  - objective, « ✓ sous ton objectif » (cote ≤ objective);
  - « plus bas depuis le … », from the product's own history, read at idle for up to 30 products, shown when at least 14 days;
  - « ±X % en 7 jours » (c7), the note;
  - ✎ opens « Objectif et note » (`watchSet`), or « Ne plus suivre » (with « Annuler »);
  - a line saying the alerts stay in the app for now.
- **Old TCGplayer leftovers row:** kept, with the same ⓘ.
- **States:**
  - empty: « Aucun produit scellé », « Parcourir le catalogue », plus the cards row when the collection has cards;
  - offline: « Catalogue indisponible » with « Réessayer »;
  - skeleton.
- **ⓘ:** title « Portefeuille »; explains each figure and the sources, then Cardmarket credit and the disclaimer.

### 4.2 Investir › Indices
- **Controls:**
  - era chips (order of `index.json`; the chosen one is scrolled into view; `ere` in the address and `prefs.investEra`);
  - « Tous · Displays · Coffrets Dresseur d’élite » (`type`); a group an era lacks is disabled, and the screen falls back to « Tous » with « type non suivi dans cette ère ».
- **Header:**
  - index value;
  - « Depuis la base ±X % » and « 30 jours ±Y % »;
  - « Base 100 le <first date of this series> · N produits comptés le <date> »: Méga-Évolution says 17 juin 2026;
  - the 30-day change is replaced by « Trop peu de produits pour 30 jours » when n < 8 (Platine 2, Base 3, HGSS 3, DP 6, B&W 7).
- **Chart:** `lineChart`, 30 j · 90 j · Tout, index format « 214,9 ». Under it, the sparse-data line computed from the series: « Un relevé le 30 déc. 2024, un relevé le 17 juin 2026, puis presque chaque jour depuis le 9 sept. 2026… ».
- **« Toutes les ères »:** a real `<table>` (Ère, Depuis la base, 30 jours, Produits). Era names are 44 px buttons that select the era, and the current row is highlighted.
- **ⓘ:**
  - the method (chained geometric mean, `int` only, no cases or single boosters, frozen and outlier quotes left out);
  - the sparse-data note and the n rule;
  - « past values can move a little once history is grouped by week (2027) »;
  - pistes = « pistes, pas des conseils ».
- **Pistes:**
  - the six sections of `sealed.ideas()`, with the rails, desktop arrows and « Tout voir » → `#/acheter/scelle?tri=…|type=suivis`;
  - a banner « Tendances passées : pistes, pas des conseils », with an ⓘ sheet;
  - language from `prefs.sealedLang`;
  - titles and subtitles reworded in the view, because `sealed.js` is MK2's:
    - « plus-values » → « Les plus fortes évolutions depuis … »;
    - removed: « la demande tient dans la durée », « à surveiller avant d’acheter », « prennent souvent de la valeur… », « une occasion pour certains… ».
- **States:** skeleton; offline « Indice indisponible » + « Réessayer »; « Pas encore d’indice » when the file is missing; pistes have their own error row.

### 4.3 Investir › Cotes and Outils
- **Cotes:** unchanged except for the « Évolution » wording.
- **Outils:** the list described in §1.

### 4.4 Tools
- **`#/outil/frais`:**
  - Inputs:
    - price;
    - platform (6; « Autre » asks for a %);
    - La Poste table « 2026 · 2027 », defaulting to the one in force today;
    - shipping, a select grouped by Lettre / Lettre suivie / Recommandé / Colis, with « Pas d’envoi » and « Autre montant »;
    - shipping paid by the buyer;
    - packaging.
  - Result:
    - « Net reçu »;
    - « X % du prix part en frais »;
    - itemised lines; each La Poste row shows its table and « taux indicatif, à vérifier » when unverified;
    - a warning when Cardmarket, more than 25 € and untracked.
  - Source line.
- **`#/outil/booster?serie=`:**
  - an extension select grouped by bloc: only sets with an `l === 'int'` product that has `nb` and a cote;
  - default = last choice, otherwise the most recent; the address changes only when the person picks;
  - rows sorted by € per booster: « Mini Tin (Mew) », « 2 boosters · cote 39,69 € », « ×3,36 le prix constaté (36,00 €) » from `prixRefs().kinds[refKey(p)].constate` (nothing for halfbox, tins and the like);
  - a caption with the prix constaté's basis, place, date and source.
- **`#/outil/fiscalite`:**
  - Inputs:
    - sale price;
    - purchase price, or « inconnu ou sans preuve »;
    - bought on, sold on;
    - nature, a radio segmented control « Objet de collection / Bien meuble ordinaire », with an ⓘ on what an objet de collection is.
  - Result:
    - « Pas d’impôt » at 5 000 € or less;
    - otherwise taxe forfaitaire against « Sur option : régime des plus-values », with gain, full years, abattement and rates (unverified ones marked);
    - the lower one gets an accent edge, described factually (« Le montant le plus bas ici »);
    - for a meuble, the plus-value only, and « pas de gain : … pas déductible ».
  - DAC7 counter per platform from the sales journal:
    - year switch;
    - two bars (sales/30, €/2 000);
    - « seuil atteint »;
    - « Être déclaré ne veut pas dire être imposé ».
  - « Pages officielles »: 7 links (`target="_blank" rel="noopener noreferrer"`) and the date they were checked.

Every new screen has:
- an ⓘ sheet;
- an empty, offline and skeleton state;
- 44 px targets;
- accessible names;
- repeated rows that keep `.row`'s `content-visibility`.

Copy follows §1.8:
- « Évolution »;
- the date and source of every figure;
- « dès … · toutes langues » in the objective sheet;
- « prix constaté »;
- no forbidden word (tested).

## 5. Tests (port 8816)

| Command | Result |
|---|---|
| `python -P tools/tests/invest_test.py --port 8816` | **14/14**, no JavaScript error (§5.1) |
| `python -P tools/shots.py --port 8816 --only inv --width 390,1280 --themes light,dark` | first full run: 328 captures, **0 problems** |
| `python -P tools/shots.py --port 8816 --only inv --width 320,390,1280 --themes light,dark` (after the last fixes) | **492 captures, 0 problems** (the only 404 is the expected `data/manifest.json`) |
| `python -P tools/tests/router_test.py --port 8816` | stops at 108c (see §6). The same file run from a scratch copy without 108c/108d (last run): **207/213**. Of the 6 failures, 4 are 108's phase-A stub expectations for INV's screens (ⓘ title « Mon scellé », « Bientôt disponible » on Indices, Outils, Fiscalité). The other 2 are CAL's (108 on Sorties and Sortie). 103 `#/outil/booster` passes: the default set is not written into the address. 108b (exact disclaimer at the bottom of a tool, with ’), 108e–g (unknown tool) and 109 pass. |
| `python -P tools/tests/store_test.py --port 8816` | 16/16 |
| `python -P tools/tests/store_v3_test.py --port 8816` | 14/14 |
| `python -P tools/tests/data_test.py --port 8816` | 21/21 |
| `python -P tools/tests/sw_test.py --port 8816` | 12/12 |
| `python -P tools/tests/wave1_test.py --port 8816` | only the known check 3 fails (`navigate` → `#/acheter/envies`, INT) |
| `python -P tools/market/test_market.py --port 8816` | all pass |
| Scratch scripts (not in the repo): smoke at 320 and 390 px, light and dark; offline and skeleton states; « J'ai vendu » from ACH's product page | 0 page errors, 0 overflow. Offline: the 5 screens show their offline state with « Réessayer », a skeleton while the file comes back, then the content. The product-page sheet is styled, the sale is recorded and Portefeuille shows it. |

### 5.1 What `invest_test.py` covers
- **xirr:**
  - −1000 on 01/01/2021, −1000 on 01/01/2022, +2310 on 01/01/2023: exactly 10 %;
  - −1000 → +1210 over 731 days: 1,21^(365/731) − 1;
  - a 10 % loss;
  - no positive flow, empty or invalid input → null;
  - a ×4 in one month (bisection fallback).
- **annualized:** known values; invalid input → null.
- **livretA**, against hand computations with the real rates of `refs.json`:
  - 1 000 € on 10/01/2025 read on 01/01/2026 = **1 020,33 €** (1 quinzaine at 3 %, 12 at 2,4 %, 10 at 1,7 %, added on 31/12);
  - two quinzaines at 3 % = 1 002,50 €;
  - a deposit on the 1st counts from the 16th;
  - a withdrawal mid-way;
  - crossing 31/12 and then the 1,5 % rate of 01/02/2026 = 1 002,75 €;
  - before the first rate → null.
- **deflate:** known value; with the INSEE values, 1 000 € of Jan. 2023 = 1 091,93 € of Oct. 2026.
- **fee / netResale / perBooster:** known values.
- **taxCompare:**
  - 5 000 € is exempt, 5 000,01 € gives 325,00 €;
  - 6 years: abattement 20 %, 390 € or 1 158,40 €;
  - 2 years: 0 %; 3 years: 5 %;
  - anniversary not reached;
  - meuble 16 years;
  - unknown cost;
  - loss;
  - 22 years and more;
  - meuble under the threshold.
- **dac7:**
  - 29 sales / 2 000 € → not reached;
  - 30 sales → reached;
  - 2 000,01 € → reached;
  - fees deducted;
  - other year ignored;
  - only the four platforms.
- **refs.json:**
  - every value has src (https) and verified;
  - Livret A in force is 1,7 % since 01/08/2026 (verified);
  - rates are in order;
  - CPI is base 2025, monthly from 2015, and the 2025 average is 100;
  - La Poste tables for 2026 and 2027;
  - `DISCLAIMER` is the exact §1.8 text with ’.
- **Forbidden words:** none of placement, rendement, investis, achète, vends, bon plan, opportunit…, prix conseillé in INV's 12 JS files.
- **openSellSheet in Chromium:**
  - partial sale (1 of 3; fees estimated at 6,00 €, ship 7,99; sale cost 49,90, bought 2024-03-01; lot 2 left; toast);
  - full sale (lot removed, cost 99,80, Vinted, date kept);
  - « Annuler » (lot back, sale gone);
  - qty 3 of 2 refused with « Tu n’en as que 2. » and nothing changed;
  - lot lowered after opening (re-read at submit);
  - invalid price;
  - Escape → null;
  - 4 invalid inputs → null, no sheet;
  - card sale (finish quantity lowered).

### 5.2 Screenshots I looked at
- Portefeuille: empty, filled, ⓘ, « J’ai vendu » (dark), objective sheet. Checked at 320 dark, 390 light and 1280 light.
- Indices: Méga-Évolution, Écarlate et Violet ETB (dark), Platine (small n), pistes, 1280 dark.
- Tools at 390: Frais (2027), Prix par booster (151), Fiscalité (meuble, dark).
- Fiscalité at 1280.
- The offline and skeleton screens.
- The sale sheet on ACH's product page (dark).

Fixes made after looking:
- the sparse-data line;
- the dangling « · » in the header;
- a seg control that was too wide on desktop;
- table alignment;
- product names in the booster tool;
- watch-note separators;
- lot rows at 320 px;
- guillemets kept on one line;
- the cards row in the empty state.

## 6. Requests to other owners

- **INT / NAV, `tools/tests/router_test.py` scenario 108** (I only changed `DISC`):
  - `#/investir/portefeuille`: the ⓘ title is now « Portefeuille »;
  - `#/investir/indices`, `#/investir/outils`, `#/outil/fiscalite`: drop the « Bientôt disponible » condition; their ⓘ titles and the disclaimer still match;
  - remove **108c/108d** (the Indices stub link is gone, as the task asked). The 15 s timeout at 108c stops the run, so 108e–g and 109 do not run until it is removed.
  - A possible replacement for 108c: `#/marche/scelle?vue=pistes` → `#/investir/indices` and `#v-invest .iv-pistes` attached.
- **MK2 / INT, `js/data/sealed.js` `ideas()`:** the source texts still contain:
  - « Les plus belles plus-values » (« plus-value » as gain wording);
  - « la demande tient dans la durée »;
  - « à surveiller avant d’acheter »;
  - « Les produits prennent souvent de la valeur… »;
  - « une occasion pour certains, un signal d’alerte pour d’autres ».

  Indices rewrites them before display, so the screen is clean. The data module could carry the neutral texts (INT's §1.8 grep will see them there). ACH reports the same thing.
- **INT, `tools/shotsteps/nav.json`:** `nav-acheter-pistes` (`#/acheter/scelle?vue=pistes`) now shows the catalogue; the pistes are in Investir › Indices (`tools/shotsteps/inv.json` covers them). `V-MKT.json` `mkt-pistes*` can be retired (as ACH says).
- **INT, `LISEZMOI.md`:** Investir now has a portfolio with performance, Livret A and inflation comparisons, a sales journal, index by era, and three tools.
- **The owner, by hand:**
  - check Cardmarket's private-seller commission (5 %) and the « envoi suivi au-dessus de 25 € » rule on help.cardmarket.com, then set `verified: true` in `refs.json`;
  - the same for the 19 % rate (BOFiP 3788 blocked the fetcher), Leboncoin's seller fees, and the two La Poste rows taken from research E.

## 7. Decisions this spec did not take

1. **`DISCLAIMER` lives in `js/features/invest.js`**, with ’. `investir/outils.js` re-exports it for old imports.
2. **The refs loader is in `js/views/investir/refs.js`.** `invest.js` stays pure; `sell.js` and the views import the loader.
3. **Sign convention:** `xirr` and `livretA` take v < 0 for money paid and v > 0 for money received or withdrawn. `livretA` returns the balance including the interest of completed quinzaines (what a closure on `until` would pay). The 22 950 € ceiling is ignored.
4. **Portfolio performance uses the lots still owned** (complete ones). Sold lots are in Ventes, with their own realised évolution. Évolution annualisée = XIRR, shown after 365 days.
5. **« En euros constants »** = amount paid, inflated to the last CPI month. Shown only if every complete lot's month is in the series (2015 onwards).
6. **« Valeur nette après frais de revente »** = value − Cardmarket commission. On Cardmarket the buyer pays shipping, so no postage is subtracted.
7. **« Sous ton objectif »** compares the cote (trend) with the objective. ACH's product page also shows « dès … » under the objective.
8. **DAC7:**
   - each journal entry is one sale;
   - amount = price − platform fees (the directive's « contrepartie »);
   - only Cardmarket, eBay, Vinted and Leboncoin are counted (in person and « autre » are not platforms);
   - reached = 30 sales or more, or more than 2 000 €.
9. **taxCompare:**
   - full years by anniversary;
   - when exempt, forfait = 0 (collection) and plus-values = 0 when the cost is known;
   - unknown cost → plus-values null (only the taxe forfaitaire applies to a collection object);
   - meuble → forfait null;
   - the 5 000 € test is on the sale price.
10. **30-day index change hidden below 8 products counted** (MK2 said « small n », with no number).
11. **Booster tool:** the default set does not write `serie` into the address, which keeps router check 103 green. Only `int` products are shown, and « × prix constaté » is left blank when the type has no reference.
12. **Pistes in Indices** follow `prefs.sealedLang`, with no language selector there. Their « Tout voir » links lead to Acheter's catalogue (cross-tab).
13. **Sale sheet:**
    - fees are pre-filled from the platform rule until the person types;
    - the last platform is remembered in `prefs.toolInputs.sell`;
    - a card sale lowers that finish's quantity;
    - the sale date cannot be in the future.
14. **Lot actions sit in a ⋯ menu**, not as row buttons, so the rows fit at 320 px. « Modifier le lot » is a small sheet in the portfolio, separate from ACH's product sheet.
15. **Wider ranges than required:** CPI from 2015 and Livret A from 2008, so older lots are covered. The pre-2023 rates are marked unverified, and the UI says so on the Livret A row.

## 8. Limitations

- **Livret A:** before 02/2023 the rates come from memory (`verified: false`). The ceiling is not applied.
- **Index:** sparse before 09/2026 (one point in 12/2024, one in 06/2026). The UI says so.
- **« Plus bas depuis le … »:** depends on our history (daily only since 09/2026), so it can be early.
- **Fiscalité:** gives general rules. Whether a card is an « objet de collection » is a question of fact, and the ⓘ says so. Business activity (BIC) is only mentioned.
- **TRI:** sales are not included in the flows.
- **Date inputs:** they follow the browser's locale in tests (mm/dd/yyyy in headless Chromium). Devices set to French show dd/mm/yyyy.
