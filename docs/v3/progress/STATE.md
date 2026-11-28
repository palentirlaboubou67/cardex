# STATE — collection store v3 (Cardex v3, step 1, phase A)

## Status: DONE. SPEC-ETAPE1 §4.5 is implemented and tested, and the existing store, data and sw tests pass.

## Files
| File | Change |
|---|---|
| `js/state/collection.js` | Schema v3; pure, idempotent v1/v2 → v3 migration (on load and on import); follow details (`watchGet`, `watchSet`); sales journal (`salesAll`, `saleGet`, `saleAdd`, `saleUpdate`, `saleDel`, atomic `sellSealed`); v3 export and import validation; events `watch` and `sales`; multi-tab guard for an older Cardex in another tab. The API comment block at the top of the file has been rewritten. |
| `js/state/prefs.js` | Comment block documents every key, including the new `calFollow`, `calSeen`, `calType`, `investEra` and `toolInputs`. No code change. |
| `tools/tests/store_test.py` | Expectations changed from `v: 2` to `v: 3` (schema written on save), plus wording. Nothing else changed. |
| `tools/tests/store_v3_test.py` | New: 12 tests (list under "Tests"). |

No view was touched.

## Final API (phase B relies on this)

```js
// js/state/collection.js — key 'cardex.collection.v1'
// stored doc: { v: 3, cards, sealed, watch, watchMeta, sales, savedAt, exportedAt?, tcg?, fixFin? }
//   sealed    { 'idProduit': { id, qty, cost /* € per UNIT | null */, at /* bought on 'YYYY-MM-DD' | '' */ } }
//   watch     [idProduit…]   (order kept; still readable by v2 code)
//   watchMeta { 'idProduit': { since, target, note } }   (exactly one entry per followed id)
//   sales     [sale…]
export const PLATFORMS = ['cardmarket', 'ebay', 'vinted', 'leboncoin', 'main-propre', 'autre'];

// follows: unchanged for callers
watching(id) → bool;  toggleWatch(id) → bool (true = now followed; on: since = today, off: details removed);  watchList() → [id…]
// new
watchGet(id) → { since: 'YYYY-MM-DD' | null, target: number (€, > 0) | null, note: string } | null   // copy; null = not followed
watchSet(id, { target?, note? }) → { since, target, note }      // copy of what is stored
//   creates the follow if absent (since = today, local date); a key left undefined keeps its value;
//   target: number > 0 and < 10 000 000 (rounded to the cent), or null / '' to clear;
//   note: string (control and bidi characters removed, trimmed, cut at 200), null / '' to clear;
//   emits { type: 'watch', id } only when something changed;
//   TypeError for an invalid id, a target ≤ 0, NaN, a string or a value too large, or a note that is not a string (nothing changes)

// sales journal (exported, validated on import)
sale = { id, at: 'YYYY-MM-DD', kind: 'sealed' | 'card', ref /* product id | card id */, finish? /* cards only, a FINISHES key */,
         name, qty /* 1–999 */, price /* € received, total */, fees /* € */, ship /* € */, platform /* PLATFORMS */,
         cost /* € paid for the sold units | null */, bought? /* 'YYYY-MM-DD', purchase date, see decisions */ }
salesAll() → [sale…]            // copies, newest first (at desc, then most recently added first)
saleGet(id) → sale | undefined  // copy
saleAdd(entry) → id             // entry: { at? (today), kind, ref, finish?, name? (''), qty, price, fees? (0), ship? (0),
                                //          platform? ('autre'), cost? (null), bought? }; the id is generated (base36, unique)
saleUpdate(id, patch) → bool    // false = unknown id; undefined in patch = keep; null clears finish / cost / bought; id never changes
saleDel(id) → bool
sellSealed(productId, { qty, price, fees?, ship?, platform?, at?, name? }) → saleId
//   one change and one write: owned qty -= qty; sale.cost = unit cost × qty (= lot cost × qty/owned), null if the unit
//   cost is unknown; sale.bought = the lot's `at`; selling everything removes the lot.
//   RangeError: product not owned, qty > owned, journal full. TypeError: invalid qty, price, date… Nothing changes on error.
//   Events in one batch: { type: 'sealed', id } then { type: 'sales', id: saleId }.
// Invalid input to the new functions throws TypeError('Vente invalide (<field>)') etc.; validate forms before calling.

// events: { type: 'qty', … } · { type: 'sealed', id } · { type: 'watch', id } · { type: 'sales', id /* sale id */ } · { type: 'reload' }
// file
exportText() → JSON text { v: 3, app, exportedAt, cards, sealed, watch, watchMeta, sales, tcg?, fixFin?, savedAt }
importText(text) → { cards, updated, sealed, watch, sales, skipped, salesSkipped, saved }
//   skipped = rejected cards + sealed products (as before); salesSkipped = rejected sales (new)
migrate(doc, { strict }) → v3 doc (pure, idempotent; non-enumerable skipped, salesSkipped)
// everything else is unchanged (SPEC §5.3 + wave 1/2 changelogs)
```

Undo pattern for a sale (« Annuler » toast), two calls in one microtask, so one write:
`const prev = { ...col.sealedGet(id) }; const sid = col.sellSealed(id, {...}); … onAction: () => { col.saleDel(sid); col.sealedSet(id, prev); }`

Prefs keys (device only, never exported): `calFollow` [ids], `calSeen` (last event `seq` seen), `calType` (Sorties `type`
filter), `investEra` (bloc id), `toolInputs` `{ toolId: { field: value } }`. The existing keys are documented too.

## Validation (load = lenient, import = strict)
- Whitelists: only the keys listed above are kept, at the top level and inside each sale and each follow's details.
  Unknown keys (including `prefs` and the evil keys) are dropped.
- Numbers:
  - qty: integer 1–999;
  - money: finite number, 0 ≤ v < 10 000 000, rounded to the cent;
  - target: > 0;
  - sale `fees`, `ship` and `cost`: absent means the default; present but invalid rejects the sale.
- Strings:
  - limited to 200 characters; on import a longer string is refused (emptied), as for cards; through the API it is cut to 200;
  - free text (sale name, note) has C0 control characters and bidi overrides removed and is trimmed.
  - Free text is otherwise kept as typed: HTML in a name or note stays text and is escaped by `html```. The tests render it.
- Dates: `YYYY-MM-DD` that exist on the calendar, years 1990–2099. Sealed `at` is now checked the same way, so an
  impossible date becomes ''.
- Enums and ids:
  - `kind` ∈ {sealed, card}, otherwise the sale is rejected;
  - `platform` not in `PLATFORMS` becomes `'autre'`, so a later version's new platform loses its label, not the sale;
  - `finish` must be a FINISHES key, otherwise it is dropped;
  - card ref follows `ID_RE`; sealed ref follows the product id rule (no `__proto__`); sale id `/^[A-Za-z0-9_-]{1,40}$/`;
  - duplicate sale ids: the first one is kept.
- Caps:
  - 5 000 sales (about 1.2 MB; the storage of the github.io domain is shared);
  - product ids are safe integers.

## Tests (commands and results, port 8812)
| Command | Result |
|---|---|
| `python -P tools/tests/store_v3_test.py --port 8812` | **12/12** in 1.2 s |
| `python -P tools/tests/store_test.py --port 8812` | **16/16** (baseline before my change: 16/16) |
| `python -P tools/tests/data_test.py --port 8812` | **21/21** |
| `python -P tools/tests/sw_test.py --port 8812` | **12/12** |
| `python -P tools/tests/wave1_test.py --port 8812` | 12/13: the failing check is NAV's §3 redirect, not the store (see requests) |
| scratch app check (`python -P C:/Users/lomif/AppData/Local/Temp/claude/f3478f947e9a2b1d/809dffbe-a208-457d-9d45-be0fedf28e32/scratchpad/state_app_check.py <repo> 8812 <outdir>`, real app, not in the repo) | 40 captures, **0 console errors, 0 horizontal overflow** |

`store_v3_test.py` covers:
1. v1, v2 and v3 imports;
2. a v2 doc in storage, migrated on load, with storage untouched until the first change, which then writes v3;
3. purity and idempotence of `migrate` (strict and lenient) on 6 documents: v1, v2, v3, the trapped one, an empty one and `v: 7`;
4. validation, with 25 trapped sales and trapped follow details:
   - injection payloads in name, platform, finish, id, date and kind;
   - `__proto__` refs and keys;
   - out-of-range numbers, impossible dates, strings over 200 characters;
   - naive-template and `html``` rendering checked: 0 injected elements, `window.pwned` stays 0, no prototype pollution;
   - 14 invalid API calls throw and change nothing;
5. `sellSealed`:
   - selling 1 of 3 at 49,90 € moves 49,90 €, which equals lot cost × 1/3; the lot cost stays the same in total;
   - 2 × 16,67 € moves 33,34 €;
   - selling everything removes the lot;
   - qty > owned gives RangeError and nothing changes (rev unchanged);
   - invalid qty, price or date, an absent product or `__proto__` are refused;
   - one write, and the events `[sealed, sales]` arrive in one batch;
6. the sales API: ordering, defensive copies, patch semantics, no event without a change;
7. the watch target and note round-trip, through `_debug.reload()` and through export → clear → import;
8. import merge rules for follows and sales, and a re-import that adds nothing;
9. export → import → export identical (24 cards, sealed, follows, sales, `tcg`, `fixFin`);
10. batched events, with no write when nothing changed;
11. two tabs, both ways, plus an older Cardex tab, described below;
12. `clearAll`.

The two-tabs test (point 11) also simulates an older Cardex in the other tab. That tab rewrites v2 with our sealed moved
to `tcg` and without sales or details. The test checks that this tab keeps everything and saves it on its next change.
It also checks that a clear made by the older tab is respected.

The app check (Playwright, service workers blocked, image hosts blocked):
- seeded with a v2 collection (sample cards, sealed 903956 × 3 at 120 €, one follow) and then with the same data as v3
  (follow details and one sale);
- routes `#/collection/cartes`, `#/acheter/scelle`, `#/investir/portefeuille`, `#/produit/903956` and `#/reglages`;
- at 390×844 and 1280×800, light and dark;
- then `watchSet` in the page, to check that the v3 write happens and the view reacts.

I looked at the portfolio (390 light), product (390 dark), Collection (1280 dark) and Réglages (1280 light) captures:
correct, and the portfolio shows « 3 × acheté 120,00 € » (unit cost).

## Numbers
- v3 overhead on an existing collection: the sample's 6 715 bytes become 6 741 (`watchMeta: {}` and `sales: []`).
- A follow's details take about 55 bytes and a sale about 190 bytes.
- The rich lossless round-trip file (24 cards, 3 sealed, 3 follows, 2 sales) is 8 532 bytes.

## Decisions this spec did not take
1. **`cost` of a sealed lot is a unit price** (it already was: « Prix d'achat à l'unité », portfolio `cost × qty`).
   §4.5 says « moves cost × qty/owned », which assumes a lot total. I implemented the same arithmetic on the unit price:
   `sale.cost = unit × qty`, and the remaining lot keeps its unit price. The lot's total cost is conserved (tested).
2. **Follow details live next to the id list** (`watch` stays `[id…]`, `watchMeta` is separate): code from before v3
   still reads the follows.
3. **`since` for follows migrated from v2** = the local day of the document's `savedAt` (a pure function of the input);
   `null` only when the document has no `savedAt`. New follows (`toggleWatch`, `watchSet`, relinked TCGplayer follows)
   get today's date.
4. **Sales carry an optional `bought`** (purchase date, copied from the lot by `sellSealed`, accepted by `saleAdd`):
   `taxCompare({ since, at })` and the annualised realised change need it once the lot is gone.
5. **Events**: `{ type: 'sales', id }` carries the sale id, and `watchSet` emits the normalised id.
6. **Import merge**:
   - sales are added by id, ours win on a collision;
   - a follow we already have gets the file's target and note only where ours are empty, and the earliest `since`;
   - a change to the details alone still saves.
7. **Migration determinism**: a card without a valid `addedAt` now takes the document's `savedAt` instead of `Date.now()`;
   only a document with no `savedAt` still uses the clock.
8. **Multi-tab with an older version**:
   - When a v2 document arrives by `storage` event, it can only come from a Cardex older than v3 that read our data as
     v1. This tab then puts our sealed back from `tcg`, keeps our sales and follow details, and saves them on its next
     change.
   - It does not rewrite at once: the older tab would answer, and the two tabs would rewrite the collection forever.
   - In practice the service worker reloads every tab on « Recharger », so this window is short.
9. `importText` returns `salesSkipped` separately, so `skipped` keeps its meaning for the import toast (cards + sealed).

## Limitations
- If an older Cardex is open in another tab and writes, the storage holds its v2 until this tab's next change. Closing this tab
  first loses the sales and details it was keeping.
- Importing a v3 backup into an app older than v3 puts the sealed aside as « à relier » and drops sales and details.
  This cannot be fixed from v3: the old code reads every `v ≠ 2` document as v1.
- `watchSet` and `sellSealed` take numbers only (no « 12,50 » strings): the views parse input, as `produit.js` already does.

## Requests to other owners
- **INT (`js/views/collection/backup.js`)**:
  - `entries()` checks `d.v === 2` to count `tcg` entries. Use `d.v >= 2`, or v3 files are counted wrong in the
    « rien de nouveau » / « aucune carte valide » messages.
  - The import toast could add `r.sales` (« N ventes »). An import that only brings sales or follow details currently
    says « Rien de nouveau ».
- **INT (`js/views/reglages.js`, optional)**: the export line lists cards, sealed and follows. It could add
  `col.salesAll().length` ventes.
- **INT (`tools/tests/wave1_test.py` section 3)**: it still expects `#/marche/envies` and tab `market` after the
  `navigate` message. NAV's §3 redirect now gives `#/acheter/envies` and tab `buy`, as SPEC-ETAPE1 says. Update the expectation.
- **INV**: use `col.PLATFORMS` for the platform picker (labels are yours); `sellSealed` throws, so `openSellSheet` should
  validate first and catch.

## Seen in passing (not mine, not fixed)
- During my first app run, NAV's `css/views/acheter.css`, `investir.css` and `sorties.css` did not exist yet (console
  error « Feuille de style introuvable »). They existed a few minutes later; the final run had 0 errors.
- In the portfolio row with product images blocked, the placeholder's set code « DLR » sits under the product name
  (390 px). It is probably fine with images loaded (INV/ACH tile).
