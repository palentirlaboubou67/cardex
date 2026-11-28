# R-MK2: review of MK2 (market data additions, SPEC-ETAPE1 §4.4)

## Verdict: OK, with one fix

MK2's work meets §4.4. Everything I checked was correct, including the index (recomputed independently) and the
`nb` rules (checked on the whole catalogue). Byte-identical rebuilds, the JS readers and their behaviour when files are missing also hold.

I fixed one real problem in MK2's test file. Nothing else needed changing.

## 1. Fixed

| File | Problem | Fix |
|---|---|---|
| `tools/market/test_market.py` (end-to-end test, `index.json` size check) | The test rebuilds `index.json` from the real, committed `data/market/hist/` and required it to stay under 60 KB. No spec sets that limit. `hist/` grows every day: about 490 B per new date (21 series), then about 1/7 of a date per day once compaction starts on 7 January 2027. The test would start failing around spring 2027 with nothing wrong. MK2's own estimate at the history cap is about 100 KB. | The test now bounds the size per point instead of the total: at most 30 B per point (date, value to the cent, `n`). Today it is 23.4 B. Still caught: an index whose values are not rounded measures 32.3 B per point and fails. A realistic worst case (index above 1000, three-digit `n`) is about 25 B. |

Re-tested after the fix: `python -P tools/market/test_market.py --port 8823` passes every test, with the line « index.json : 30.6 Ko, 23.4 octets par point (30 au plus) ».

## 2. How I checked

### Tests (port 8823)
| Command | Result |
|---|---|
| `python -P tools/market/test_market.py --port 8823` (before and after the fix) | All tests pass |
| `python -P tools/tests/data_test.py --port 8823` | 21/21 |
| `python -P tools/tests/store_test.py --port 8823` | 16/16 |
| `python -P tools/tests/store_v3_test.py --port 8823` | 14/14 |
| `python -P tools/tests/router_test.py --port 8823` | 210/210 |
| `python -P tools/tests/sw_test.py --port 8823` | 12/12 once, 10/12 twice. The two failures are « nouvelle VERSION » and « passage depuis la v1 »: the expected VERSION hash changed during the run. Other reviewers were editing `js/state/collection.js` and `js/views/decks.js` at that moment, and VERSION hashes every shell file. Not MK2's files. |
| `python -P tools/tests/wave1_test.py --port 8823` | Fails on: (1) NAV's `navigate` redirect (`#/acheter/envies`, already requested from INT by MK2 and STATE); (2) live `assets.tcgdex.net` images blocked by CORS during the run (network). Not MK2's files. |

### Spec points, one by one
- **`nb`.** I checked every product of the rebuilt `sealed.json` by kind:
  - all 128 international ETBs: 9 since Écarlate et Violet; 10 for Destinées Occultes, La Voie du Maître, Destinées Radieuses, Célébrations, Pokémon GO and Zénith Suprême; 8 for the other sets; null for Pokémon Center, « Plus », empty, Légendes Brillantes, Majesté des Dragons and Générations;
  - displays, half displays, bundles, blisters, mini tins and boosters;
  - the 121 international and 33 Japanese single boosters with null (fun packs, sampling packs, Dollar Tree, First Partner and promo packs).
  No wrong count found. The spec's « ETB 9 » is refined for older sets; that is documented and more accurate.
- **`fs`.** Present for 3,061/3,061 products, in `YYYY-MM-DD` format. The 120 products dated 2007-01-01 are Cardmarket's placeholder date (documented by MK2).
- **`histx`.**
  - Confirmed in the cached guide: 0 of 3,061 sealed rows have `avg1` (only `avg`, `low`, `trend` and `trend-holo`), so adding `av` is justified.
  - Same 332 file names as `hist/`, and every `histx` id is in the same `hist` file. Columns are aligned on `d`, and the files are minified UTF-8.
- **`index.json`.**
  - I recomputed `sv`, `me`, `xy` (all, box, etb) and `base` with my own implementation, starting from `sealed.json`, `data/sets.json` and `hist/`.
  - `d`, `v` and `n` are identical on every date.
  - The format follows the spec, plus `built`.
- **Daily runs repeat without changes, and nothing is written when a source is broken.** `python -P tools/build_market.py --offline --out <copy of data/market>`:
  - `index.json`, `sealed.json`, `hist/` and `histx/` are byte-identical to the real files; the log says « histx : 0 fichiers modifiés ».
  - The only `meta.json` difference is `guide` and `nonsingles` rolling back to the older cached guide. This behaviour predates MK2, who restored those keys by hand, as reported.
  - The real `data/market/` was not touched.
- **`data/refs/prix.json`.** Every figure matches research A §2 (Pokécardex: 5,99 / 17,99 / 35,99 / 55,99 / 107,82 / 215,64 €) and research E §3 (6,99 / 17,99 / about 36 / 55,99 / 239,90 €). Each figure has its date, its source and the labels « prix public indicatif » and « prix constaté ». « prix conseillé » is not used anywhere.
- **JS readers** (`js/data/sealed.js`).
  - The `index()`, `prixRefs()` and `boosters()` additions are in place, and the old API is unchanged.
  - Missing file: returns null. Server error: rejects with a `NetError`, and the next call tries again (MK2's tests).
  - `indexPoints()` returns `[{d, v, n}]`, which `lineChart` accepts.
- **Stdlib only, and comments in French**, in `index.py`, `histx.py` and the builder.

### Chromium (Playwright, port 8823, service workers blocked, product photos replaced by a 1×1 image)
- **Routes:** `#/acheter/scelle`, `#/produit/903955` (ETB), `#/produit/903948` (tripack), `#/investir/portefeuille`, `#/investir/indices`, `#/marche/scelle` (redirect) and `#/outil/booster`.
- **Sizes:** 320×700, 390×844 and 1280×800, light and dark: 42 captures.
- **Results:**
  - no horizontal overflow;
  - no page error;
  - the only console error is the expected 404 on `data/manifest.json` (absent in local development);
  - no request to any shop domain.
- **Probes run in the page:**
  - `boosters()` gives 36, 18, 9, null (Pokémon Center ETB), 3 and 1;
  - `refKey()` gives `tripack` for the 3-booster blister;
  - `index()` returns 11 eras, base 2024-12-30, built 2026-11-27;
  - `prixRefs()` returns 6 kinds;
  - with `index.json` and `prix.json` answering 404 (old deploy), the readers return `[null, null]` and `boosters()` still returns 9.
- **Screenshots I looked at:** Scellé at 320 light, ETB product at 390 dark, tripack product at 1280 dark. They are correct. The only defect is the grey cover drawn over the « Demi-display » row text, which predates this work and which MK2 already reported to ACH.

## 3. Open (not MK2's files, or not a defect)
- **INT, `.github/workflows/site.yml`:** add `data/market/histx data/market/index.json` to the `git add -A --` list, as MK2 requested.
  - Without it, CI builds them every day but never commits them, while the committed `meta.json` advances `histx.last`.
  - Each day's `histx` point would then be lost, and `meta.histx` would no longer match the files.
- **INT, `tools/release.py`:** `data_manifest()` would list the 332 `histx` files (manifest 719 → 1,051 entries, fetched at every start), although no screen reads them in step 1. MK2's suggestion to skip `data/market/histx/` stands.
- **INT, `tools/tests/wave1_test.py`:** expect `#/acheter/envies` and the `buy` tab after `navigate` (NAV change, SPEC-ETAPE1 §3).
- **ACH, `css/views/marche.css`:** `.p-gen` covers the whole row in the sealed list, because `.row .sq` has no positioning. MK2's suggested fix stands: `.row .sq:has(> .p-gen) { position: relative; }`.
- **INV, for later use:**
  - The Méga-Évolution series starts on 2026-06-17, not on the top-level `base`; show each series' own first date.
  - Old eras have a small `n` (Platine 2, HeartGold SoulSilver 3, Base 3 at the latest date): show `n` and hide the 30-day change when it is small.
  - `refKey()` does not look at the language: a Japanese booster would be compared with the French list price. Filter on `l === 'int'` in `#/outil/booster`.
  - When `hist/` compacts daily points into weekly ones (from January 2027), past index values are recomputed on fewer dates and can move slightly. « Depuis la base » is therefore not frozen.
- **Size, for information:** `nb` and `fs` add 82.8 KB raw and 7.8 KB gzip to `sealed.json` (+5.5 %). `histx` adds about 34 KB raw a day, and its 332 files are all rewritten each day, the same pattern as `hist/`.
