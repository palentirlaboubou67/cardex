"""Tests d'Investir (INV, Cardex v3 étape 1) dans Chromium (Playwright).

    python -P tools/tests/invest_test.py --port N

- js/features/invest.js avec des valeurs calculées à la main : xirr (deux cas exacts, perte, sans solution),
  annualized, livretA (quinzaines, changement de taux en cours de route, intérêts ajoutés au 31 décembre, retrait),
  deflate (dont l'indice INSEE de data/invest/refs.json), fee / netResale, perBooster, taxCompare (des deux côtés du
  seuil de 5 000 €, abattement après la 2e année, années pleines, bien meuble, prix d'achat inconnu, moins-value,
  plus de 22 ans), dac7 (seuils de 30 ventes et 2 000 €, frais déduits, année, ventes hors plateforme) ;
- data/invest/refs.json : chaque valeur a sa source (src https) et verified, taux du Livret A en vigueur, indice base
  2025 ; l'avertissement de SPEC-ETAPE1 §1.8 (apostrophes typographiques) ;
- js/features/sell.js openSellSheet : vente partielle, vente de tout le lot, quantité au-delà de ce qui est possédé
  refusée (rien ne change), « Annuler » du toast, entrée invalide, double envoi (une seule vente) ;
- livretA : un versement des derniers jours (sa quinzaine commence après la lecture) est compté, sans intérêts ;
- mots interdits (SPEC-ETAPE1 §1.8) absents des fichiers d'INV.
Même banc que store_test.py (tools/tests/f2) : données réelles du dépôt, manifest absent.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'f2'))
from kit import ROOT, PORT, HARNESS, serve, Runner, check, eq, console_watch, expected_404s  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

INV = './js/features/invest.js'
REFS = json.load(open(os.path.join(ROOT, 'data', 'invest', 'refs.json'), encoding='utf8'))
DISC = ("Les cotes et évolutions affichées sont indicatives : elles viennent de ventes passées sur Cardmarket et ne préjugent pas des prix futurs. "
        "Les cartes et produits scellés ne sont pas des produits financiers : leur valeur peut baisser fortement et leur revente n’est jamais garantie. "
        "Cardex ne donne aucun conseil en investissement ni recommandation d’achat ou de vente ; les règles fiscales présentées sont générales, "
        "vérifie sur impots.gouv.fr ou auprès d’un professionnel.")
FILES = ['js/features/invest.js', 'js/features/sell.js', 'js/views/investir.js', 'js/views/outil.js'] + \
    [f'js/views/investir/{f}' for f in sorted(os.listdir(os.path.join(ROOT, 'js', 'views', 'investir')))] + \
    [f'js/views/outil/{f}' for f in sorted(os.listdir(os.path.join(ROOT, 'js', 'views', 'outil')))]
FORBIDDEN = [r'placement', r'rendement', r'\binvestis\b', r'\bachète\b', r'\bvends\b', r'bon plan', r'opportunit', r'prix conseillé']


def close(a, b, tol=1e-9):
    return a is not None and abs(a - b) <= tol


def page(ctx, srv):
    pg = ctx.new_page()
    errs = []
    console_watch(pg, errs, expected_404s())
    pg.goto(srv.url + '__f2.html')
    pg.evaluate('() => localStorage.clear()')
    pg.evaluate(f'async () => {{ [window.I] = await load("{INV}"); window.tick = (ms = 0) => new Promise(r => setTimeout(r, ms)); }}')
    pg.errs = errs
    return pg


def main():
    srv = serve(ROOT, PORT, pages={'__f2.html': HARNESS})
    srv.fail['data/manifest.json'] = 404
    R = Runner('invest_test')
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(locale='fr-FR', service_workers='block')
        pg = page(ctx, srv)
        ev = lambda js, arg=None: pg.evaluate(js, arg)  # noqa: E731

        def t_xirr():
            # -1000 le 01/01/2021, -1000 le 01/01/2022, +2310 le 01/01/2023 : 1000×1,1² + 1000×1,1 = 2310 → 10 % exactement
            r1 = ev("() => I.xirr([{ d: '2021-01-01', v: -1000 }, { d: '2022-01-01', v: -1000 }, { d: '2023-01-01', v: 2310 }])")
            check(close(r1, 0.1, 1e-9), 'xirr : deux achats, 10 % par an', r1)
            # -1000 le 01/01/2023, +1210 le 01/01/2025 (731 jours) → 1,21^(365/731) − 1
            r2 = ev("() => I.xirr([{ d: '2023-01-01', v: -1000 }, { d: '2025-01-01', v: 1210 }])")
            check(close(r2, 1.21 ** (365 / 731) - 1, 1e-9), 'xirr : 731 jours', r2, 1.21 ** (365 / 731) - 1)
            r3 = ev("() => I.xirr([{ d: '2025-01-01', v: -1000 }, { d: '2026-01-01', v: 900 }])")
            check(close(r3, -0.1, 1e-9), 'xirr : perte de 10 % en 365 jours', r3)
            r4 = ev("() => [I.xirr([{ d: '2025-01-01', v: -1000 }]), I.xirr([]), I.xirr(null), I.xirr([{ d: 'x', v: -1 }, { d: '2025-01-01', v: 2 }])]")
            eq(r4, [None, None, None, None], 'xirr : sans flux positif, vide, invalide')
            # un achat récent et une forte hausse : la dichotomie prend le relais si Newton diverge
            r5 = ev("() => I.xirr([{ d: '2026-01-01', v: -100 }, { d: '2026-02-01', v: 400 }])")
            check(close(r5, 4 ** (365 / 31) - 1, 1e-3 * (4 ** (365 / 31))), 'xirr : hausse forte sur un mois', r5)
            return f'{r1:.12f}, {r2:.9f}'

        def t_annualized():
            r = ev("() => [I.annualized(1210, 1000, 730), I.annualized(1100, 1000, 365), I.annualized(500, 1000, 365), I.annualized(1, 0, 10), I.annualized(1, 1, 0), I.annualized(-1, 1, 10)]")
            check(close(r[0], 0.1) and close(r[1], 0.1) and close(r[2], -0.5), 'annualized : valeurs', r)
            eq(r[3:], [None, None, None], 'annualized : entrées invalides')

        def t_livret():
            rates = REFS['livretA']['rates']
            r = ev("""(rates) => ({
              // 1000 € versés le 10/01/2025 (quinzaine du 16/01) : 1 quinzaine à 3 %, 12 à 2,4 % (février–juillet),
              // 10 à 1,7 % (août–décembre) = 1,25 + 12 + 7,0833 ; ajoutés au capital le 31/12
              a: I.livretA([{ d: '2025-01-10', v: -1000 }], rates, '2026-01-01'),
              // 2 quinzaines à 3 % : 2,50
              b: I.livretA([{ d: '2023-01-20', v: -1000 }], rates, '2023-03-01'),
              // versement le 1er : compte à partir du 16 ; lu le 16/03 : rien encore
              c: I.livretA([{ d: '2025-03-01', v: -1000 }], rates, '2025-03-16'),
              c2: I.livretA([{ d: '2025-03-01', v: -1000 }], rates, '2025-04-01'),
              // retrait de 500 € le 20/10 : cesse de rapporter dès le 16/10 ; 4 quinzaines à 1000 €, 1 à 500 € (1,7 %)
              d: I.livretA([{ d: '2025-08-05', v: -1000 }, { d: '2025-10-20', v: 500 }], rates, '2025-11-01'),
              // passage d'année : intérêts de 2025 ajoutés au capital, puis 1,7 % en janvier et 1,5 % au 1er février 2026
              e: I.livretA([{ d: '2025-12-10', v: -1000 }], rates, '2026-02-16'),
              f: I.livretA([{ d: '2001-01-01', v: -1000 }], rates, '2026-01-01'),
              g: I.livretA([], rates, '2026-01-01'),
              // versement trop récent pour rapporter (sa quinzaine commence après la lecture) : compté, sans intérêts
              h: I.livretA([{ d: '2026-11-25', v: -100 }], rates, '2026-11-28'),
              h2: I.livretA([{ d: '2026-11-28', v: -100 }], rates, '2026-11-28'),
              h3: I.livretA([{ d: '2025-03-01', v: -1000 }, { d: '2026-11-20', v: -100 }], rates, '2026-11-28'),
              h4: I.livretA([{ d: '2025-03-01', v: -1000 }], rates, '2026-11-28'),
            })""", rates)
            eq(r['a'], 1020.33, 'Livret A : changement de taux en cours d’année (3 %, 2,4 %, 1,7 %)')
            eq(r['b'], 1002.5, 'Livret A : deux quinzaines à 3 %')
            eq([r['c'], r['c2']], [1000, 1001], 'Livret A : versement le 1er, compté à partir du 16 (2,4 % en mars 2025)')
            eq(r['d'], round(500 + 4 * 1000 * 0.017 / 24 + 500 * 0.017 / 24, 2), 'Livret A : retrait en cours de route')
            e = 1000 + 1000 * 0.017 / 24
            eq(r['e'], round(e + 2 * e * 0.017 / 24 + e * 0.015 / 24, 2), 'Livret A : 31 décembre puis baisse au 1er février 2026')
            eq([r['f'], r['g']], [None, 0], 'Livret A : avant le premier taux connu, aucun flux')
            eq([r['h'], r['h2'], round(r['h3'] - r['h4'], 2)], [100, 100, 100], 'Livret A : versement des derniers jours compté (sans intérêts)')
            return f"{r['a']} · {r['e']}"

        def t_deflate():
            V = {x['m']: x['v'] for x in REFS['cpi']['values']}
            r = ev("([a, b]) => [I.deflate(100, 100, 102.78), I.deflate(1000, a, b), I.deflate(1, 0, 1), I.deflate(null, 1, 1)]", [V['2023-01'], V['2026-10']])
            check(close(r[0], 102.78) and close(r[1], 1000 * V['2026-10'] / V['2023-01']), 'deflate : valeurs', r)
            eq(r[2:], [None, None], 'deflate : entrées invalides')
            return f"1 000 € de janv. 2023 = {r[1]:.2f} € d’oct. 2026"

        def t_resale():
            r = ev("""() => [I.netResale(100, { pct: 5 }, 7.99), I.netResale(100, null, 0), I.fee(10, { pct: 5, fixed: 0.3, min: 1 }),
              I.fee(100, { pct: 5, fixed: 0.3, min: 1 }), I.netResale(200, { pct: { value: 5, src: 'x', verified: false } }, 0),
              I.perBooster({ eur: 216, nb: 36 }), I.perBooster({ eur: 216, nb: null }), I.perBooster({ eur: null, nb: 36 }), I.perBooster({ eur: 10, nb: 0 })]""")
            eq(r, [87.01, 100, 1, 5.3, 190, 6, None, None, None], 'netResale, fee, perBooster')

        def t_tax():
            r = ev("""(refs) => {
              const t = x => I.taxCompare(x, refs);
              return {
                at5000: t({ price: 5000, cost: 1000, nature: 'collection' }),
                over: t({ price: 5000.01, cost: 1000, nature: 'collection' }),
                six: t({ price: 6000, cost: 2000, since: '2020-01-15', at: '2026-01-20', nature: 'collection' }),
                two: t({ price: 6000, cost: 2000, since: '2024-01-01', at: '2026-01-01', nature: 'collection' }),
                three: t({ price: 6000, cost: 2000, since: '2023-01-01', at: '2026-01-01', nature: 'collection' }),
                almost3: t({ price: 6000, cost: 2000, since: '2023-01-02', at: '2026-01-01', nature: 'collection' }),
                meuble: t({ price: 8000, cost: 3000, since: '2010-06-01', at: '2026-06-01', nature: 'meuble' }),
                unknown: t({ price: 8000, cost: null, nature: 'collection' }),
                loss: t({ price: 6000, cost: 7000, since: '2020-01-01', at: '2026-01-01', nature: 'collection' }),
                old: t({ price: 9000, cost: 100, since: '1995-01-01', at: '2026-01-01', nature: 'meuble' }),
                meubleLow: t({ price: 4000, cost: 100, nature: 'meuble' }),
              };
            }""", REFS)
            ps = REFS['tax']['plusValues']['ps']['value']
            rate = (19 + ps) / 100
            eq([r['at5000']['exempt'], r['at5000']['forfait']], [True, 0], 'taxCompare : 5 000 € tout rond, exonéré')
            eq([r['over']['exempt'], r['over']['forfait']], [False, 325.0], 'taxCompare : 5 000,01 €, taxe forfaitaire 6,5 %')
            eq([r['six']['years'], r['six']['abattement'], r['six']['forfait'], r['six']['plusValues']],
               [6, 0.2, 390.0, round(4000 * 0.8 * rate, 2)], 'taxCompare : 6 ans, abattement de 20 %')
            eq([r['two']['years'], r['two']['abattement'], r['two']['plusValues']], [2, 0, round(4000 * rate, 2)], 'taxCompare : 2 ans, pas d’abattement')
            eq([r['three']['years'], r['three']['abattement'], r['three']['plusValues']], [3, 0.05, round(4000 * 0.95 * rate, 2)], 'taxCompare : 3 ans, 5 %')
            eq([r['almost3']['years'], r['almost3']['abattement']], [2, 0], 'taxCompare : années pleines (anniversaire pas atteint)')
            eq([r['meuble']['forfait'], r['meuble']['years'], r['meuble']['plusValues']], [None, 16, round(5000 * (1 - 0.7) * rate, 2)], 'taxCompare : bien meuble, 16 ans')
            eq([r['unknown']['forfait'], r['unknown']['plusValues']], [520.0, None], 'taxCompare : prix d’achat inconnu')
            eq([r['loss']['gain'], r['loss']['plusValues']], [-1000, 0], 'taxCompare : moins-value')
            eq([r['old']['abattement'], r['old']['plusValues']], [1, 0], 'taxCompare : plus de 22 ans, exonéré')
            eq([r['meubleLow']['exempt'], r['meubleLow']['forfait'], r['meubleLow']['plusValues']], [True, None, 0], 'taxCompare : bien meuble sous le seuil')
            eq(ps, 17.2, 'prélèvements sociaux sur les plus-values des biens meubles (CSS L136-8 IV)')
            return f'6 ans : {r["six"]["forfait"]} € ou {r["six"]["plusValues"]} €'

        def t_dac7():
            r = ev("""(refs) => {
              const s = (n, price, platform = 'cardmarket', at = '2026-05-01', fees = 0) => Array.from({ length: n }, () => ({ at, platform, price, fees }));
              return {
                a: I.dac7(s(29, 2000 / 29), 2026, refs).cardmarket,
                b: I.dac7(s(30, 1), 2026, refs).cardmarket,
                c: I.dac7([...s(1, 2000), ...s(1, 0.01)], 2026, refs).cardmarket,
                d: I.dac7([...s(1, 2100, 'ebay', '2026-05-01', 100.5)], 2026, refs).ebay,
                e: I.dac7([...s(40, 100, 'vinted', '2025-05-01')], 2026, refs).vinted,
                f: Object.keys(I.dac7([...s(40, 100, 'main-propre')], 2026, refs)),
              };
            }""", REFS)
            eq([r['a']['count'], r['a']['total'], r['a']['reached']], [29, 2000, False], 'DAC7 : 29 ventes, 2 000 € : sous les seuils')
            eq([r['b']['count'], r['b']['reached']], [30, True], 'DAC7 : 30 ventes')
            eq([r['c']['total'], r['c']['reached']], [2000.01, True], 'DAC7 : plus de 2 000 €')
            eq([r['d']['total'], r['d']['reached']], [1999.5, False], 'DAC7 : frais de la plateforme déduits')
            eq([r['e']['count'], r['e']['reached']], [0, False], 'DAC7 : autre année')
            eq(r['f'], ['cardmarket', 'ebay', 'vinted', 'leboncoin'], 'DAC7 : plateformes déclarantes seulement')

        def t_refs():
            bad = []

            def walk(x, path):
                if isinstance(x, dict):
                    if 'value' in x or 'pct' in x and 'from' in x or 'eur' in x and 'id' in x or 'm' in x and 'v' in x:
                        if not (isinstance(x.get('src'), str) and x['src'].startswith('https://')) or not isinstance(x.get('verified'), bool):
                            bad.append(path)
                    for k, v in x.items():
                        walk(v, f'{path}.{k}')
                elif isinstance(x, list):
                    for i, v in enumerate(x):
                        walk(v, f'{path}[{i}]')
            walk(REFS, 'refs')
            eq(bad, [], 'chaque valeur a src (https) et verified')
            rates = REFS['livretA']['rates']
            cur = [x for x in rates if x['from'] <= '2026-11-28'][-1]
            eq([cur['from'], cur['pct'], cur['verified']], ['2026-08-01', 1.7, True], 'Livret A en vigueur : 1,7 % depuis le 01/08/2026')
            check(all(x['from'] < y['from'] for x, y in zip(rates, rates[1:])), 'taux du Livret A dans l’ordre')
            eq(REFS['cpi']['base'], '2025', 'indice INSEE en base 2025')
            ms = [x['m'] for x in REFS['cpi']['values']]
            check(ms[0] <= '2023-01' and '2026-10' in ms and ms == sorted(ms), 'indice INSEE mensuel depuis 2023', ms[:2], ms[-2:])
            avg25 = sum(x['v'] for x in REFS['cpi']['values'] if x['m'].startswith('2025')) / 12
            check(abs(avg25 - 100) < 0.05, 'base 2025 : moyenne de 2025 = 100', avg25)
            T = REFS['postage']['tables']
            eq([t['from'] for t in T], ['2026-01-01', '2027-01-01'], 'tarifs La Poste 2026 et 2027')
            disc = ev(f"async () => (await load('./js/features/invest.js'))[0].DISCLAIMER")
            eq(disc, DISC, 'avertissement exact (SPEC-ETAPE1 §1.8, apostrophes typographiques)')
            return f'{len(REFS["cpi"]["values"])} mois d’indice, {len(rates)} taux du Livret A'

        def t_words():
            hits = []
            for f in FILES:
                txt = open(os.path.join(ROOT, f), encoding='utf8').read().lower()
                for w in FORBIDDEN:
                    for m in re.finditer(w, txt):
                        hits.append(f'{f}: « {w} » …{txt[max(0, m.start() - 30):m.end() + 20]!r}')
            eq(hits, [], 'mots interdits (SPEC-ETAPE1 §1.8)')
            return f'{len(FILES)} fichiers'

        # ---------- openSellSheet ----------
        SELL = """async () => {
          [window.S, window.C, window.T] = await load('./js/features/sell.js', './js/state/collection.js', './js/core/toast.js');
          C.warm?.();
        }"""

        def fill(form_vals):
            for name, v in form_vals.items():
                pg.fill(f'dialog.sheet[open] [name="{name}"]', str(v))

        def t_sell_partial():
            ev(SELL)
            ev("() => { C.clearAll(); C.sealedSet(719691, { qty: 3, cost: 49.9, at: '2024-03-01' }); window.res = 'en cours'; S.openSellSheet({ kind: 'sealed', ref: 719691, name: 'Coffret Dresseur d’Élite – 151', maxQty: 3, unitCost: 49.9 }).then(v => { window.res = v; }); }")
            pg.wait_for_selector('dialog.sheet[open] form.sl-form')
            pg.wait_for_function("() => document.querySelector('#sl-fhint')?.textContent")      # règle de frais lue
            fill({'qty': 1, 'price': '120,00', 'ship': '7,99'})
            pg.wait_for_timeout(50)
            s = ev("() => ({ fees: document.querySelector('dialog.sheet [name=fees]').value, sum: document.querySelector('.sl-sum').textContent, hint: document.querySelector('#sl-fhint').textContent })")
            eq(s['fees'], '6,00', 'frais estimés : 5 % de 120 € sur Cardmarket')
            check('Net reçu' in s['sum'] and 'évolution' in s['sum'], 'résumé net reçu et évolution', s)
            pg.click('dialog.sheet[open] button[type=submit]')
            pg.wait_for_function("() => window.res !== 'en cours'")
            r = ev("() => ({ id: window.res, lot: C.sealedGet(719691), sale: C.saleGet(window.res), toast: document.querySelector('.toast .msg')?.textContent, open: document.getElementById('sheet').open })")
            check(isinstance(r['id'], str) and r['id'], 'id de la vente rendu', r)
            eq(r['lot']['qty'], 2, 'vente partielle : il en reste 2')
            sale = r['sale']
            eq([sale['qty'], sale['price'], sale['fees'], sale['ship'], sale['platform'], sale['cost'], sale['bought'], sale['kind'], sale['ref']],
               [1, 120, 6, 7.99, 'cardmarket', 49.9, '2024-03-01', 'sealed', 719691], 'vente enregistrée')
            eq(r['toast'], 'Vente enregistrée', 'toast')
            pg.wait_for_function("() => !document.getElementById('sheet').open")
            return r['id']

        def t_sell_full():
            ev("() => { window.res = 'en cours'; S.openSellSheet({ kind: 'sealed', ref: 719691, name: 'Coffret Dresseur d’Élite – 151', maxQty: 2, unitCost: 49.9 }).then(v => { window.res = v; }); }")
            pg.wait_for_selector('dialog.sheet[open] form.sl-form')
            pg.select_option('dialog.sheet[open] [name=platform]', 'vinted')
            fill({'qty': 2, 'price': '250', 'at': '2026-11-20'})
            pg.click('dialog.sheet[open] button[type=submit]')
            pg.wait_for_function("() => window.res !== 'en cours'")
            r = ev("() => ({ lot: C.sealedGet(719691) ?? null, sale: C.saleGet(window.res), n: C.salesAll().length, toast: document.querySelector('.toast .msg')?.textContent })")
            eq(r['lot'], None, 'tout vendu : le lot disparaît')
            eq([r['sale']['qty'], r['sale']['price'], r['sale']['fees'], r['sale']['platform'], r['sale']['cost'], r['sale']['at']],
               [2, 250, 0, 'vinted', 99.8, '2026-11-20'], 'vente de tout le lot')
            eq(r['n'], 2, 'deux ventes au journal')
            eq(r['toast'], 'Vente de 2 exemplaires enregistrée', 'toast')
            # « Annuler » : la vente disparaît, le lot revient tel quel
            pg.click('.toast .act')
            pg.wait_for_timeout(50)
            r = ev("() => ({ lot: C.sealedGet(719691), n: C.salesAll().length })")
            eq([r['lot'], r['n']], [{'id': 719691, 'qty': 2, 'cost': 49.9, 'at': '2024-03-01'}, 1], 'Annuler : lot rendu, vente retirée')

        def t_sell_refuse():
            ev("() => { window.strip = t => { const d = JSON.parse(t); delete d.exportedAt; delete d.savedAt; return JSON.stringify(d); }; window.res = 'en cours'; window.before = C.exportText(); S.openSellSheet({ kind: 'sealed', ref: 719691, name: 'x', maxQty: 5, unitCost: 49.9 }).then(v => { window.res = v; }); }")
            pg.wait_for_selector('dialog.sheet[open] form.sl-form')
            eq(ev("() => document.querySelector('dialog.sheet [name=qty]').max"), '2', 'maxQty borné à ce qui est possédé')
            fill({'qty': 3, 'price': '300'})
            pg.click('dialog.sheet[open] button[type=submit]')
            pg.wait_for_timeout(100)
            r = ev("() => ({ err: document.querySelector('dialog.sheet .sl-err').textContent, hidden: document.querySelector('dialog.sheet .sl-err').hidden, inv: document.querySelector('dialog.sheet [name=qty]').getAttribute('aria-invalid'), open: document.getElementById('sheet').open, same: strip(C.exportText()) === strip(window.before), res: window.res })")
            eq([r['err'], r['hidden'], r['inv'], r['open'], r['same'], r['res']], ['Tu n’en as que 2.', False, 'true', True, True, 'en cours'], 'quantité trop grande refusée, rien ne change')
            # le lot a baissé entre l'ouverture et l'envoi (autre onglet) : refus aussi
            ev("() => C.sealedSet(719691, { qty: 1, cost: 49.9, at: '2024-03-01' })")
            fill({'qty': 2})
            pg.click('dialog.sheet[open] button[type=submit]')
            pg.wait_for_timeout(100)
            eq(ev("() => document.querySelector('dialog.sheet .sl-err').textContent"), 'Tu n’en as que 1.', 'quantité possédée relue à l’envoi')
            fill({'qty': 1, 'price': 'abc'})
            pg.click('dialog.sheet[open] button[type=submit]')
            pg.wait_for_timeout(50)
            eq(ev("() => document.querySelector('dialog.sheet .sl-err').textContent"), 'Indique un prix de vente valide (ex. 180,00).', 'prix invalide refusé')
            pg.keyboard.press('Escape')
            pg.wait_for_function("() => window.res !== 'en cours'")
            eq(ev('() => [window.res, C.salesAll().length, C.sealedGet(719691).qty]'), [None, 1, 1], 'feuille fermée sans vente : null')
            pg.wait_for_function("() => !document.getElementById('sheet').open")
            r = ev("""async () => [await S.openSellSheet({ kind: 'nope', ref: 1 }), await S.openSellSheet({ kind: 'sealed', ref: 1, maxQty: 0 }),
              await S.openSellSheet({ kind: 'sealed', ref: 424242, maxQty: 1 }), await S.openSellSheet({ kind: 'card', ref: 'sv03.5-025', maxQty: 1 }),
              document.getElementById('sheet').open]""")
            eq(r, [None, None, None, None, False], 'entrées invalides : null, pas de feuille')
            check(not [e for e in pg.errs if 'entrée invalide' not in e], 'erreurs', pg.errs)

        def t_sell_card():
            ev("""async () => {
              const card = { id: 'sv03.5-025', name: 'Pikachu', localId: '025', setId: 'sv03.5', finishes: ['normal', 'reverse'] };
              C.setQty(card, 'reverse', 3);
              window.res = 'en cours';
              S.openSellSheet({ kind: 'card', ref: 'sv03.5-025', finish: 'reverse', name: 'Pikachu', maxQty: 3, unitCost: 2 }).then(v => { window.res = v; });
            }""")
            pg.wait_for_selector('dialog.sheet[open] form.sl-form')
            pg.select_option('dialog.sheet[open] [name=platform]', 'main-propre')
            fill({'qty': 2, 'price': '10'})
            pg.click('dialog.sheet[open] button[type=submit]')
            pg.wait_for_function("() => window.res !== 'en cours'")
            r = ev("() => ({ q: C.qtyOf('sv03.5-025', 'reverse'), s: C.saleGet(window.res) })")
            eq([r['q'], r['s']['kind'], r['s']['finish'], r['s']['qty'], r['s']['cost'], r['s']['platform']], [1, 'card', 'reverse', 2, 4, 'main-propre'], 'carte vendue : finition baissée, vente au journal')

        def t_sell_double():
            # double appui sur « Enregistrer la vente » (la feuille met 210 ms à se fermer) : une seule vente
            pg.wait_for_function("() => !document.getElementById('sheet').open")
            ev("() => { C.clearAll(); C.sealedSet(719691, { qty: 3, cost: 49.9, at: '2024-03-01' }); window.res = 'en cours'; S.openSellSheet({ kind: 'sealed', ref: 719691, name: 'x', maxQty: 3, unitCost: 49.9 }).then(v => { window.res = v; }); }")
            pg.wait_for_selector('dialog.sheet[open] form.sl-form')
            fill({'qty': 1, 'price': '100'})
            # deux envois avant la fermeture (dans l'appli, la feuille attend le retour de l'historique pour se fermer)
            ev("() => { const f = document.querySelector('dialog.sheet[open] form.sl-form'); f.requestSubmit(); f.requestSubmit(); }")
            pg.wait_for_function("() => window.res !== 'en cours'")
            pg.wait_for_timeout(300)
            eq(ev("() => [C.sealedGet(719691).qty, C.salesAll().length]"), [2, 1], 'double appui : une seule vente, un seul exemplaire retiré')

        for name, fn in [('xirr (TRI)', t_xirr), ('annualized', t_annualized), ('livretA', t_livret), ('deflate', t_deflate),
                         ('netResale, fee, perBooster', t_resale), ('taxCompare', t_tax), ('dac7', t_dac7),
                         ('refs.json et avertissement', t_refs), ('mots interdits', t_words),
                         ('openSellSheet : vente partielle', t_sell_partial), ('openSellSheet : tout le lot, Annuler', t_sell_full),
                         ('openSellSheet : quantité refusée, entrées invalides', t_sell_refuse), ('openSellSheet : carte', t_sell_card),
                         ('openSellSheet : double appui', t_sell_double)]:
            R.run(name, fn)
        R.run('aucune erreur JavaScript', lambda: check(not [e for e in pg.errs if 'entrée invalide' not in e], 'erreurs', pg.errs))
        b.close()
    srv.close()
    sys.exit(R.done())


if __name__ == '__main__':
    main()
