"""Tests du schéma v3 de la collection (STATE, Cardex v3 étape 1) dans Chromium (Playwright).

    python -P tools/tests/store_v3_test.py --port N

Imports v1 / v2 / v3, migration pure et idempotente (au chargement et à l'import), validation (listes blanches, nombres
bornés, textes ≤ 200 caractères, dates, plateformes, charges d'injection HTML), suivis avec objectif et note
(watchGet / watchSet), journal des ventes (salesAll, saleAdd, saleUpdate, saleDel), sellSealed (arithmétique, tout
vendre, quantité refusée, une seule écriture), export → import sans perte, événements, deux onglets (dont une
version d'avant la v3 ouverte dans l'autre). Même banc que store_test.py (tools/tests/f2).
"""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'f2'))
from kit import ROOT, FIX, PORT, HARNESS, serve, Runner, check, eq, console_watch, expected_404s  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

KEY = 'cardex.collection.v1'
SAMPLE = open(os.path.join(ROOT, 'tools', 'sample_collection.json'), encoding='utf8').read()
COL = './js/state/collection.js'
SAVED = 1795629383519                     # savedAt de la v2 ci-dessous

# sauvegarde v2 (format écrit par la version d'avant) : scellé Cardmarket, suivis sans détails
V2 = {
    'v': 2, 'app': 'cardex', 'exportedAt': '2026-11-27T10:00:00.000Z', 'savedAt': SAVED,
    'cards': {'sv03.5-025': {'id': 'sv03.5-025', 'qty': {'normal': 2}, 'addedAt': 1795629383519, 'name': 'Pikachu',
                             'localId': '025', 'setId': 'sv03.5', 'setName': '151', 'setTotal': 165,
                             'image': 'https://assets.tcgdex.net/fr/sv/sv03.5/025', 'rarity': 'Commune',
                             'category': 'Pokémon', 'dexId': [25]}},
    'sealed': {'719691': {'id': 719691, 'qty': 3, 'cost': 49.9, 'at': '2025-03-01'},
               '5402': {'id': 5402, 'qty': 1, 'cost': None, 'at': ''}},
    'watch': [719691, 812345],
    'tcg': {'sealed': {'999': {'id': 999, 'qty': 1, 'cost': None, 'at': ''}}, 'watch': [1]},
}

# sauvegarde v3 complète
V3 = {
    'v': 3, 'app': 'cardex', 'exportedAt': '2026-11-28T09:00:00.000Z', 'savedAt': SAVED + 86400000,
    'cards': V2['cards'],
    'sealed': {'719691': {'id': 719691, 'qty': 2, 'cost': 49.9, 'at': '2025-03-01'}},
    'watch': [812345, 'abc-1'],
    'watchMeta': {'812345': {'since': '2026-10-01', 'target': 120.5, 'note': 'Pour Noël'},
                  'abc-1': {'since': '2026-11-02', 'target': None, 'note': ''}},
    'sales': [
        {'id': 'k1a2b3c4d5', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 719691, 'name': 'Display 151', 'qty': 1,
         'price': 180, 'fees': 9, 'ship': 7.3, 'platform': 'cardmarket', 'cost': 49.9, 'bought': '2025-03-01'},
        {'id': 'k1a2b3c4d6', 'at': '2026-11-21', 'kind': 'card', 'ref': 'sv03.5-025', 'finish': 'normal',
         'name': 'Pikachu', 'qty': 2, 'price': 1.2, 'fees': 0, 'ship': 0, 'platform': 'main-propre', 'cost': None},
    ],
}

PWN = 'window.pwned=1'
# charges piégées dans les champs de la v3 (FINAL-perf §3.2 : texte rendu sans échappement par un gabarit naïf)
EVIL_SALES = [
    {'id': 'ok1', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 719691, 'qty': 1, 'price': 10,
     'name': '<img src=x onerror="window.pwned=1">', 'platform': '<script>window.pwned=2</script>',
     'evil': '<b>x</b>', 'onclick': PWN},                                                  # gardée : nom échappé, plateforme 'autre'
    {'id': 'ok2', 'at': '2026-11-20', 'kind': 'card', 'ref': 'sv03.5-025', 'qty': 1, 'price': 1,
     'finish': 'normal" onmouseover="window.pwned=3', 'name': 'A' * 201},                  # gardée : finition et nom refusés
    {'id': 'x"><img src=x onerror="window.pwned=4">', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': 1},
    {'id': 'b1', 'at': '2026-02-30', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': 1},          # date impossible
    {'id': 'b2', 'at': '2026-1-5', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': 1},            # format
    {'id': 'b3', 'at': '1899-12-31', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': 1},          # hors bornes
    {'id': 'b4', 'at': '<img src=x onerror=1>', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': 1},
    {'id': 'b5', 'at': '2026-11-20', 'kind': '<svg onload=1>', 'ref': 1, 'qty': 1, 'price': 1},
    {'id': 'b6', 'at': '2026-11-20', 'kind': 'sealed', 'ref': '__proto__', 'qty': 1, 'price': 1},
    {'id': 'b7', 'at': '2026-11-20', 'kind': 'card', 'ref': 'sv03.5-001"><b>', 'qty': 1, 'price': 1},
    {'id': 'b8', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 0, 'price': 1},
    {'id': 'b9', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 1000, 'price': 1},
    {'id': 'b10', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 2.5, 'price': 1},
    {'id': 'b11', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': -1},
    {'id': 'b12', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': 1e7},
    {'id': 'b13', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': '12'},
    {'id': 'b14', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': 5, 'fees': -1},
    {'id': 'b15', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': 5, 'ship': 'NaN'},
    {'id': 'b16', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': 5, 'cost': 1e9},
    {'id': 'b17', 'at': '2026-11-20', 'kind': 'sealed', 'ref': 1, 'qty': 1},                     # sans prix
    {'id': 'ok1', 'at': '2026-11-22', 'kind': 'sealed', 'ref': 1, 'qty': 1, 'price': 99},        # doublon d'identifiant
    '<img src=x onerror="window.pwned=5">', None, 42, ['ok3'],
]
EVIL_V3 = {
    'v': 3, 'savedAt': SAVED,
    'cards': {'sv03.5-025': {'id': 'sv03.5-025', 'qty': {'normal': 1}, 'name': 'Pikachu'}},
    'sealed': {'719691': {'id': 719691, 'qty': 1, 'cost': 10, 'at': '2026-02-31'}},       # date impossible -> ''
    'watch': [719691, 5402, 'abc-1', 777, '<img src=x>', '__proto__'],
    'watchMeta': {
        '719691': {'since': '2026-13-01', 'target': -5, 'note': 'B' * 201, 'evil': 1},           # rien de valide
        '5402': {'since': '2026-10-01', 'target': 1e8, 'note': '<img src=x onerror="window.pwned=6">'},
        'abc-1': {'since': 'demain', 'target': '10', 'note': 42},
        '777': 'pas un objet',
        '888': {'since': '2026-10-01', 'target': 10, 'note': 'pas suivi'},                       # pas suivi : ignoré
        '__proto__': {'target': 1, 'polluted': True},
    },
    'sales': EVIL_SALES,
    'unknown': {'x': 1}, 'prefs': {'theme': 'dark'},
}


def page_with(ctx, srv, ls=None, before=''):
    """Nouvelle page de test ; ls = contenu de la clé de la collection (None : stockage vidé)."""
    pg = ctx.new_page()
    errs = []
    console_watch(pg, errs, expected_404s() + ['data/market/prices/'])
    pg.goto(srv.url + '__f2.html')
    pg.evaluate('([k, v]) => { localStorage.clear(); if (v !== null) localStorage.setItem(k, v); }', [KEY, ls])
    if before:
        pg.evaluate(before)
    pg.evaluate(f'async () => {{ window.C = (await load("{COL}"))[0]; C.warm(); window.tick = () => new Promise(r => setTimeout(r)); }}')
    pg.errs = errs
    return pg


def strip_times(d):
    d = copy.deepcopy(d)
    d.pop('exportedAt', None)
    d.pop('savedAt', None)
    return d


def main():
    srv = serve(ROOT, PORT, overlays={'data/': FIX}, pages={'__f2.html': HARNESS}, exclusive=('data/market/prices/',))
    srv.fail['data/manifest.json'] = 404
    R = Runner('store_v3_test')
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(locale='fr-FR')

        def t_imports():
            pg = page_with(ctx, srv, None)
            r = pg.evaluate('''async ([sample, v2, v3]) => {
              const out = {};
              const day = ms => new Date(ms).toLocaleDateString('sv');
              // v1 (ancienne appli) : cartes, scellé et suivis TCGplayer mis de côté, pas de détails de suivi
              const s = JSON.parse(sample);
              s.sealed = { '735067': { id: 735067, qty: 2, cost: 50, at: '2026-01-02' } }; s.watch = [735052];
              out.r1 = C.importText(JSON.stringify(s));
              out.v1 = { n: C.all().length, legacy: C.legacySealed(), watch: C.watchList(), sales: C.salesAll(),
                         meta: C._debug.data().watchMeta, v: JSON.parse(C.exportText()).v };
              C.clearAll(); await tick();
              // v2 : scellé Cardmarket, chaque suivi reçoit since = jour du savedAt du fichier
              out.r2 = C.importText(JSON.stringify(v2));
              out.v2 = { sealed: C.sealedAll(), watch: C.watchList(), g1: C.watchGet(719691), g2: C.watchGet('812345'),
                         legacy: C.legacySealed(), sales: C.salesAll(), day: day(v2.savedAt) };
              C.clearAll(); await tick();
              // v3 : tout
              out.r3 = C.importText(JSON.stringify(v3));
              out.v3 = { sealed: C.sealedAll(), watch: C.watchList(), g1: C.watchGet(812345), g2: C.watchGet('abc-1'),
                         sales: C.salesAll(), stored: JSON.parse(localStorage.getItem('cardex.collection.v1')) };
              return out;
            }''', [SAMPLE, V2, V3])
            eq(r['v1']['n'], 24, 'v1 : cartes')
            eq(r['v1']['legacy']['watch'], [735052], 'v1 : suivis TCGplayer mis de côté')
            eq([x['id'] for x in r['v1']['legacy']['sealed']], [735067], 'v1 : scellé TCGplayer mis de côté')
            eq([r['v1']['watch'], r['v1']['sales'], r['v1']['meta']], [[], [], {}], 'v1 : ni suivi Cardmarket ni vente')
            eq(r['v1']['v'], 3, 'export en v3')
            eq(r['r1']['sales'], 0, 'v1 : compte des ventes')
            eq(sorted(x['id'] for x in r['v2']['sealed']), [5402, 719691], 'v2 : scellé Cardmarket')
            eq(r['v2']['watch'], [719691, 812345], 'v2 : suivis')
            eq(r['v2']['g1'], {'since': r['v2']['day'], 'target': None, 'note': ''}, 'v2 : détails créés (depuis = savedAt)')
            eq(r['v2']['g2'], r['v2']['g1'], 'v2 : id texte ou nombre')
            eq(r['v2']['legacy'], {'sealed': [{'id': 999, 'qty': 1, 'cost': None, 'at': ''}], 'watch': [1]}, 'v2 : reste à relier gardé')
            eq(r['v2']['sales'], [], 'v2 : journal vide')
            eq(r['r2']['watch'], 3, 'v2 : suivis comptés (dont celui de l’ancienne version à relier)')
            eq(r['v3']['g1'], {'since': '2026-10-01', 'target': 120.5, 'note': 'Pour Noël'}, 'v3 : objectif et note')
            eq(r['v3']['g2'], {'since': '2026-11-02', 'target': None, 'note': ''}, 'v3 : suivi sans objectif')
            eq([x['id'] for x in r['v3']['sales']], ['k1a2b3c4d6', 'k1a2b3c4d5'], 'v3 : ventes, la plus récente d’abord')
            eq(r['v3']['sales'][1], V3['sales'][0], 'v3 : vente intacte')
            eq(r['r3']['sales'], 2, 'v3 : ventes comptées')
            st = r['v3']['stored']
            check(st['v'] == 3 and len(st['sales']) == 2 and st['watchMeta']['812345']['target'] == 120.5, 'v3 enregistré tel quel', st)
            check(not pg.errs, 'erreurs', pg.errs)
            pg.close()
            return f"v1 {r['r1']['cards']} cartes, v2 {r['r2']}, v3 {r['r3']}"

        def t_load_v2():
            # collection v2 dans le stockage : migrée en mémoire au chargement, réécrite en v3 au premier changement
            raw = json.dumps(V2)
            pg = page_with(ctx, srv, raw)
            r = pg.evaluate('''async () => {
              const untouched = localStorage.getItem('cardex.collection.v1');
              const g = C.watchGet(719691), n = C.sealedGet(719691).qty;
              C.watchSet(719691, { target: 150 });
              await tick();
              const saved = JSON.parse(localStorage.getItem('cardex.collection.v1'));
              return { untouched, g, n, saved };
            }''')
            eq(r['untouched'], raw, 'le chargement ne réécrit pas le stockage')
            check(r['g']['since'] and r['g']['target'] is None, 'détails du suivi créés au chargement', r['g'])
            eq(r['n'], 3, 'scellé v2 lu comme Cardmarket')
            s = r['saved']
            eq(s['v'], 3, 'v3 écrit')
            eq(sorted(s.keys()), sorted(['v', 'cards', 'sealed', 'watch', 'watchMeta', 'sales', 'savedAt', 'tcg']), 'champs du v3')
            eq(s['watchMeta']['719691']['target'], 150, 'objectif enregistré')
            eq(s['sales'], [], 'journal vide')
            check('fixFin' not in s, 'v2 : pas de revue des finitions', s.get('fixFin'))
            check(not pg.errs, 'erreurs', pg.errs)
            pg.close()

        def t_idempotent():
            pg = page_with(ctx, srv, None)
            r = pg.evaluate('''async (docs) => {
              const out = [];
              for (const d of docs) {
                const before = JSON.stringify(d);
                const a = C.migrate(d), b = C.migrate(a), c = C.migrate(JSON.parse(JSON.stringify(a)));
                const s = C.migrate(d, { strict: true }), s2 = C.migrate(s, { strict: true });
                out.push({ pure: JSON.stringify(d) === before, same: JSON.stringify(a) === JSON.stringify(C.migrate(d)),
                           idem: JSON.stringify(a) === JSON.stringify(b) && JSON.stringify(a) === JSON.stringify(c),
                           idemStrict: JSON.stringify(s) === JSON.stringify(s2), v: a.v, nb: [b.skipped, b.salesSkipped],
                           keys: Object.keys(a).sort() });
              }
              return out;
            }''', [json.loads(SAMPLE), V2, V3, EVIL_V3, {'v': 3, 'cards': {}}, {'cards': {}, 'v': 7, 'sealed': {'1': {'qty': 1}}}])
            for i, x in enumerate(r):
                check(x['pure'], f'doc {i} : entrée non modifiée')
                check(x['same'], f'doc {i} : déterministe')
                check(x['idem'] and x['idemStrict'], f'doc {i} : migrate(migrate(x)) = migrate(x)', x)
                eq(x['v'], 3, f'doc {i} : v3')
                eq(x['nb'], [0, 0], f'doc {i} : rien de rejeté au deuxième passage')
                check({'v', 'cards', 'sealed', 'watch', 'watchMeta', 'sales', 'savedAt'} <= set(x['keys']), f'doc {i} : champs', x['keys'])
            check(not pg.errs, 'erreurs', pg.errs)
            pg.close()
            return f'{len(r)} documents (v1, v2, v3, piégé, vide, version future)'

        def t_validation():
            pg = page_with(ctx, srv, None)
            r = pg.evaluate('''async (evil) => {
              const [D] = await load('./js/core/dom.js');
              const res = C.importText(JSON.stringify(evil));
              await tick();
              const sales = C.salesAll(), d = C._debug.data();
              const metas = Object.fromEntries(C.watchList().map(w => [String(w), C.watchGet(w)]));
              // gabarit naïf (sans échappement) sur les champs structurés, html`` sur les textes libres
              const box = document.createElement('div');
              box.innerHTML = sales.map(s => `<div class="sale p-${s.platform} k-${s.kind}" data-id="${s.id}" data-ref="${s.ref}" data-at="${s.at}"
                   data-finish="${s.finish || ''}"></div>`).join('')
                + String(D.html`${sales.map(s => D.html`<p title="${s.name}">${s.name}</p>`)}${Object.values(metas).map(m => D.html`<p>${m.note}</p>`)}`);
              document.body.append(box);
              await new Promise(r => setTimeout(r, 50));
              return { res, sales, metas, day0: new Date(evil.savedAt).toLocaleDateString('sv'), watch: C.watchList(), sealed: C.sealedAll(), metaKeys: Object.keys(d.watchMeta).sort(),
                       topKeys: Object.keys(d).sort(), injected: box.querySelectorAll('img, script, b, svg, [onmouseover], [onclick]').length,
                       pwned: window.pwned || 0, proto: ({}).target, polluted: ({}).polluted };
            }''', EVIL_V3)
            sales = {s['id']: s for s in r['sales']}
            eq(sorted(sales), ['ok1', 'ok2'], 'ventes valides seulement (doublon : la première gardée)')
            ok1, ok2 = sales['ok1'], sales['ok2']
            eq(sorted(ok1.keys()), sorted(['id', 'at', 'kind', 'ref', 'name', 'qty', 'price', 'fees', 'ship', 'platform', 'cost']),
               'liste blanche des champs (inconnus retirés)')
            eq(ok1['platform'], 'autre', 'plateforme inconnue -> autre')
            eq(ok1['name'], '<img src=x onerror="window.pwned=1">', 'texte libre gardé tel quel (échappé à l’affichage)')
            eq([ok1['price'], ok1['fees'], ok1['ship'], ok1['cost']], [10, 0, 0, None], 'montants par défaut')
            eq(ok2['name'], '', 'nom > 200 caractères refusé')
            check('finish' not in ok2, 'finition piégée refusée', ok2)
            eq(r['res']['salesSkipped'], len(EVIL_V3['sales']) - 2, 'ventes rejetées comptées à part')
            eq(r['res']['skipped'], 0, 'skipped : cartes et scellé seulement (comparé à leur nombre par l’écran d’import)')
            eq(r['res']['sales'], 2, 'ventes importées')
            eq(r['watch'], [719691, 5402, 'abc-1', 777], 'suivis valides')
            eq(r['metaKeys'], ['5402', '719691', '777', 'abc-1'], 'un détail par suivi, rien d’autre')
            m = r['metas']
            eq(m['719691'], {'since': r['day0'], 'target': None, 'note': ''}, 'date impossible (-> jour du savedAt), objectif négatif, note trop longue refusés')
            eq(m['5402'], {'since': '2026-10-01', 'target': None, 'note': '<img src=x onerror="window.pwned=6">'}, 'objectif hors bornes refusé, note gardée en texte')
            eq([m['abc-1']['target'], m['abc-1']['note']], [None, ''], 'objectif texte et note non texte refusés')
            eq(m['777']['target'], None, 'détails illisibles : vides')
            eq(r['sealed'], [{'id': 719691, 'qty': 1, 'cost': 10, 'at': ''}], 'scellé : date impossible vidée')
            eq(r['topKeys'], sorted(['v', 'cards', 'sealed', 'watch', 'watchMeta', 'sales', 'savedAt']), 'champs inconnus retirés')
            eq(r['injected'], 0, 'aucun élément injecté')
            eq(r['pwned'], 0, 'aucun script exécuté')
            check(r['proto'] is None and r['polluted'] is None, 'pas de pollution de prototype')
            # API : entrées invalides refusées (TypeError / RangeError), rien ne change
            a = pg.evaluate('''async () => {
              const rev = C.rev(), n = C.salesAll().length, out = [];
              const tries = [
                () => C.saleAdd({ kind: 'sealed', ref: 1, qty: 1 }),
                () => C.saleAdd({ kind: 'sealed', ref: 1, qty: 1, price: 5, at: '2026-02-30' }),
                () => C.saleAdd({ kind: 'sealed', ref: 1, qty: 1, price: 5, fees: -2 }),
                () => C.saleAdd({ kind: 'carte', ref: 'sv03.5-025', qty: 1, price: 5 }),
                () => C.saleAdd({ kind: 'card', ref: 'sv03.5-025"><b>', qty: 1, price: 5 }),
                () => C.saleAdd(null),
                () => C.saleUpdate('ok1', { qty: 0 }),
                () => C.saleUpdate('ok1', { price: Infinity }),
                () => C.watchSet(719691, { target: -1 }),
                () => C.watchSet(719691, { target: 0 }),
                () => C.watchSet(719691, { target: '12' }),
                () => C.watchSet(719691, { note: 12 }),
                () => C.watchSet('<img>', { note: 'x' }),
                () => C.watchSet('__proto__', { note: 'x' }),
              ];
              for (const f of tries) { try { f(); out.push('accepté'); } catch (e) { out.push(e.constructor.name); } }
              await tick();
              // nettoyage par l'API : contrôles retirés, bords nettoyés, tronqué à 200
              const rtl = String.fromCharCode(0x202e), nul = String.fromCharCode(0);
              const id = C.saleAdd({ kind: 'sealed', ref: 1, qty: 1, price: 5, name: `  Dis${nul}play${rtl} 151  `, fees: 0.004 });
              const g = C.watchSet(5402, { note: 'C'.repeat(300) });
              return { out, rev: C.rev() - rev, n: C.salesAll().length - n, s: C.saleGet(id), note: g.note.length };
            }''')
            eq(a['out'], ['TypeError'] * 6 + ['TypeError'] * 2 + ['TypeError'] * 6, 'entrées invalides refusées')
            eq(a['n'], 1, 'aucune vente ajoutée par les essais refusés')
            eq(a['rev'], 2, 'seulement les deux changements valides')
            eq([a['s']['name'], a['s']['fees']], ['Display 151', 0], 'nom nettoyé, montant arrondi au centime')
            eq(a['note'], 200, 'note tronquée à 200 caractères (API)')
            check(not pg.errs, 'erreurs', pg.errs)
            pg.close()
            return f"{r['res']}"

        def t_sell_sealed():
            pg = page_with(ctx, srv, None, before='''() => {
              const orig = Storage.prototype.setItem; window.writes = 0;
              Storage.prototype.setItem = function (k, v) { if (k === 'cardex.collection.v1') window.writes++; return orig.call(this, k, v); };
            }''')
            r = pg.evaluate('''async () => {
              const batches = []; C.on(e => batches.push(e.map(x => [x.type, String(x.id)])));
              C.sealedSet(719691, { qty: 3, cost: 49.9, at: '2025-03-01' });
              C.sealedSet(5402, { qty: 2, cost: null, at: '' });
              C.sealedSet(6000, { qty: 3, cost: 16.67, at: '2026-01-10' });
              await tick();
              const w0 = window.writes, b0 = batches.length;
              const total0 = C.sealedGet(719691).cost * C.sealedGet(719691).qty;
              const id1 = C.sellSealed(719691, { qty: 1, price: 180, fees: 9.5, ship: 7.3, platform: 'cardmarket', at: '2026-11-20', name: 'Display 151' });
              const syncLot = { ...C.sealedGet(719691) }, syncSale = C.saleGet(id1);   // déjà fait (synchrone)
              await tick();
              const w1 = window.writes - w0, batch = batches[b0];
              const s1 = C.saleGet(id1), lot1 = { ...C.sealedGet(719691) };
              // refus : plus que possédé, quantité invalide, produit absent, vente invalide -> rien ne change
              const rev = C.rev(), errs = [];
              for (const f of [() => C.sellSealed(719691, { qty: 3, price: 10 }), () => C.sellSealed(719691, { qty: 0, price: 10 }),
                               () => C.sellSealed(719691, { qty: 1.5, price: 10 }), () => C.sellSealed(42, { qty: 1, price: 10 }),
                               () => C.sellSealed(719691, { qty: 1, price: -10 }), () => C.sellSealed(719691, { qty: 1, price: 10, at: '2026-02-30' }),
                               () => C.sellSealed('__proto__', { qty: 1, price: 10 })])
                { try { f(); errs.push('accepté'); } catch (e) { errs.push(e.constructor.name); } }
              const refused = { rev: C.rev() - rev, lot: { ...C.sealedGet(719691) }, n: C.salesAll().length };
              // tout le reste : le produit disparaît
              const id2 = C.sellSealed('719691', { qty: 2, price: 400, platform: 'vinted' });
              const s2 = C.saleGet(id2);
              // prix d'achat inconnu, et arrondi
              const id3 = C.sellSealed(5402, { qty: 1, price: 50 });
              const id4 = C.sellSealed(6000, { qty: 2, price: 90, fees: 4.5 });
              await tick();
              return { id1, syncLot, syncSale, w1, batch, s1, lot1, total0, errs, refused, s2, gone: C.sealedGet(719691) ?? null,
                       s3: C.saleGet(id3), lot3: C.sealedGet(5402), s4: C.saleGet(id4), lot4: C.sealedGet(6000),
                       sales: C.salesAll().map(s => s.id), today: new Date().toLocaleDateString('sv') };
            }''')
            s1 = r['s1']
            eq(s1, {'id': r['id1'], 'at': '2026-11-20', 'kind': 'sealed', 'ref': 719691, 'name': 'Display 151', 'qty': 1,
                    'price': 180, 'fees': 9.5, 'ship': 7.3, 'platform': 'cardmarket', 'cost': 49.9, 'bought': '2025-03-01'}, 'vente partielle')
            eq(r['lot1'], {'id': 719691, 'qty': 2, 'cost': 49.9, 'at': '2025-03-01'}, 'lot restant : quantité baissée, prix à l’unité inchangé')
            check(abs(r['lot1']['cost'] * r['lot1']['qty'] + s1['cost'] - r['total0']) < 1e-9, 'coût du lot conservé (part qty/possédés dans la vente)',
                  r['lot1'], s1['cost'], r['total0'])
            eq(round(r['total0'] * 1 / 3, 2), s1['cost'], 'coût × qty / possédés')
            eq(r['syncLot']['qty'], 2, 'appliqué tout de suite')
            check(r['syncSale'] is not None, 'vente visible tout de suite')
            eq(r['w1'], 1, 'une seule écriture')
            eq(r['batch'], [['sealed', '719691'], ['sales', r['id1']]], 'événements sealed + sales dans le même lot')
            eq(r['errs'], ['RangeError', 'TypeError', 'TypeError', 'RangeError', 'TypeError', 'TypeError', 'RangeError'], 'ventes refusées')
            eq(r['refused'], {'rev': 0, 'lot': r['lot1'], 'n': 1}, 'refus : rien ne change')
            eq([r['s2']['qty'], r['s2']['cost'], r['s2']['platform'], r['s2']['at'], r['s2']['fees'], r['s2']['ship']],
               [2, 99.8, 'vinted', r['today'], 0, 0], 'tout vendre : coût du lot entier, date du jour par défaut')
            eq(r['gone'], None, 'tout vendre retire le produit')
            eq([r['s3']['cost'], 'bought' in r['s3'], r['lot3']['qty']], [None, False, 1], 'prix d’achat inconnu : coût null')
            eq([r['s4']['cost'], r['lot4']['qty'], r['lot4']['cost']], [33.34, 1, 16.67], 'arrondi au centime')
            eq(len(r['sales']), 4, 'quatre ventes')
            check(not pg.errs, 'erreurs', pg.errs)
            pg.close()
            return f"1/3 → {s1['cost']} €, reste {r['lot1']['qty']} × {r['lot1']['cost']} €"

        def t_sales_api():
            pg = page_with(ctx, srv, None)
            r = pg.evaluate('''async () => {
              const evs = []; C.on(e => evs.push(...e.map(x => x.type + ':' + (x.id ?? ''))));
              const a = C.saleAdd({ at: '2026-11-01', kind: 'card', ref: 'sv03.5-025', finish: 'reverse', name: 'Pikachu', qty: 2, price: 3, fees: 0.2, platform: 'ebay', cost: 0.5 });
              const b = C.saleAdd({ at: '2026-11-03', kind: 'sealed', ref: 719691, qty: 1, price: 150 });
              const c = C.saleAdd({ at: '2026-11-01', kind: 'sealed', ref: '5402', qty: 1, price: 40, bought: '2024-06-30' });
              await tick();
              const order = C.salesAll().map(s => s.id);
              const copy = C.salesAll()[0]; copy.price = 1e6; const g = C.saleGet(b); g.qty = 99;
              const intact = C.saleGet(b);
              const u1 = C.saleUpdate(a, { price: 3.5, finish: null, cost: undefined, id: 'autre', evil: '<b>' });
              const u0 = C.saleUpdate(a, { price: 3.5 });        // sans effet : pas d'événement
              const u2 = C.saleUpdate('nope', { price: 1 });
              const d1 = C.saleDel(c), d2 = C.saleDel(c);
              await tick();
              return { a, b, c, order, intact, u1, u0, u2, d1, d2, sa: C.saleGet(a), left: C.salesAll().map(s => s.id), evs,
                       ids: [a, b, c].every(x => /^[a-z0-9]{8,24}$/.test(x)) && new Set([a, b, c]).size === 3,
                       stored: JSON.parse(localStorage.getItem('cardex.collection.v1')).sales.length };
            }''')
            eq(r['order'], [r['b'], r['c'], r['a']], 'ordre : date de vente décroissante, puis dernier ajouté')
            eq([r['intact']['price'], r['intact']['qty']], [150, 1], 'copies défensives')
            check(r['ids'], 'identifiants créés, distincts', r)
            eq([r['u1'], r['u0'], r['u2'], r['d1'], r['d2']], [True, True, False, True, False], 'résultats')
            sa = r['sa']
            eq([sa['id'], sa['price'], 'finish' in sa, sa['cost'], 'evil' in sa], [r['a'], 3.5, False, 0.5, False],
               'saleUpdate : champs changés, null vide la finition, undefined garde, id fixe, inconnu ignoré')
            eq(r['left'], [r['b'], r['a']], 'saleDel')
            eq(r['evs'], [f"sales:{r['a']}", f"sales:{r['b']}", f"sales:{r['c']}", f"sales:{r['a']}", f"sales:{r['c']}"], 'événements sales (avec id)')
            eq(r['stored'], 2, 'enregistré')
            check(not pg.errs, 'erreurs', pg.errs)
            pg.close()

        def t_watch_meta():
            pg = page_with(ctx, srv, None)
            r = pg.evaluate('''async () => {
              const evs = []; C.on(e => evs.push(...e.map(x => x.type + ':' + x.id)));
              const today = new Date().toLocaleDateString('sv');
              const none = C.watchGet(719691);
              const s1 = C.watchSet(719691, { target: 120.456, note: '  Pour Noël  ' });   // crée le suivi
              const w1 = C.watching('719691');
              const s2 = C.watchSet('719691', { note: 'Sous blister' });                   // objectif gardé
              const s3 = C.watchSet(719691, { note: 'Sous blister' });                     // sans effet
              const s4 = C.watchSet(719691, { target: null });                             // objectif enlevé
              const t1 = C.toggleWatch(5402), g5402 = C.watchGet(5402);
              C.watchSet(5402, { target: 35 });
              await tick();
              const back = C.exportText();
              C._debug.reload();                                   // relu depuis le stockage
              const reread = [C.watchGet(719691), C.watchGet(5402)];
              C.clearAll(); await tick();
              const res = C.importText(back);
              const after = [C.watchGet(719691), C.watchGet(5402)], list = C.watchList();
              const t2 = C.toggleWatch(5402), gone = C.watchGet(5402);
              await tick();
              const stored = JSON.parse(localStorage.getItem('cardex.collection.v1'));
              return { today, none, s1, w1, s2, s3, s4, t1, g5402, reread, res, after, list, t2, gone, metaKeys: Object.keys(stored.watchMeta), evs };
            }''')
            t = r['today']
            eq(r['none'], None, 'pas suivi : null')
            eq(r['s1'], {'since': t, 'target': 120.46, 'note': 'Pour Noël'}, 'watchSet crée le suivi (objectif au centime, note nettoyée)')
            check(r['w1'], 'watching() voit le suivi créé par watchSet')
            eq(r['s2'], {'since': t, 'target': 120.46, 'note': 'Sous blister'}, 'clé absente : inchangée')
            eq(r['s4'], {'since': t, 'target': None, 'note': 'Sous blister'}, 'null enlève l’objectif')
            eq(r['g5402'], {'since': t, 'target': None, 'note': ''}, 'toggleWatch : suivi daté du jour')
            exp = [{'since': t, 'target': None, 'note': 'Sous blister'}, {'since': t, 'target': 35, 'note': ''}]
            eq(r['reread'], exp, 'relu depuis le stockage')
            eq(r['after'], exp, 'export → import : objectif et note gardés')
            eq(r['list'], [719691, 5402], 'ordre des suivis gardé')
            eq([r['t1'], r['t2'], r['gone']], [True, False, None], 'toggleWatch')
            eq(r['metaKeys'], ['719691'], 'détails retirés avec le suivi')
            eq(r['res']['watch'], 2, 'import : suivis comptés')
            eq(r['evs'], ['watch:719691', 'watch:719691', 'watch:719691', 'watch:5402', 'watch:5402', 'reload:undefined',
                          'reload:undefined', 'watch:5402'], 'événements watch (un par vrai changement)')
            check(not pg.errs, 'erreurs', pg.errs)
            pg.close()

        def t_merge_rules():
            pg = page_with(ctx, srv, None)
            r = pg.evaluate('''async (v3) => {
              C.watchSet(812345, { note: 'à moi' });                       // suivi sans objectif, depuis aujourd'hui
              C.saleAdd({ at: '2026-01-01', kind: 'sealed', ref: 1, qty: 1, price: 1 });
              C._debug.data().sales[0].id = 'k1a2b3c4d5';                   // même identifiant qu'une vente du fichier
              const res = C.importText(JSON.stringify(v3));
              const again = C.importText(JSON.stringify(v3));               // deuxième fois : rien de nouveau
              return { res, again, g: C.watchGet(812345), sale: C.saleGet('k1a2b3c4d5'), n: C.salesAll().length };
            }''', V3)
            eq(r['g'], {'since': '2026-10-01', 'target': 120.5, 'note': 'à moi'}, 'suivi existant : objectif complété, note gardée, depuis le plus ancien')
            eq([r['sale']['price'], r['n']], [1, 2], 'vente de même identifiant : la nôtre est gardée')
            eq(r['res']['sales'], 1, 'une vente nouvelle')
            eq({k: v for k, v in r['again'].items() if k not in ('skipped', 'salesSkipped')}, {'cards': 0, 'updated': 0, 'sealed': 0, 'watch': 0, 'sales': 0, 'saved': True},
               'réimport : rien de nouveau')
            check(not pg.errs, 'erreurs', pg.errs)
            pg.close()

        def t_lossless():
            v1 = json.loads(SAMPLE)
            v1['sealed'] = {'735067': {'id': 735067, 'qty': 2, 'cost': 50, 'at': '2026-01-02'}}
            v1['watch'] = [735052]
            pg = page_with(ctx, srv, json.dumps(v1))
            r = pg.evaluate('''async () => {
              C.sealedSet(719691, { qty: 3, cost: 49.9, at: '2025-03-01' });
              C.sealedSet('abc-1', { qty: 1, cost: null, at: '' });
              C.watchSet(812345, { target: 99.99, note: 'Note <b>gras</b>\\nligne 2' });
              C.toggleWatch(5402);
              C.sellSealed(719691, { qty: 1, price: 180, fees: 9, ship: 7.3, platform: 'cardmarket', at: '2026-11-20', name: 'Display « 151 »' });
              C.saleAdd({ at: '2026-11-21', kind: 'card', ref: 'sv03.5-025', finish: 'normal', name: 'Pikachu', qty: 1, price: 0.5, platform: 'leboncoin' });
              await tick();
              const e1 = JSON.parse(C.exportText());
              C.clearAll(); await tick();
              const res = C.importText(JSON.stringify(e1));
              await tick();
              const e2 = JSON.parse(C.exportText());
              return { e1, e2, res };
            }''')
            e1, e2 = strip_times(r['e1']), strip_times(r['e2'])
            check('tcg' in e1 and e1.get('fixFin') == 1, 'v1 : scellé à relier et finitions à revoir dans l’export', e1.get('tcg'), e1.get('fixFin'))
            eq(e2, e1, 'export → import → export identique')
            eq(json.dumps(e2, sort_keys=False), json.dumps(e1, sort_keys=False), 'même ordre')
            eq([len(e1['cards']), len(e1['sales']), len(e1['watch']), len(e1['watchMeta']), len(e1['sealed'])], [24, 2, 2, 2, 2], 'contenu')
            check(not pg.errs, 'erreurs', pg.errs)
            pg.close()
            return f"{len(json.dumps(r['e1']))} octets, {r['res']}"

        def t_events_noop():
            pg = page_with(ctx, srv, None, before='''() => {
              const orig = Storage.prototype.setItem; window.writes = 0;
              Storage.prototype.setItem = function (k, v) { if (k === 'cardex.collection.v1') window.writes++; return orig.call(this, k, v); };
            }''')
            r = pg.evaluate('''async () => {
              const calls = []; C.on(e => calls.push(e.map(x => x.type)));
              C.watchSet(1, { target: 10 }); C.watchSet(1, { note: 'x' }); C.saleAdd({ kind: 'sealed', ref: 1, qty: 1, price: 2 });
              const sync = calls.length;
              await tick();
              const w = window.writes;
              C.watchSet(1, { target: 10, note: 'x' });                // rien ne change : ni événement ni écriture
              await tick();
              return { sync, calls, w, w2: window.writes };
            }''')
            eq(r['sync'], 0, 'rien de synchrone')
            eq(r['calls'], [['watch', 'watch', 'sales']], 'un lot par microtâche')
            eq([r['w'], r['w2']], [1, 1], 'une écriture par lot, aucune sans changement')
            pg.close()

        def t_two_tabs():
            a = page_with(ctx, srv, None)
            a.evaluate('() => { window.evs = []; C.on(e => window.evs.push(...e)); }')
            bp = ctx.new_page()
            errs = []
            console_watch(bp, errs, expected_404s())
            bp.goto(srv.url + '__f2.html')
            bp.evaluate(f'async () => {{ window.C = (await load("{COL}"))[0]; window.evs = []; C.on(e => window.evs.push(...e)); }}')
            a.evaluate('''async () => { C.sealedSet(719691, { qty: 3, cost: 49.9, at: '2025-03-01' });
              C.watchSet(812345, { target: 80, note: 'onglet A' });
              window.sid = C.sellSealed(719691, { qty: 1, price: 150, at: '2026-11-20' }); }''')
            bp.wait_for_function('() => window.evs.some(e => e.type === "reload")', timeout=5000)
            r = bp.evaluate('() => ({ g: C.watchGet(812345), sales: C.salesAll(), lot: C.sealedGet(719691) })')
            sid = a.evaluate('() => window.sid')
            eq(r['g']['target'], 80, 'autre onglet : objectif relu')
            eq([s['id'] for s in r['sales']], [sid], 'autre onglet : vente relue')
            eq(r['lot']['qty'], 2, 'autre onglet : lot relu')
            a.evaluate('() => { window.evs.length = 0; }')
            bp.evaluate('''async (id) => { C.saleUpdate(id, { price: 160 }); C.watchSet(812345, { note: 'onglet B' }); }''', sid)
            a.wait_for_function('() => window.evs.some(e => e.type === "reload")', timeout=5000)
            r2 = a.evaluate('(id) => ({ p: C.saleGet(id).price, n: C.watchGet(812345).note, t: C.watchGet(812345).target })', sid)
            eq(r2, {'p': 160, 'n': 'onglet B', 't': 80}, 'retour vers le premier onglet, sans perte')

            # une version d'avant la v3 ouverte dans l'onglet B relit la v3 comme une v1 et réécrit une v2 : scellé Cardmarket mis
            # de côté (tcg), ni ventes ni détails de suivi. L'onglet A garde tout en mémoire et l'enregistre au changement suivant.
            a.evaluate('() => { window.evs.length = 0; }')
            stored = json.loads(bp.evaluate('() => localStorage.getItem("cardex.collection.v1")'))
            older = {'v': 2, 'cards': stored['cards'], 'sealed': {'5402': {'id': 5402, 'qty': 1, 'cost': 20, 'at': ''}}, 'watch': [],
                     'tcg': {'sealed': stored['sealed'], 'watch': stored['watch']}, 'savedAt': stored['savedAt'] + 1}
            older['cards'] = {**older['cards'], 'sv03.5-004': {'id': 'sv03.5-004', 'qty': {'reverse': 1}, 'name': 'Salamèche'}}
            bp.evaluate('(v) => localStorage.setItem("cardex.collection.v1", v)', json.dumps(older))
            a.wait_for_function('() => window.evs.some(e => e.type === "reload")', timeout=5000)
            r3 = a.evaluate('''async (id) => { const out = { lot: C.sealedGet(719691), other: C.sealedGet(5402), legacy: C.legacySealed(),
                watch: C.watchList(), g: C.watchGet(812345), sale: C.saleGet(id), card: C.qtyOf('sv03.5-004', 'reverse') };
              C.add({ id: 'sv03.5-001' }, 'normal'); await tick();
              out.saved = JSON.parse(localStorage.getItem('cardex.collection.v1'));
              return out; }''', sid)
            eq(r3['lot']['qty'], 2, 'scellé Cardmarket remis à sa place')
            eq(r3['other']['qty'], 1, 'ajout de l’ancienne version gardé')
            eq(r3['legacy'], {'sealed': [], 'watch': []}, 'rien laissé de côté')
            eq(r3['watch'], [812345], 'suivi remis')
            eq(r3['g'], {'since': r3['g']['since'], 'target': 80, 'note': 'onglet B'}, 'détails du suivi gardés')
            check(r3['sale'] and r3['sale']['price'] == 160, 'vente gardée', r3['sale'])
            eq(r3['card'], 1, 'carte ajoutée par l’ancienne version')
            sv = r3['saved']
            check(sv['v'] == 3 and len(sv['sales']) == 1 and sv['watchMeta']['812345']['target'] == 80 and '719691' in sv['sealed'] and 'tcg' not in sv,
                  'enregistré complet au changement suivant', sv)
            # collection vidée par l'ancienne version : elle reste vide
            a.evaluate('() => { window.evs.length = 0; }')
            bp.evaluate('() => localStorage.setItem("cardex.collection.v1", JSON.stringify({ v: 2, cards: {}, sealed: {}, watch: [], savedAt: Date.now() }))')
            a.wait_for_function('() => window.evs.some(e => e.type === "reload")', timeout=5000)
            r4 = a.evaluate('() => ({ n: C.all().length, s: C.sealedAll().length, v: C.salesAll().length, w: C.watchList().length })')
            eq(r4, {'n': 0, 's': 0, 'v': 0, 'w': 0}, 'effacement venu de l’autre onglet respecté')
            check(not errs and not a.errs, 'erreurs', errs, a.errs)
            a.close(); bp.close()

        def t_older_tab_legacy():
            # R-STATE : une version d'avant la v3 relit la v3 comme une v1 et jette `tcg` (vrai reste TCGplayer de la v1) ;
            # l'onglet v3 doit le remettre. Et si elle l'avait relié (v2 gardée en mémoire), linkLegacySealed le retire ensuite.
            a = page_with(ctx, srv, json.dumps(V2))
            a.evaluate('() => { window.evs = []; C.on(e => window.evs.push(...e)); }')
            bp = ctx.new_page()
            errs = []
            console_watch(bp, errs, expected_404s())
            bp.goto(srv.url + '__f2.html')
            a.evaluate('async () => { C.watchSet(812345, { target: 50 }); await tick(); }')
            st = json.loads(a.evaluate(f'() => localStorage.getItem("{KEY}")'))
            check(st['tcg'] == V2['tcg'], 'reste à relier écrit en v3', st.get('tcg'))
            read_as_v1 = {'v': 2, 'cards': st['cards'], 'sealed': {}, 'watch': [], 'savedAt': st['savedAt'] + 1,
                          'tcg': {'sealed': st['sealed'], 'watch': st['watch']}}
            a.evaluate('() => { window.evs.length = 0; }')
            bp.evaluate('(v) => localStorage.setItem("cardex.collection.v1", v)', json.dumps(read_as_v1))
            a.wait_for_function('() => window.evs.some(e => e.type === "reload")', timeout=5000)
            r = a.evaluate('''async () => { const out = { legacy: C.legacySealed(), sealed: C.sealedAll().map(s => s.id).sort(), watch: C.watchList(),
                g: C.watchGet(812345) };
              C.add({ id: 'sv03.5-001' }, 'normal'); await tick();
              out.saved = JSON.parse(localStorage.getItem('cardex.collection.v1')).tcg; return out; }''')
            eq(r['legacy'], {'sealed': [{'id': 999, 'qty': 1, 'cost': None, 'at': ''}], 'watch': [1]}, 'reste TCGplayer remis')
            eq([r['sealed'], r['watch'], r['g']['target']], [[5402, 719691], [719691, 812345], 50], 'scellé, suivis et détails remis')
            eq(r['saved'], V2['tcg'], 'reste TCGplayer enregistré au changement suivant')
            # v2 gardée en mémoire par l'ancienne version, qui a relié 999 -> 555 et 1 -> 556 : remis à relier, puis retiré
            st = json.loads(a.evaluate(f'() => localStorage.getItem("{KEY}")'))
            linked = {'v': 2, 'cards': st['cards'], 'savedAt': st['savedAt'] + 1,
                      'sealed': {**st['sealed'], '555': {'id': 555, 'qty': 1, 'cost': None, 'at': ''}}, 'watch': st['watch'] + [556]}
            a.evaluate('() => { window.evs.length = 0; }')
            bp.evaluate('(v) => localStorage.setItem("cardex.collection.v1", v)', json.dumps(linked))
            a.wait_for_function('() => window.evs.some(e => e.type === "reload")', timeout=5000)
            r2 = a.evaluate('''async () => { const before = C.legacySealed(); const res = await C.linkLegacySealed({ 999: 555, 1: 556 });
              return { before, res, after: C.legacySealed(), n555: C.sealedAll().filter(s => s.id === 555).length, watch: C.watchList() }; }''')
            eq([len(r2['before']['sealed']), r2['before']['watch']], [1, [1]], 'reste remis à relier')
            eq([r2['res'], r2['after'], r2['n555']], [{'linked': 2, 'left': 0}, {'sealed': [], 'watch': []}, 1], 'déjà relié : retiré sans doublon')
            eq(r2['watch'], [719691, 812345, 556], 'suivis sans doublon')
            check(not errs and not a.errs, 'erreurs', errs, a.errs)
            a.close(); bp.close()

        def t_text_cut():
            # R-STATE : coupe à 200 sans espace final ni moitié d'emoji -> relecture et export -> import identiques
            pg = page_with(ctx, srv, None)
            r = pg.evaluate('''async () => {
              const spaced = 'a'.repeat(199) + ' bcd', emoji = 'a'.repeat(199) + '\\u{1F525}';
              const g1 = C.watchSet(1, { note: spaced }), g2 = C.watchSet(2, { note: emoji });
              const id = C.saleAdd({ kind: 'sealed', ref: 1, qty: 1, price: 1, name: spaced });
              await tick();
              const e1 = C.exportText(), m = C.migrate(JSON.parse(localStorage.getItem('cardex.collection.v1')));
              C.clearAll(); await tick(); C.importText(e1); await tick();
              const last = g2.note.charCodeAt(g2.note.length - 1);
              return { n1: g1.note.length, n2: g2.note.length, lone: last >= 0xd800 && last <= 0xdfff,
                       same: [m.watchMeta['1'].note === g1.note, C.watchGet(1).note === g1.note, C.watchGet(2).note === g2.note,
                              C.saleGet(id).name === g1.note] };
            }''')
            eq([r['n1'], r['n2'], r['lone']], [199, 199, False], 'coupé sans espace final ni moitié de paire')
            eq(r['same'], [True] * 4, 'relu et réimporté sans changement')
            # identifiants de produit : entiers sûrs seulement ; journal plein : ventes du fichier comptées comme rejetées
            r = pg.evaluate('''async () => {
              C.clearAll(); await tick();
              const big = C.importText(JSON.stringify({ v: 3, cards: {}, sealed: { x: { id: 1e300, qty: 1 } }, watch: [1e300] }));
              const sales = Array.from({ length: 5000 }, (_, i) => ({ id: 's' + i, at: '2026-01-01', kind: 'sealed', ref: 1, qty: 1, price: 1 }));
              C.importText(JSON.stringify({ v: 3, cards: {}, sales }));
              const more = C.importText(JSON.stringify({ v: 3, cards: {}, sales: [{ id: 'zz', at: '2026-01-01', kind: 'sealed', ref: 1, qty: 1, price: 1 }] }));
              return { big: [big.sealed, big.skipped, C.sealedAll().length], more: [more.sales, more.salesSkipped], n: C.salesAll().length };
            }''')
            eq(r['big'], [0, 1, 0], 'identifiant hors entiers sûrs refusé')
            eq([r['more'], r['n']], [[0, 1], 5000], 'journal plein : vente du fichier comptée comme rejetée')
            check(not pg.errs, 'erreurs', pg.errs)
            pg.close()

        def t_clear():
            pg = page_with(ctx, srv, None)
            r = pg.evaluate('''async () => { C.watchSet(1, { target: 5 }); C.saleAdd({ kind: 'sealed', ref: 1, qty: 1, price: 2 });
              await tick(); C.clearAll(); await tick();
              return { s: C.salesAll(), w: C.watchList(), g: C.watchGet(1), saved: JSON.parse(localStorage.getItem('cardex.collection.v1')) }; }''')
            eq([r['s'], r['w'], r['g']], [[], [], None], 'tout effacé')
            eq([r['saved']['v'], r['saved']['sales'], r['saved']['watchMeta']], [3, [], {}], 'v3 vide enregistré')
            pg.close()

        for name, fn in [('imports v1, v2, v3', t_imports),
                         ('v2 dans le stockage : migrée au chargement', t_load_v2),
                         ('migration pure et idempotente', t_idempotent),
                         ('validation (charges d’injection, bornes, dates, plateformes)', t_validation),
                         ('sellSealed : arithmétique, tout vendre, refus, une écriture', t_sell_sealed),
                         ('journal des ventes (saleAdd, saleUpdate, saleDel, ordre)', t_sales_api),
                         ('suivis : objectif et note (watchGet, watchSet)', t_watch_meta),
                         ('import : règles de fusion (suivis, ventes)', t_merge_rules),
                         ('export → import sans perte', t_lossless),
                         ('événements groupés, aucun sans changement', t_events_noop),
                         ('deux onglets (dont une version d’avant la v3)', t_two_tabs),
                         ('version d’avant la v3 : reste TCGplayer remis', t_older_tab_legacy),
                         ('textes coupés à 200, ids sûrs, journal plein', t_text_cut),
                         ('tout effacer', t_clear)]:
            R.run(name, fn)
        b.close()
    srv.close()
    return R.done()


if __name__ == '__main__':
    sys.exit(main())
