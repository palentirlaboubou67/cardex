"""Tests d'ACH (Cardex v3 étape 1 : Acheter, « Où acheter », fiche produit, fiche carte) dans Chromium (Playwright).

    python -P tools/tests/ach_test.py --port N

1. data/shops.json : motifs https avec {q}, aucun paramètre d'affiliation, groupes connus, ids uniques, dates.
2. buyLinksHTML (js/components/wheretobuy.js) : requête piégée (balises, guillemets, javascript:) échappée dans le texte
   et encodée dans les adresses, target="_blank" rel="noopener noreferrer", groupes, ligne « Vérifie le prix et le
   stock sur le site. », lien Cardmarket filtré (français, Near Mint ou mieux) et lien sans filtre de secours,
   paramètre cardmarket piégé ignoré, fichier piégé (motifs http, javascript:, sans {q}, groupe inconnu, doublons)
   filtré, fichier absent (liens Cardmarket seuls et mention hors ligne).
3. « À venir » : module du calendrier remplacé par un module de test (contrat SPEC-ETAPE1 §5.1) : ligne du catalogue,
   fiche produit (date, « Voir la sortie »), produit sorti sans libellé, produit du calendrier absent du catalogue
   (fiche courte) ; puis, si js/data/calendar.js (CAL) existe, le vrai module avec un data/calendar.json de test.
4. Suivi : feuille objectif de prix et note (« 12,50 »), aller-retour par watchGet, note HTML gardée en texte, saisie
   refusée, objectif effacé, « Ne plus suivre », « en vente sous ton objectif ».
5. « J'ai vendu » : seulement quand le produit est possédé ; openSellSheet (js/features/sell.js, remplacé par un module
   qui note ses arguments) reçoit { kind, ref, name, maxQty, unitCost } ; avec le vrai module (INV), une feuille s'ouvre.
6. Fiche carte : cellule de prix (« toutes langues, tous états »), feuille « Acheter cette carte ».
7. Journal des requêtes : aucune requête vers une boutique, Cardmarket, eBay, Vinted ou Leboncoin.
"""
import json
import os
import re
import sys
from urllib.parse import unquote

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'f2'))
from kit import ROOT, PORT, HARNESS, serve, Runner, check, eq, console_watch, expected_404s  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

SHOPS = json.load(open(os.path.join(ROOT, 'data', 'shops.json'), encoding='utf8'))
SAMPLE = open(os.path.join(ROOT, 'tools', 'sample_collection.json'), encoding='utf8').read()
HAS_CAL = os.path.isfile(os.path.join(ROOT, 'js', 'data', 'calendar.js'))
HAS_SELL = os.path.isfile(os.path.join(ROOT, 'js', 'features', 'sell.js'))
WTB = './js/components/wheretobuy.js'
ETB, BOX, GHOST = 903955, 903956, 924662          # ETB et display Règne Delta (catalogue), produit absent du catalogue

# paramètres d'affiliation ou de suivi connus (Amazon tag, Awin awc, eBay mkcid/campid, CJ, Impact, UTM…)
AFF = re.compile(r'[?&#;](aff|affid|aff_id|affiliate|awc|tag|ref|partner|campid|mkcid|mkrid|mkevt|customid|clickref|cjevent|irclickid|gclid|ranmid|raneaid|siteid|utm_[a-z]+)=', re.I)
HOSTS = {re.match(r'https://([^/]+)/', s['search']).group(1) for s in SHOPS['shops'] + SHOPS['singles']}
HOSTS |= {'cardmarket.com', 'ebay.fr', 'vinted.fr', 'leboncoin.fr'}
REMOTE = re.compile(r'^https://(assets\.tcgdex\.net|images\.scrydex\.com|api\.tcgdex\.net|tcgplayer-cdn\.tcgplayer\.com|raw\.githubusercontent\.com|cdn\.jsdelivr\.net)/')
IGNORE = ['assets.tcgdex.net', 'images.scrydex.com', 'api.tcgdex.net', 'tcgplayer-cdn', 'raw.githubusercontent.com', 'cdn.jsdelivr.net',
          'net::ERR_FAILED'] + ([] if HAS_CAL else ['js/data/calendar.js'])     + ([] if os.path.isfile(os.path.join(ROOT, 'data', 'calendar.json')) else ['data/calendar.json'])
EVIL = '"><img src=x onerror="window.pwned=1"></a><script>window.pwned=2</script> javascript:alert(1) & ’'

# module du calendrier de test (contrat SPEC-ETAPE1 §5.1 : load, byCardmarket, dateLabel…)
CAL_STUB = """
const E = [
  { id: 'me07-etb', parent: 'me07', name: { fr: 'Coffret test – à venir', en: 'Test ETB' }, type: 'etb', status: 'annonce',
    confidence: 'officiel', date: { value: '2027-02-06', precision: 'day', label: null }, links: { cardmarket: [%d] } },
  { id: 'me06-box', parent: 'me06', name: { fr: 'Display test – sorti' }, type: 'box', status: 'sorti', confidence: 'officiel',
    date: { value: '2026-11-06', precision: 'day', label: null }, links: { cardmarket: [%d] } },
  { id: 'me07-box', parent: 'me07', name: { fr: 'Display – Poings Fluides <b>x</b>', en: 'Fist Booster Box' }, type: 'box',
    status: 'precommande', confidence: 'revendeur', date: { value: '2027-02', precision: 'month', label: null }, links: { cardmarket: [%d] } },
];
export async function load() { window.__calLoads = (window.__calLoads || 0) + 1; return { entries: E, events: [], built: '2026-11-28T04:00:00Z' }; }
export const entry = id => E.find(e => e.id === id);
export const children = id => E.filter(e => e.parent === id);
export const byCardmarket = id => E.find(e => e.links.cardmarket.includes(Number(id)));
export const dateLabel = e => (e.date.precision === 'day' ? '6 févr. 2027' : 'février 2027');
export const unseen = () => 0;
export function markSeen() {}
export function follow() {}
export const followed = () => false;
export const icsFor = () => '';
export const FEED = 'calendar.ics';
""" % (ETB, BOX, GHOST)

SELL_STUB = """
export function openSellSheet(a) { (window.__sell ||= []).push(a); return Promise.resolve(null); }
"""

# calendrier de test au format de SPEC-ETAPE1 §4.1 (vrai module de CAL)
CAL_JSON = {
    'v': 1, 'built': '2026-11-28T04:20:00Z',
    'entries': [
        {'id': 'test-etb', 'parent': 'test', 'name': {'fr': 'Coffret test', 'en': 'Test ETB'}, 'type': 'etb', 'region': 'fr',
         'date': {'value': '2027-02-06', 'precision': 'day', 'label': None}, 'extraDates': {}, 'status': 'annonce',
         'confidence': 'officiel', 'msrp': {'eur': None}, 'sources': [{'url': 'https://www.pokemon.com/fr', 'kind': 'officiel', 'seen': '2026-11-19'}],
         'links': {'tcgdexSet': None, 'cardmarketExpansion': None, 'cardmarket': [ETB]}, 'precommandeCardmarket': None,
         'auto': False, 'updated': '2026-11-28'},
    ],
    'events': [],
}


def main():
    srv = serve(ROOT, port=PORT, pages={'__f2.html': HARNESS})
    run = Runner('ACH (Acheter, où acheter, fiches produit et carte)')
    requests = []
    errors = []

    def watch_requests(ctx):
        ctx.on('request', lambda r: requests.append(r.url))
        ctx.route(REMOTE, lambda r: r.fulfill(status=404, body=''))

    def app(b, hsh, w=390, ls=SAMPLE, theme='light'):
        ctx = b.new_context(viewport={'width': w, 'height': 844 if w < 900 else 800}, color_scheme=theme, service_workers='block')
        watch_requests(ctx)
        if ls is not None:
            ctx.add_init_script("try { if (!localStorage.getItem('cardex.collection.v1')) localStorage.setItem('cardex.collection.v1', %s); } catch (e) {}" % json.dumps(ls))
        pg = ctx.new_page()
        pg.errs = []
        console_watch(pg, pg.errs, expected_404s() + IGNORE)
        pg.goto(srv.url + 'index.html' + hsh)
        pg.wait_for_function("() => document.documentElement.classList.contains('ready')")
        pg.evaluate('() => window.__cardex.settled()')
        return ctx, pg

    def harness(b):
        ctx = b.new_context(service_workers='block')
        watch_requests(ctx)
        pg = ctx.new_page()
        pg.errs = []
        console_watch(pg, pg.errs, expected_404s())
        pg.goto(srv.url + '__f2.html')
        pg.evaluate(f'async () => {{ window.W = (await load("{WTB}"))[0]; }}')
        return ctx, pg

    def done(ctx, pg):
        errors.extend(pg.errs)
        e = list(pg.errs)
        ctx.close()
        check(not e, 'erreurs JavaScript ou console', e)

    # ---------- 1. data/shops.json ----------
    def t_shops_json():
        ids = set()
        groups = {g['id'] for g in SHOPS['groups']}
        eq(SHOPS.get('v'), 1, 'version')
        check({'tcg', 'gsa', 'off'} <= groups, 'groupes tcg, gsa, off', sorted(groups))
        for s in SHOPS['shops'] + SHOPS['singles']:
            check(s['id'] not in ids, f'id unique {s["id"]}')
            ids.add(s['id'])
            u = s['search']
            check(u.startswith('https://') and u.count('{q}') == 1, f'motif https avec un seul {{q}} : {s["id"]}', u)
            check(not AFF.search(u.replace('{q}', 'x')), f'aucun paramètre d’affiliation : {s["id"]}', u)
            check(s.get('checked') is None or re.fullmatch(r'\d{4}-\d{2}-\d{2}', s['checked']), f'checked date ou null : {s["id"]}')
            check(isinstance(s.get('readable'), bool), f'readable booléen : {s["id"]}')
        for s in SHOPS['shops']:
            check(s['group'] in groups, f'groupe connu : {s["id"]}')
            check(set(s['for']) <= {'sealed', 'card'} and s['for'], f'for valide : {s["id"]}')
        check({'cardmarket', 'ebay', 'vinted', 'leboncoin'} <= {s['id'] for s in SHOPS['singles']}, 'cartes : Cardmarket, eBay, Vinted, Leboncoin')
        return f"{len(SHOPS['shops'])} boutiques, {len(SHOPS['singles'])} sites pour les cartes, {sum(1 for s in SHOPS['shops'] if s['checked'])} motifs vus"

    # ---------- 2. buyLinksHTML ----------
    LINKS = """(sel) => [...document.querySelectorAll(sel + ' a')].map(a => ({ href: a.href, raw: a.getAttribute('href'), target: a.target,
        rel: a.rel, label: a.getAttribute('aria-label') || '', text: a.textContent.trim() }))"""

    def t_links_sealed(b):
        ctx, pg = harness(b)
        n = pg.evaluate('async () => { const d = await W.load(); return [d.shops.length, d.singles.length, d.groups.length]; }')
        eq(n[0], len(SHOPS['shops']), 'boutiques chargées')
        out = pg.evaluate("""(q) => { const box = document.getElementById('out');
            box.innerHTML = String(W.buyLinksHTML({ kind: 'sealed', query: q, cardmarket: 'javascript:alert(1)' }));
            return { imgs: box.querySelectorAll('img, script').length, pwned: window.pwned ?? null,
              sects: [...box.querySelectorAll('.sect')].map(s => s.textContent), note: box.querySelector('.wtb-note')?.textContent,
              grid: box.querySelectorAll('.wtb-grid').length }; }""", EVIL)
        eq(out['imgs'], 0, 'aucune balise injectée')
        eq(out['pwned'], None, 'aucun script exécuté')
        eq(out['sects'], ['Boutiques spécialisées', 'Grandes enseignes'], 'groupes (Officiel vide : masqué)')
        eq(out['note'], 'Vérifie le prix et le stock sur le site.', 'ligne d’aide')
        links = pg.evaluate(LINKS, '#out')
        eq(len(links), 1 + len([s for s in SHOPS['shops'] if 'sealed' in s['for']]), 'Cardmarket + une ligne par boutique')
        clean = re.sub(r'\s+', ' ', EVIL.replace('’', "'")).strip()      # requête nettoyée (cleanQuery)
        for a in links:
            check(a['target'] == '_blank', 'target="_blank"', a)
            check('noopener' in a['rel'].split() and 'noreferrer' in a['rel'].split(), 'rel="noopener noreferrer"', a)
            check(a['href'].startswith('https://') and not a['raw'].lower().startswith('javascript'), 'adresse https', a)
            check(not AFF.search(a['href']), 'aucun paramètre d’affiliation', a)
            check('(s’ouvre dans un nouvel onglet)' in a['label'], 'nom accessible : nouvel onglet', a)
            check(clean in unquote(a['raw']) and '<' not in a['raw'] and '"' not in a['raw'], 'requête encodée dans l’adresse', a['raw'][:200])
        check(links[0]['href'].startswith('https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString='), 'cardmarket piégé ignoré : recherche Cardmarket construite', links[0])
        # cardmarket fourni (adresse de la fiche) : gardé tel quel
        cm = pg.evaluate("""() => { const box = document.getElementById('out');
            box.innerHTML = String(W.buyLinksHTML({ kind: 'sealed', query: 'Display Règne Delta', cardmarket: 'https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString=Delta%20Reign%20Booster%20Box' }));
            return box.querySelector('a').href; }""")
        eq(cm, 'https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString=Delta%20Reign%20Booster%20Box', 'lien Cardmarket de la fiche')
        done(ctx, pg)
        return f'{len(links)} liens'

    def t_links_card(b):
        ctx, pg = harness(b)
        pg.evaluate("""async () => { await W.load(); const box = document.getElementById('out');
            box.innerHTML = String(W.buyLinksHTML({ kind: 'card', query: 'Pikachu 025/165',
              cardmarket: 'https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString=Pikachu' })); }""")
        links = pg.evaluate(LINKS, '#out')
        hrefs = [a['href'] for a in links]
        eq(len(links), 5, 'Cardmarket filtré, Cardmarket sans filtre, eBay, Vinted, Leboncoin')
        eq(hrefs[0], 'https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString=Pikachu&language=2&minCondition=2', 'lien filtré (français, Near Mint ou mieux)')
        eq(hrefs[1], 'https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString=Pikachu', 'lien sans filtre de secours')
        check('Near Mint' in links[0]['text'] and 'français' in links[0]['text'], 'libellé du lien filtré', links[0]['text'])
        check('toutes langues, tous états' in links[1]['text'], 'libellé du lien de secours', links[1]['text'])
        for a, host in zip(links[2:], ('www.ebay.fr', 'www.vinted.fr', 'www.leboncoin.fr')):
            check(a['href'].startswith(f'https://{host}/') and 'Pikachu%20025%2F165' in a['href'], f'recherche « Pikachu 025/165 » sur {host}', a['href'])
        for a in links:
            check(a['target'] == '_blank' and {'noopener', 'noreferrer'} <= set(a['rel'].split()), 'nouvel onglet, noopener noreferrer', a)
        # sans adresse Cardmarket : construite depuis data/shops.json, filtrée aussi
        h2 = pg.evaluate("() => { const box = document.getElementById('out'); box.innerHTML = String(W.buyLinksHTML({ kind: 'card', query: 'Mew ex' })); return [...box.querySelectorAll('a')].slice(0, 2).map(a => a.href); }")
        eq(h2, ['https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString=Mew%20ex&language=2&minCondition=2',
                'https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString=Mew%20ex'], 'liens Cardmarket construits')
        eq(pg.evaluate("() => W.cmFiltered('javascript:alert(1)')"), '', 'cmFiltered refuse une adresse non https')
        eq(pg.evaluate("() => W.searchUrl('https://ex.fr/s?q={q}', 'a&b=c#d')"), 'https://ex.fr/s?q=a%26b%3Dc%23d', 'requête encodée (& = #)')
        done(ctx, pg)

    def t_links_bad_file(b):
        bad = {'v': 1, 'groups': [{'id': 'tcg', 'label': 'Boutiques <b>spé</b>'}, {'id': 'X Y', 'label': 'mauvais id'}],
               'shops': [
                   {'id': 'ok', 'name': 'Bonne <i>boutique</i>', 'group': 'tcg', 'for': ['sealed'], 'search': 'https://www.ok.fr/s?q={q}', 'checked': None, 'readable': True},
                   {'id': 'ok', 'name': 'Doublon', 'group': 'tcg', 'for': ['sealed'], 'search': 'https://www.ok2.fr/s?q={q}'},
                   {'id': 'js', 'name': 'JS', 'group': 'tcg', 'for': ['sealed'], 'search': 'javascript:alert(1)//{q}'},
                   {'id': 'http', 'name': 'HTTP', 'group': 'tcg', 'for': ['sealed'], 'search': 'http://www.http.fr/s?q={q}'},
                   {'id': 'noq', 'name': 'Sans q', 'group': 'tcg', 'for': ['sealed'], 'search': 'https://www.noq.fr/s'},
                   {'id': 'grp', 'name': 'Groupe inconnu', 'group': 'zzz', 'for': ['sealed'], 'search': 'https://www.grp.fr/s?q={q}'},
                   {'id': 'data', 'name': 'Data', 'group': 'tcg', 'for': ['sealed'], 'search': 'data:text/html,{q}'},
                   None, 42, 'x'],
               'singles': [{'id': 'ebay', 'name': 'eBay', 'search': 'https://www.ebay.fr/sch/i.html?_nkw={q}'}, {'id': 'vinted', 'name': 'V', 'search': 'ftp://x/{q}'}]}
        srv.pages['data/shops.json'] = (json.dumps(bad), 'application/json')
        try:
            ctx, pg = harness(b)
            d = pg.evaluate('async () => W.load()')
            eq([s['id'] for s in d['shops']], ['ok'], 'seule la boutique valide est gardée')
            eq([s['id'] for s in d['singles']], ['ebay'], 'seul le site valide est gardé')
            out = pg.evaluate("""() => { const box = document.getElementById('out'); box.innerHTML = String(W.buyLinksHTML({ kind: 'sealed', query: 'x' }));
                return { tags: box.querySelectorAll('b, i').length, text: box.textContent }; }""")
            eq(out['tags'], 0, 'noms et libellés du fichier échappés')
            check('Bonne <i>boutique</i>' in out['text'], 'nom gardé en texte', out['text'][:200])
            done(ctx, pg)
        finally:
            srv.pages.pop('data/shops.json', None)
        # fichier absent : Cardmarket seul et la mention hors ligne
        srv.fail['data/shops.json'] = 404
        try:
            ctx, pg = harness(b)
            pg.errs.clear()
            out = pg.evaluate("""async () => { const d = await W.load(); const box = document.getElementById('out');
                box.innerHTML = String(W.buyLinksHTML({ kind: 'card', query: 'Pikachu' }));
                return { d, n: box.querySelectorAll('a').length, off: !!box.querySelector('.wtb-off'), note: box.querySelector('.wtb-note')?.textContent }; }""")
            eq(out['d'], None, 'load() → null')
            eq(out['n'], 2, 'liens Cardmarket (filtré et sans filtre) seuls')
            check(out['off'] and out['note'], 'mention « indisponible » et ligne d’aide', out)
            pg.errs[:] = [e for e in pg.errs if 'shops.json' not in e and '404' not in e]
            done(ctx, pg)
        finally:
            srv.fail.pop('data/shops.json', None)

    # ---------- 3. « À venir » ----------
    def t_soon_stub(b):
        srv.pages['js/data/calendar.js'] = (CAL_STUB, 'text/javascript; charset=utf-8')
        try:
            ctx, pg = app(b, '#/acheter/scelle?type=etb')
            pg.wait_for_selector(f'#v-buy .mk-plist .row[data-product="{ETB}"]', timeout=20000)
            row = pg.evaluate(f"""() => {{ const r = document.querySelector('#v-buy .row[data-product="{ETB}"]');
                return {{ soon: r.querySelector('.ach-soon')?.textContent, low: r.querySelector('.ach-low')?.textContent, label: r.getAttribute('aria-label') }}; }}""")
            eq(row['soon'], 'À venir · 6 févr. 2027', 'ligne du catalogue : « À venir · 6 févr. 2027 »')
            check('À venir · 6 févr. 2027' in row['label'], 'nom accessible de la ligne', row['label'])
            check(row['low'] is None or re.fullmatch(r'dès\s[\d\s,]+€\s·\stoutes\slangues', row['low']), '« dès X € · toutes langues »', row['low'])
            pg.evaluate("() => window.__cardex.router.go('#/acheter/scelle?type=box')")
            pg.wait_for_selector(f'#v-buy .row[data-product="{BOX}"]', timeout=10000)
            eq(pg.evaluate(f"() => document.querySelector('#v-buy .row[data-product=\"{BOX}\"] .ach-soon')"), None, 'produit sorti : pas de libellé')
            lows = pg.evaluate("() => [...document.querySelectorAll('#v-buy .mk-plist .ach-low')].map(e => e.textContent)")
            check(lows and all(re.fullmatch(r'dès\s[\d\s,]+€\s·\stoutes\slangues', x) for x in lows), 'toutes les lignes « dès … · toutes langues »', lows[:3])
            # fiche produit
            pg.evaluate(f"() => window.__cardex.router.go('#/produit/{ETB}')")
            pg.wait_for_selector('#v-product .ach-soonline', timeout=10000)
            p = pg.evaluate("""() => ({ line: document.querySelector('#v-product .ach-soonline').textContent,
                sortie: [...document.querySelectorAll('#v-product a.row')].find(a => a.textContent.includes('Voir la sortie'))?.getAttribute('href') || null,
                low: document.querySelector('#v-product .mk-plow')?.textContent || null })""")
            eq(p['line'], 'À venir6 févr. 2027', 'fiche : badge « À venir » et date')
            eq(p['sortie'], '#/sortie/me07-etb', 'fiche : « Voir la sortie »')
            check(p['low'] is None or p['low'].endswith('· toutes langues, tous états'), 'fiche : « dès » qualifié', p['low'])
            pg.evaluate(f"() => window.__cardex.router.go('#/produit/{BOX}')")
            pg.wait_for_function(f"() => document.querySelector('#v-product .mk-ptitle') && !document.querySelector('#v-product .ach-soonline')", timeout=10000)
            # produit du calendrier absent du catalogue : fiche courte
            pg.evaluate(f"() => window.__cardex.router.go('#/produit/{GHOST}')")
            pg.wait_for_selector('#v-product .ach-soonline', timeout=10000)
            g = pg.evaluate("""() => ({ t: document.querySelector('#v-product .mk-ptitle').textContent, b: document.querySelectorAll('#v-product .mk-ptitle b').length,
                line: document.querySelector('#v-product .ach-soonline').textContent, links: document.querySelectorAll('#v-product .wtb-a').length,
                follow: !!document.querySelector('#v-product [data-follow]'), title: document.title })""")
            eq(g['t'], 'Display – Poings Fluides <b>x</b>', 'fiche courte : nom du calendrier (texte)')
            eq(g['b'], 0, 'fiche courte : nom échappé')
            eq(g['line'], 'À venirfévrier 2027 · en précommande · date non officielle', 'fiche courte : date, statut, confiance')
            check(g['links'] > 5 and g['follow'], 'fiche courte : où acheter et suivi', g)
            check(pg.evaluate("() => window.__calLoads") >= 1, 'calendrier chargé')
            done(ctx, pg)
        finally:
            srv.pages.pop('js/data/calendar.js', None)

    def t_soon_real(b):
        if not HAS_CAL:
            from kit import Skip
            raise Skip('js/data/calendar.js (CAL) absent')
        srv.pages['data/calendar.json'] = (json.dumps(CAL_JSON), 'application/json')
        try:
            ctx, pg = app(b, '#/acheter/scelle?type=etb')
            pg.wait_for_selector(f'#v-buy .row[data-product="{ETB}"]', timeout=20000)
            want = pg.evaluate("""async (id) => { const c = await import('./js/data/calendar.js'); await c.load(); const e = c.byCardmarket(id);
                return e ? 'À venir · ' + c.dateLabel(e) : null; }""", ETB)
            got = pg.evaluate(f"() => document.querySelector('#v-buy .row[data-product=\"{ETB}\"] .ach-soon')?.textContent || null")
            check(want and want.startswith('À venir · '), 'le vrai module trouve le produit (byCardmarket)', want)
            eq(got, want, 'ligne du catalogue avec le vrai calendrier')
            done(ctx, pg)
        finally:
            srv.pages.pop('data/calendar.json', None)

    # ---------- 4. Suivi ----------
    def t_follow(b):
        ctx, pg = app(b, f'#/produit/{ETB}')
        pg.wait_for_selector('#v-product [data-follow]', timeout=20000)
        eq(pg.evaluate(f"async () => (await import('./js/state/collection.js')).watchGet({ETB})"), None, 'pas suivi au départ')
        pg.click('#v-product [data-follow]')
        pg.wait_for_selector('dialog.sheet[open] form.ach-fform')
        eq(pg.evaluate("() => document.querySelector('dialog.sheet[open] .sheet-title').textContent"), 'Suivre ce produit', 'titre de la feuille')
        # saisie refusée
        pg.fill('dialog.sheet[open] input[name="target"]', 'abc')
        pg.click('dialog.sheet[open] button[type="submit"]')
        check(pg.evaluate("() => !document.querySelector('dialog.sheet[open] .ach-ferr').hidden && document.querySelector('dialog.sheet[open] input[name=target]').getAttribute('aria-invalid') === 'true'"), 'objectif illisible : message et champ marqué')
        eq(pg.evaluate(f"async () => (await import('./js/state/collection.js')).watching({ETB})"), False, 'rien enregistré')
        pg.fill('dialog.sheet[open] input[name="target"]', '12,50')
        pg.fill('dialog.sheet[open] input[name="note"]', 'Pour Noël <b>x</b>')
        pg.click('dialog.sheet[open] button[type="submit"]')
        pg.wait_for_function("() => !document.getElementById('sheet').open")
        w = pg.evaluate(f"async () => (await import('./js/state/collection.js')).watchGet({ETB})")
        eq((w['target'], w['note']), (12.5, 'Pour Noël <b>x</b>'), 'watchGet après la feuille')
        pg.wait_for_function("() => document.querySelector('#v-product .ach-follow.on')")
        r = pg.evaluate("() => { const r = document.querySelector('#v-product .ach-follow'); return { t: r.querySelector('.t').textContent, note: r.querySelector('.ach-note')?.textContent, b: r.querySelectorAll('.ach-note b').length, star: document.querySelector('.appbar .acts [data-act=\"0\"]').getAttribute('aria-pressed') }; }")
        eq(r['t'].replace(' ', ' '), 'Objectif 12,50 €', 'ligne Suivi : objectif')
        eq((r['note'], r['b']), ('Pour Noël <b>x</b>', 0), 'note gardée en texte')
        eq(r['star'], 'true', 'étoile de la barre allumée')
        # la feuille rouverte reprend les valeurs ; objectif au-dessus de « dès » : « en vente sous ton objectif »
        pg.click('#v-product [data-follow]')
        pg.wait_for_selector('dialog.sheet[open] form.ach-fform')
        v = pg.evaluate("() => [document.querySelector('dialog.sheet[open] input[name=target]').value, document.querySelector('dialog.sheet[open] input[name=note]').value]")
        eq(v, ['12,50', 'Pour Noël <b>x</b>'], 'feuille rouverte : valeurs')
        pg.fill('dialog.sheet[open] input[name="target"]', '1 000')
        pg.click('dialog.sheet[open] button[type="submit"]')
        pg.wait_for_function("() => !document.getElementById('sheet').open")
        eq(pg.evaluate(f"async () => (await import('./js/state/collection.js')).watchGet({ETB}).target"), 1000, '« 1 000 » lu 1000')
        low = pg.evaluate(f"async () => (await import('./js/data/sealed.js')).get({ETB}).low")
        under = pg.evaluate("() => document.querySelector('#v-product .ach-under')?.textContent || null")
        eq(under, 'En vente sous ton objectif' if low is not None else None, '« En vente sous ton objectif »')
        if low is not None:
            check(pg.evaluate("() => document.querySelector('#v-product .ach-underl').textContent").endswith('· toutes langues'), '« dès » qualifié sur la ligne du suivi')
        # objectif effacé
        pg.click('#v-product [data-follow]')
        pg.wait_for_selector('dialog.sheet[open] form.ach-fform')
        pg.fill('dialog.sheet[open] input[name="target"]', '')
        pg.click('dialog.sheet[open] button[type="submit"]')
        pg.wait_for_function("() => !document.getElementById('sheet').open")
        eq(pg.evaluate(f"async () => (await import('./js/state/collection.js')).watchGet({ETB}).target"), None, 'objectif effacé')
        eq(pg.evaluate("() => document.querySelector('#v-product .ach-follow .t').textContent"), 'Suivi, sans objectif de prix', 'ligne sans objectif')
        # ne plus suivre
        pg.click('#v-product [data-follow]')
        pg.wait_for_selector('dialog.sheet[open] [data-unfollow]')
        pg.click('dialog.sheet[open] [data-unfollow]')
        pg.wait_for_function("() => !document.getElementById('sheet').open")
        eq(pg.evaluate(f"async () => (await import('./js/state/collection.js')).watching({ETB})"), False, '« Ne plus suivre »')
        pg.wait_for_function("() => document.querySelector('.appbar .acts [data-act=\"0\"]').getAttribute('aria-pressed') === 'false' && !document.querySelector('#v-product .ach-follow.on')")
        done(ctx, pg)

    # ---------- 5. « J'ai vendu » ----------
    def t_sell(b):
        srv.pages['js/features/sell.js'] = (SELL_STUB, 'text/javascript; charset=utf-8')
        try:
            ctx, pg = app(b, f'#/produit/{ETB}')
            pg.wait_for_selector('#v-product .mk-own [data-own]', timeout=20000)
            eq(pg.evaluate("() => document.querySelectorAll('#v-product [data-sell]').length"), 0, 'pas possédé : pas de « J’ai vendu »')
            pg.evaluate(f"async () => (await import('./js/state/collection.js')).sealedSet({ETB}, {{ qty: 2, cost: 50, at: '2026-11-10' }})")
            pg.wait_for_selector('#v-product [data-sell]', timeout=5000)
            check('J’ai vendu' in pg.evaluate("() => document.querySelector('#v-product [data-sell]').textContent"), 'possédé : « J’ai vendu »')
            pg.click('#v-product [data-sell]')
            pg.wait_for_function('() => window.__sell?.length === 1', timeout=5000)
            a = pg.evaluate('() => window.__sell[0]')
            name = pg.evaluate(f"async () => (await import('./js/data/sealed.js')).get({ETB}).fr")
            eq(a, {'kind': 'sealed', 'ref': ETB, 'name': name, 'maxQty': 2, 'unitCost': 50}, 'openSellSheet reçoit le lot')
            pg.evaluate(f"async () => (await import('./js/state/collection.js')).sealedSet({ETB}, null)")
            pg.wait_for_function("() => !document.querySelector('#v-product [data-sell]')", timeout=5000)
            done(ctx, pg)
        finally:
            srv.pages.pop('js/features/sell.js', None)
        if not HAS_SELL:
            return 'module de test seulement (js/features/sell.js absent)'
        ctx, pg = app(b, f'#/produit/{ETB}')
        pg.wait_for_selector('#v-product .mk-own [data-own]', timeout=20000)
        pg.evaluate(f"async () => (await import('./js/state/collection.js')).sealedSet({ETB}, {{ qty: 1, cost: null, at: '' }})")
        pg.wait_for_selector('#v-product [data-sell]', timeout=5000)
        pg.click('#v-product [data-sell]')
        pg.wait_for_selector('dialog.sheet[open]', timeout=5000)
        check(pg.evaluate("() => !!document.querySelector('dialog.sheet[open] form')"), 'vrai module (INV) : la feuille de vente s’ouvre')
        pg.keyboard.press('Escape')
        pg.wait_for_function("() => !document.getElementById('sheet').open")
        done(ctx, pg)
        return 'module de test et vrai module'

    # ---------- 6. fiche carte ----------
    def t_card(b):
        ctx, pg = app(b, '#/carte/sv03.5-025')
        pg.wait_for_selector('#v-card [data-buy]', timeout=20000)
        low = pg.evaluate("() => document.querySelector('#v-card .cp-low')?.textContent || null")
        check(low is None or low.endswith('· toutes langues, tous états'), 'cellule de prix : « dès » qualifié', low)
        kv = pg.evaluate("() => [...document.querySelectorAll('#v-card .cp-price .kv small')].map(s => s.textContent)")
        eq(kv, ['Moy. 7 j', 'Moy. 30 j', 'Hier'], 'plus de « Prix bas » sans réserve')
        pg.click('#v-card [data-buy]')
        pg.wait_for_selector('dialog.sheet[open] .wtb-a', timeout=5000)
        s = pg.evaluate("""() => ({ t: document.querySelector('dialog.sheet[open] .sheet-title').textContent,
            a: [...document.querySelectorAll('dialog.sheet[open] .wtb-a')].map(a => [a.href, a.target, a.rel]) })""")
        eq(s['t'], 'Acheter cette carte', 'titre de la feuille')
        eq(len(s['a']), 5, 'cinq liens')
        check('language=2&minCondition=2' in s['a'][0][0] and 'language=' not in s['a'][1][0], 'Cardmarket filtré puis sans filtre', s['a'][:2])
        check(all('Pikachu%20025%2F165' in h for h, _, _ in s['a'][2:]), 'eBay, Vinted, Leboncoin : « Pikachu 025/165 »', s['a'][2:])
        check(all(t == '_blank' and 'noopener' in r and 'noreferrer' in r for _, t, r in s['a']), 'nouvel onglet, noopener noreferrer')
        pg.keyboard.press('Escape')
        done(ctx, pg)

    # ---------- 7. états hors ligne, étoile de la barre sur une fiche rouverte ----------
    def t_offline(b):
        srv.fail['data/market/sealed.json'] = 503
        try:
            ctx, pg = app(b, '#/acheter/scelle')
            pg.wait_for_selector('#v-buy .mk-sec[data-sec="scelle"] .empty [data-reload]', timeout=20000)
            eq(pg.evaluate("() => document.querySelector('#v-buy .mk-sec[data-sec=\"scelle\"] .empty b').textContent"), 'Catalogue indisponible', 'Scellé : état hors ligne')
            pg.evaluate(f"() => window.__cardex.router.go('#/produit/{ETB}')")
            pg.wait_for_selector('#v-product .empty [data-again]', timeout=20000)
            eq(pg.evaluate("() => document.querySelector('#v-product .empty b').textContent"), 'Fiche indisponible', 'fiche produit : état hors ligne')
            srv.fail.pop('data/market/sealed.json', None)
            pg.click('#v-product .empty [data-again]')
            pg.wait_for_selector('#v-product .ach-wtb .wtb-a', timeout=20000)
            check(pg.evaluate("() => !!document.querySelector('#v-product [data-follow]')"), 'Réessayer : la fiche revient')
            pg.errs[:] = [e for e in pg.errs if 'sealed.json' not in e and '503' not in e]
            done(ctx, pg)
        finally:
            srv.fail.pop('data/market/sealed.json', None)

    def t_star_reopen(b):
        ctx, pg = app(b, '#/acheter/scelle')
        for _ in range(2):          # même adresse ouverte deux fois : main.js garde la fiche sans rappeler la vue
            pg.evaluate("h => window.__cardex.open(h)", f'#/produit/{ETB}')
            pg.wait_for_selector('#v-product [data-follow]', timeout=20000)
            pg.evaluate('() => window.__cardex.settled()')
        pg.click('#v-product [data-follow]')
        pg.wait_for_selector('dialog.sheet[open] form.ach-fform')
        pg.fill('dialog.sheet[open] input[name="target"]', '60')
        pg.click('dialog.sheet[open] button[type="submit"]')
        pg.wait_for_function("() => !document.getElementById('sheet').open")
        pg.wait_for_function("() => document.querySelector('.appbar .acts [data-act=\"0\"]').getAttribute('aria-pressed') === 'true'", timeout=3000)
        done(ctx, pg)

    with sync_playwright() as pw:
        b = pw.chromium.launch()
        run.run('data/shops.json : motifs, affiliation, groupes', t_shops_json)
        run.run('buyLinksHTML scellé : échappement, injection, rel, target, groupes, ligne d’aide', t_links_sealed, b)
        run.run('buyLinksHTML carte : Cardmarket filtré, secours, eBay, Vinted, Leboncoin', t_links_card, b)
        run.run('buyLinksHTML : fichier piégé filtré, fichier absent', t_links_bad_file, b)
        run.run('« À venir » (module de calendrier de test) : catalogue, fiche, fiche courte', t_soon_stub, b)
        run.run('« À venir » avec le vrai calendrier (CAL)', t_soon_real, b)
        run.run('Suivi : objectif de prix et note, aller-retour', t_follow, b)
        run.run('« J’ai vendu » seulement quand le produit est possédé', t_sell, b)
        run.run('fiche carte : cellule de prix, « Acheter cette carte »', t_card, b)
        run.run('états hors ligne (Scellé, fiche produit) et Réessayer', t_offline, b)
        run.run('fiche rouverte à la même adresse : l’étoile de la barre suit le suivi', t_star_reopen, b)

        def t_requests():
            shop = sorted({u for u in requests if re.match(r'^https?://([^/]*\.)?(' + '|'.join(re.escape(h.removeprefix('www.')) for h in HOSTS) + r')(/|$)', u)})
            eq(shop, [], 'aucune requête vers une boutique ou un site de vente')
            return f'{len(requests)} requêtes vues'
        run.run('journal des requêtes : aucun site de vente contacté', t_requests)
        b.close()
    srv.close()
    return run.done()


if __name__ == '__main__':
    sys.exit(main())
