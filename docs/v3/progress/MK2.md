# MK2: market data additions (SPEC-ETAPE1 §4.4), final report

All five §4.4 items are built and all tests pass. Two numbers to know first:
- `index.json` is 30.6 KB (limit 60 KB). It will grow (§5).
- `histx` is 105 KB for its first day and grows about 34 KB a day, so about 13.8 MB raw after 400 days (§5).

Cardmarket's price guide has no `avg1` for sealed products: 0 of 3,061 rows have it, and none have `avg7` or `avg30`
either. The spec's `a1` field will therefore stay empty, so I also store `av` (Cardmarket `avg`, the average sale
price). See §7.1.

## 1. What I built

| File | Status | What it does |
|---|---|---|
| `tools/market/sealed.py` | changed | `boosters()` gives the booster count (`nb`). `first_seen()` gives the Cardmarket `dateAdded` (`fs`). `catalogue()` writes both fields. |
| `tools/market/index.py` | new | Sealed index by era. Stdlib only. |
| `tools/market/histx.py` | new | Daily `histx/` store: append-only, idempotent, 400-day window. Stdlib only. |
| `tools/build_market.py` | changed | The daily run also records the `histx` point and rebuilds `index.json`. Nothing is written if a source is broken, as before. |
| `tools/market/test_market.py` | changed | New tests, listed in §3. |
| `js/data/sealed.js` | changed | Products gain `nb` and `fs`. New `boosters()`, `refKey()`, `index()`, `indexPoints()`, `INDEX_GROUPS`, `prixRefs()`. The existing API is unchanged. |
| `data/refs/prix.json` | new | Reference prices kept by hand, with sources and dates (§4). |
| `data/market/index.json` | new, generated, versioned | 11 eras, 21 series. |
| `data/market/histx/*.json` | new, generated, versioned | 332 files, first point dated 2026-11-26. |
| `data/market/meta.json` | changed | New keys `histx` and `stats.index` (see §6). |
| `data/market/sealed.json`, `data/market/prices/` | rebuilt (gitignored) | Built from the cached guide of 26/11, now with `nb` and `fs`. |

### 1.1 JS API for ACH, INV and CAL (`js/data/sealed.js`)

```js
p.nb                      // boosters in the product, or null if unknown (never an estimate)
p.fs                      // 'YYYY-MM-DD' Cardmarket dateAdded, or null. 120 products show 2007-01-01, which is
                          // Cardmarket's placeholder for products that existed when its catalogue was created
boosters(p | id)          // → p.nb or null
refKey(p)                 // → 'tripack' for a 3-booster blister, otherwise p.k (the key used in prix.json)
await index()             // → { v, base, built, eras: { me: { name, all: {d, v, n}, box?, etb? }, … } } | null
indexPoints(idx, era, group = 'all')  // → [{ d, v, n }] for lineChart; [] when the era or group is missing
INDEX_GROUPS              // ['all', 'box', 'etb']
await prixRefs()          // → { v, updated, labels: { pp, constate },
                          //     kinds: { booster|tripack|bundle|etb|halfbox|box: { pp: ref | null, constate: ref | null } } } | null
                          // ref = { eur, date, basis, basisName, where, approx, src: { name, url } }
```

How the readers handle errors:
- **Missing file** (an old deploy, or a file absent from the manifest): the reader returns `null` and makes no request. Tested.
- **Offline or server error**: the reader rejects with a `NetError`, like `load()` does. The next call tries again.
- **Bad entries**: removed. This covers bad dates, series of unequal length, eras without an `all` series, and reference prices without a price.

## 2. The rules

### 2.1 `nb` (booster count)
- **A count written in the name wins:** « (18 Boosters) », « N-Pack Blister », « N-Pack Klappblister », « N-Pack Binder Blister ».
- **Single booster:** 1. Sampling packs, 3-card fun packs, Trick or Trade packs, First Partner packs and 1-card JP gym boosters get `null`.
- **International products only** (Japanese products get only the two rules above):
  - display 36, except « Enhanced » and the bonus-pack display, which get `null`;
  - half display 18;
  - bundle 6, except Trick or Trade bundles and combos;
  - mini tin 2, except empty tins and packs of several tins;
  - other blisters: only a count written in the name. « Premium Checklane » and « Stage 1 » blisters get `null`.
- **ETB:**
  - 9 for sets released since Écarlate et Violet (31/03/2023);
  - before that, 8 for main sets;
  - 10 for Destinées Occultes, La Voie du Maître, Destinées Radieuses, Célébrations, Pokémon GO and Zénith Suprême;
  - `null` for Pokémon Center ETBs, « Plus » ETBs, empty ETBs, Légendes Brillantes, Majesté des Dragons and Générations.

### 2.2 `index.json`
- **Era:** the `bloc` of the product's set in `data/sets.json`.
- **Groups:**
  - `all`: every kind except cases and single boosters;
  - `box`: displays plus half displays;
  - `etb`: ETBs only.
- **Products counted:** `l=int` only. The set must be listed in `data/sets.json`; trainer kits are left out.
- **Base:** 100 on the group's first history date. That is 2024-12-30 for every era except Méga-Évolution, which starts on 2026-06-17.
- **Method:** chained geometric mean of the price relatives of products priced on two consecutive history dates.
- **Excluded at a date:**
  - frozen trends: price unchanged for more than 30 days at that date;
  - outlier relatives: more than ×3 or ÷3 between dates 31 days apart or less, more than ×10 or ÷10 over a longer gap.
- **No usable relative at a date:** the index keeps its level and `n` is 0.
- **Dropping weak series:** a group is dropped when its median `n` after the base is below 5. An era is dropped when its `all` series is dropped.
- **`n`:** the number of products counted at each date.
- **Rounding:** values have 2 decimals.

## 3. How I tested

| Command | Result |
|---|---|
| `python -P tools/market/test_market.py --port 8813` | **All tests pass.** |
| `python -P tools/tests/data_test.py --port 8813` | 21/21 |
| `python -P tools/tests/store_test.py --port 8813` | 16/16 |
| `python -P tools/tests/sw_test.py --port 8813` | 12/12 |
| `python -P tools/tests/router_test.py --port 8813` | 210/210 |
| `python -P tools/tests/wave1_test.py --port 8813` | 17/18. The failure is NAV's notification route change, not my files (§6). |

The new tests in `test_market.py`:
- **`nb` on real names** from the cached Cardmarket catalogue: 26 named products, plus all 501 blisters, which get a count only when the name says « N-Pack ».
- **Index:**
  - chaining checked against hand-computed geometric means;
  - a frozen trend is excluded only after 30 days;
  - outlier relatives are dropped, and a ×8 move over 18 months is kept;
  - the level is kept when `n` is 0;
  - cases, boosters, Japanese products and unknown sets are left out;
  - the median-`n` rule;
  - era mapping against the real `data/sets.json`, and `sets.json` missing.
- **`histx` idempotence:**
  - the same day read twice gives one point and unchanged files;
  - an older day is refused;
  - columns stay aligned on `d`;
  - an old file without `av` still loads;
  - a value that disappears on a same-day re-read is removed;
  - the 400-day window works;
  - a corrupt file is refused.
- **JS readers in Chromium:**
  - an old `sealed.json` without `nb`;
  - `index.json` and `prix.json` missing (404, then absent from a manifest, with no request made);
  - a 503, then a successful retry;
  - no page errors.
- **End to end:**
  - every product has `nb` and `fs`;
  - `index.json` structure, era order and size;
  - `histx` uses the same file names as `hist/`;
  - a second run with the same `createdAt` leaves `hist`, `histx`, `index.json` and `sealed.json` byte-identical;
  - a truncated guide gives exit code 2 and changes nothing.

Real data was rebuilt with `python -P tools/build_market.py --offline` three times:
- `hist/` checksums were identical before and after every run;
- a second run on the same guide gave « histx : 0 fichiers modifiés ».

Chromium smoke test (my own script, port 8813):
- routes: `#/acheter/scelle`, `#/produit/903955`, `#/investir/portefeuille` and the redirected `#/marche/scelle`;
- at 390×844 and 1280×800, light and dark;
- result: no console errors, no horizontal overflow;
- in the page, `boosters()` returned 9 for the Règne Delta ETB, `index()` returned 11 eras and `prixRefs()` returned the ETB entry.

I looked at the screenshots. The only visual problem predates this work (§6, ACH).

## 4. Numbers

| What | Value |
|---|---|
| `index.json` | 31,331 B raw (30.6 KB), 4,204 B gzip. 11 eras, 21 series, 64 dates (Méga-Évolution 63). `built` = 2026-11-27 |
| `histx/` | 332 files, 105,382 B raw for 1 day, 27,065 B gzip. About 34.4 KB raw per added day, so about 13.8 MB raw at 400 days |
| `histx` contents (one day) | `av` for 2,906 products, `lo` for 2,648, `a1` for 0 |
| `nb` coverage (international products) | box 104/107, halfbox 51/51, etb 81/128, bundle 33/41, blister 281/370, tin 119/454 (mini tins), booster 218/339 |
| `nb` coverage (Japanese products) | booster 146/179, nothing else |
| `fs` | 3,061/3,061 products, of which 120 show 2007-01-01 |

Index values on 2026-11-27 (base 100):

| Era | all | box | etb | Starts |
|---|---|---|---|---|
| Méga-Évolution | 84.43 (n 129) | 80.99 | 75.30 | 2026-06-17 |
| Écarlate et Violet | 214.96 (n 204) | 181.28 | 266.39 | 2024-12-30 |
| Épée et Bouclier | 232.83 (n 196) | 190.07 | 293.02 | 2024-12-30 |
| Soleil et Lune | 247.74 (n 82) | 284.11 | 390.79 | 2024-12-30 |
| XY | 312.65 (n 51) | 260.72 | 341.32 | 2024-12-30 |

Older eras have `all` only:

| Era | all | n |
|---|---|---|
| Noir & Blanc | 292.35 | 7 |
| HeartGold SoulSilver | 192.85 | 3 |
| Platine | 188.29 | 2 |
| Diamant & Perle | 332.02 | 6 |
| EX | 289.17 | 15 |
| Base | 172.73 | 3 |

These are in line with research E's medians: ×2.1 SV, ×2.5 SWSH, ×2.95 SM, ×2.7 XY.

`data/refs/prix.json` (Règne Delta, figures from research A §2 and research E §3, recorded 28/11/2026):

| Kind | Prix public indicatif (Pokécardex, via research A) | Prix constaté (research E) |
|---|---|---|
| booster | 5,99 € | 6,99 € (Fnac and Cultura, via Chocobonplan) |
| tripack | 17,99 € | 17,99 € |
| bundle | 35,99 € | 36 € (« environ », `approx: true`) |
| etb | 55,99 € | 55,99 € |
| halfbox | 107,82 € | none |
| box | 215,64 € | 239,90 € (Play-in; mass retailers don't sell displays) |

Where the two disagree (booster, bundle, display), both are kept, each with its own label and source. I fetched nothing: Pokécardex, the shops and Cardmarket were not contacted.

## 5. Limitations
- **`a1` is always empty for sealed products**, because the guide has no `avg1` for them. That is why `av` was added.
- **The index is sparse before September 2026:** one point in 12/2024, one in 06/2026, then daily from 09/09/2026. The first link covers 534 days.
- **Old eras count few products.** Platine has `n` of 2 at the latest date while its median is 5. INV should show `n` and hide the 30-day change when `n` is small.
- **`index.json` will grow with `hist/`.** `hist/` keeps 120 days of daily points, then weekly points up to 2 years. At that cap (about 207 dates) the file is about 100 KB raw, about 13 KB gzip. If 60 KB raw must hold, the fix is to share `d` once per era, which changes the format, so I didn't do it.
- **`histx` will reach about 13.8 MB raw and goes into the site build** (§6).
- **Some sets get no era.** A few sealed products belong to sets missing from `data/sets.json` (Gym, Base Set 2, Legendary Collection, Skyridge and others), so they are in no era, as the spec says.
- **`nb` is `null` for coffrets, decks, prerelease kits, regular tins and Japanese boxes.** No rule was safe for them. I also left Build & Battle boxes (4 boosters) at `null`, because the spec says « else null ».

## 6. Requests to other owners

**INT:**
1. In `.github/workflows/site.yml`, step « Données versionnées », add **`data/market/histx data/market/index.json`** to the `git add -A --` list. The line becomes:
   ```
   git add -A -- data/market/hist data/market/histx data/market/index.json data/market/meta.json \
     data/market/cm-map.json data/market/sealed-img.json data/sets.json data/sets data/cards-index.json \
     data/cardimg.json img/sets img/sym data/scan
   ```
   `data/refs/prix.json` is kept by hand and never changed by CI, so it only needs the normal commit.
2. `tools/release.py` `data_manifest()` hashes every file under `data/`, so the 332 `histx` files go into `data/manifest.json`. That is 719 → 1,051 entries, about 15 KB raw more, in a file the app fetches at every start. No screen reads `histx` in step 1. I suggest skipping `data/market/histx/` in the manifest, and optionally in `_site`, until a screen needs it.
3. In `tools/tests/wave1_test.py`, « message navigate » still expects `#/marche/envies` and the `market` tab. Since NAV's change (SPEC-ETAPE1 §3) the right answer is `#/acheter/envies` and `buy`.
4. The wording grep for « bon plan » may match the source name « Chocobonplan » and its URL in `data/refs/prix.json`. It is a site name used as a source citation, not advice.
5. `data/market/meta.json` changed, and is versioned:
   - added `histx` (last `createdAt` 2026-11-26T09:08:54+0100) and `stats.index`;
   - I put the committed `guide`, `nonsingles`, `stats.prices` and `stats.sealed` back by hand. An offline run with the older cached guide (26/11) had rolled them back from 27/11. They are information only, and CI rewrites them on its next run.

**ACH** (owns `css/views/marche.css` in phase B): this bug was already in the committed `HEAD`. I checked by serving a `git archive` export.
- **What you see:** in the sealed list, rows without a photo show a grey band and the set code (« DLR ») or the « 30ᵉ » logo over the row text, at every width.
- **Cause:** `.p-gen` is `position: absolute; inset: 0`, but `.row .sq` (in `css/base.css`) has no positioning, so the cover fills the whole row.
- **Suggested fix:** `.row .sq:has(> .p-gen) { position: relative; }` in `marche.css`.

**INV:**
- Use `n` from the index (§5).
- `boosters()` returns 1 for a single booster, so a set's booster row works as the reference in `#/outil/booster`.
- « × prix constaté » should use `prixRefs().kinds[refKey(p)].constate`. Note that `halfbox` has no constaté price.

**CAL:**
- A calendar type's fallback price is `prixRefs().kinds[type]?.pp`.
- The label is `labels.pp` (« prix public indicatif »), with `src` and `date`.

## 7. Decisions the spec did not take
1. **`histx` stores `av` (Cardmarket `avg`) next to `a1` and `lo`.** Cardmarket publishes no `avg1` for sealed products, and PLAN §5 asks to keep « le prix moyen ». `a1` stays in the file in case Cardmarket adds it later. Readers treat a missing column as all `null`, and a column with no value is not written. Values are raw guide values in cents, never the `-holo` fields. The 0.02 € floor becomes `null`. `lo` is not filtered for plausibility (the catalogue's `low` is), so later uses can choose their own filter.
2. **When `histx` adds a point.** It appends when the guide's `createdAt` is not older than `meta.histx.last` and its day is not before the last recorded day. Re-reading the same day replaces that day's values.
   - Locally, the cached guide (26/11) is older than the `hist` point of 27/11, so `hist` was left alone but `histx` got its first point dated 26/11.
   - This is the real guide of that day, not a backfill from the Internet Archive. CI appends the next days.
3. **`histx` keeps 400 days and drops anything older**, as written in the spec. Compaction is for later.
4. **Index details the spec left open:**
   - outlier relatives are dropped;
   - « fewer than 5 products » is read as « median `n` below 5 »;
   - `box` includes half displays;
   - `built` is the last history date;
   - eras follow the display order of `data/sets.json`.
5. **`nb` goes further than the spec's list,** so that « € par booster » is not wrong for older products:
   - single booster = 1;
   - ETB = 8 or 10 before Écarlate et Violet (§2.1) instead of 9 everywhere;
   - Pokémon Center and « Plus » ETBs, and « Enhanced » displays = `null`, because their counts vary;
   - Japanese boxes = `null`.
6. **`data/refs/prix.json` format.** Keys are the sealed kinds plus `tripack`. Each entry has its own `eur`, `date`, `basis` (`me06`), `where`, `src {name, url, via}` and `approx`. The file has one entry per line so it is easy to edit by hand; it is not minified.
   - Research A mentions a 30 € ME06 prerelease kit without saying where the figure comes from, so I left it out: every figure must show its source.
   - Pokécardex is linked by its home page only. I did not invent a deep link, and fetched nothing.
