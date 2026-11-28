# R-STATE — review of STATE (collection store v3, step 1, phase A)

## Verdict: OK with open issues. §4.5 is met, and four real problems are fixed in STATE's files.

Most of STATE's work is correct and well tested:
- schema v3, pure and idempotent migration from v1 and v2;
- follow details, sales journal and atomic `sellSealed`;
- strict import and export, batched events;
- the existing views keep working with v2 and v3 data.

I found four problems, all in `js/state/collection.js`, and fixed them there. Each one now has a regression test in
`tools/tests/store_v3_test.py`. The items I left open are in files STATE does not own.

## What I checked
- SPEC-ETAPE1 §1, §2, §4.5 and §5.2 (`openSellSheet` relies on the store), plus refonte SPEC §1, §5.3 and both changelogs.
- `git diff` of `js/state/collection.js`, `js/state/prefs.js` and `tools/tests/store_test.py`; the new `tools/tests/store_v3_test.py`.
- §4.5, point by point:

| Point | Result |
|---|---|
| `watchGet` / `watchSet` | Met. One documented difference: `since` is `null` for a v2 follow from a document without `savedAt`. Neither `persist()` nor any export writes one. |
| `salesAll`, `saleAdd`, `saleUpdate`, `saleDel`, `sales` event | Met. |
| `sellSealed`, atomic | Met: one write, events in one batch, nothing changes on error. |
| `sellSealed` « cost × qty/owned » | Met, with `cost` read as a unit price. That matches « Prix d'achat à l'unité » in `produit.js` and `cost * qty` in `portefeuille.js`. |
| Pure v2 → v3 migration, tested | Met. |
| Prefs keys documented | Met: comment only, no code change. Prefs are not exported. |

- **Callers:** every view filters collection events by `type`, so the new `watch` and `sales` events trigger no extra
  rendering.
- **Pre-v3 code (`git show HEAD:js/state/collection.js`):** it reads every document whose `v` is not 2 as v1.

## Problems found and fixed (in `js/state/collection.js`)

1. **Leftovers « à relier » lost when an older Cardex is open in another tab (data loss).**
   - The cause: the pre-v3 `migrate`, reading our v3 document as v1, ignores `d.tcg`. So the old tab writes back a v2
     without the user's real TCGplayer leftovers (sealed and follows « à relier »).
   - `keepFromOlderTab` put back our Cardmarket sealed, sales and follow details, but not those leftovers. The v3 tab's
     next save made the loss permanent.
   - Reproduced: `legacySealed()` gave `{sealed: [], watch: []}` instead of `999` and follow `1`.
   - Fix: `keepFromOlderTab` now also restores every leftover of our `tcg` that the incoming document lacks. The UI
     cannot delete these leftovers (« Ils restent dans tes sauvegardes tant que tu ne les remplaces pas »).
   - When the old tab had linked a leftover meanwhile, the next `linkLegacySealed` drops it from the list with no
     duplicate (tested).
2. **Text cut at 200 characters was not stable.**
   - `cleanText` trimmed, then cut. A note or sale name longer than 200 could therefore keep a trailing space, or half
     an emoji (a lone surrogate).
   - The next load or import trimmed it again, so `migrate` was not idempotent on it, and export → import → export
     changed the text (200 → 199 characters).
   - Fix: cut without splitting a surrogate pair, then trim again.
3. **Sealed product ids accepted unsafe integers.**
   - `cleanSealed` accepted `1e300`, stored under key `"1e+300"`. STATE's report says « product ids are safe integers »,
     but that was true for follows only.
   - Fix: the same `MAX_SAFE_INTEGER` bound as `cleanWatchId`.
4. **Import into a full journal (5 000 sales) dropped sales silently.**
   - Before: `sales: 0, salesSkipped: 0`.
   - Fix: they are now counted in `salesSkipped`.

## Tests (port 8822)
| Command | Result |
|---|---|
| `python -P tools/tests/store_v3_test.py --port 8822` | **14/14** (STATE's 12 + 2 new: `version d'avant la v3 : reste TCGplayer remis`, `textes coupés à 200, ids sûrs, journal plein`) |
| `python -P tools/tests/store_test.py --port 8822` | **16/16** |
| `python -P tools/tests/data_test.py --port 8822` | **21/21** |
| `python -P tools/tests/router_test.py --port 8822` | **210/210** |
| `python -P tools/tests/sw_test.py --port 8822` | **12/12**. One run out of four gave 11/12 on « données ?h= : séries hors ligne » (Séries offline, no store code involved). The next two runs passed. |
| `python -P tools/tests/wave1_test.py --port 8822` | 17 checks, 1 failure: « message navigate -> #/marche/envies ». The expectation predates NAV's §3 redirect (open item for INT). |

Scratch scripts (not in the repo, in `C:\Users\lomif\AppData\Local\Temp\claude\f3478f947e9a2b1d\809dffbe-a208-457d-9d45-be0fedf28e32\scratchpad\`):
- **`rstate_probe.py`:** edge cases. It reproduced the 4 problems before the fix; after the fix all 4 are gone and there are no console errors.
- **`rstate_undo.py`:** STATE's « Annuler » pattern (`saleDel` + `sealedSet(prev)`) restores the exact state, for a
  partial or a full sale, in one batch.
- **`rstate_app_check.py`:** the real app, with service workers and image hosts blocked.
  - Seeded with v2 and with v3 data (both with a TCGplayer leftover, and with HTML in the note and the sale name).
  - Routes `#/collection/cartes`, `#/acheter/scelle`, `#/investir/portefeuille`, `#/produit/903956` and `#/reglages`.
  - **320×640, 390×844 and 1280×800, light and dark: 60 captures, 0 console errors, 0 horizontal overflow, the
    injected script never ran.**
  - Flows at 390 light:
    - `sellSealed` in the page: the portfolio goes from « 3 × acheté 120,00 € » to « 2 × », and storage holds v3
      with `tcg` kept.
    - Réglages « Tout effacer » then « Annuler » brings back both sales, the follow's target and note, the lot and the
      leftover.
  - I looked at the captures for the portfolio at 320 light, the product page at 320 dark, Réglages at 1280 dark and
    the effacer / annuler flow. They are correct.

## Open (outside STATE's files)
- **INT, `js/views/collection/backup.js`:**
  - A v3 file that brings only sales shows « Sauvegarde vide : rien à importer », even though the sale was imported
    (checked in the app).
  - Add `r.sales` to the toast (« N ventes »), and `r.salesSkipped` to the ignored count.
  - `entries()` must use `d.v >= 2` instead of `d.v === 2`, or the `tcg` entries of v3 files are not counted.
  - STATE already raised these.
- **INT, `js/views/reglages.js`:**
  - « Tout effacer ? » lists « N cartes, N produits scellés, N produits suivis » but not the sales journal, which is
    erased too. The undo restores it.
  - Add `col.salesAll().length` (« N ventes ») to that sentence and to the export line.
- **INT, `tools/tests/wave1_test.py` section 3:** expect `#/acheter/envies` and tab `buy` after the `navigate`
  message (SPEC-ETAPE1 §3).

## Remaining risks (documented, not fixed)
- **Mis-linking by an older tab:**
  - The pre-v3 portfolio runs `linkLegacySealed` on every `reload`. It treats our Cardmarket ids, now in its `tcg`,
    as TCGplayer ids.
  - When a Cardmarket id equals a TCGplayer id in `sealed-img.json`, the old tab links it to the wrong product. The v3
    tab cannot tell that apart from a product added in the old tab.
  - This needs both versions open at once and the old one on Mon scellé. The service worker's « Recharger » ends that
    window.
- **Same id in both namespaces:** a collection where a TCGplayer leftover and a Cardmarket lot share the same numeric
  id is still ambiguous in `keepFromOlderTab`. Negligible.
- **STATE's documented limitations still hold:** the storage keeps the old tab's v2 until the v3 tab's next change,
  and a v3 backup imported into a pre-v3 app loses sales and follow details.

## Notes for phase B (no change needed)
- `sellSealed`, `watchSet` and `saleAdd` take numbers for money (`'12'` throws a TypeError). `qty` also accepts a digit
  string.
- `saleUpdate(id, { kind: 'sealed' })` on a card sale whose ref also matches the product id pattern is accepted, and
  the finish is dropped. The views should not offer a kind change.
- A sale may be dated up to 2099 (no future-date check in the store). If the UI needs one, `openSellSheet` should cap
  the date at today, as `produit.js` does with `max`.
