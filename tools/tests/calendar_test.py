"""Tests du calendrier des sorties (CAL, Cardex v3 étape 1, SPEC-ETAPE1 §4.1 et §5.1).

    python -P tools/tests/calendar_test.py --port N

Constructeur (tools/build_calendar.py, sans réseau, sur les copies de tools/calendar/fixtures/) :
 1. dates en français (« 6 février 2027 », « printemps 2027 », « début 2027 », « 2ᵉ trimestre 2027 »…) ;
 2. fil RSS de la presse officielle (copie du 28/11/2026) : JCC seulement, nom et date du produit, sortie du jour ;
 3. premier passage hors ligne : fichiers écrits, entrées attendues, gammes asiatiques et américaines écartées ;
 4. le premier passage n'inonde pas le calendrier (copies de test, et le vrai cache s'il est là) ;
 5. second passage identique : aucun fichier réécrit, aucun évènement ;
 6. passages suivants : nouveau produit d'une extension suivie, nouvelle extension, précommande, date changée, sortie ;
    numéros d'évènements croissants ;
 7. manual.json l'emporte, une entrée manuelle n'est jamais supprimée, entrée détectée cachée ou complétée ;
 8. 200 derniers évènements dans calendar.json, tous gardés dans auto.json ;
 9. source cassée (catalogue tronqué, manual.json invalide, auto.json illisible) : code 2, fichiers précédents gardés ;
10. l'historique d'auto.json ne rétrécit jamais ;
11. calendar.ics conforme (CRLF, lignes de 75 octets pliées, UID stables, DTSTART;VALUE=DATE, échappement) ;
12. manual.json du dépôt valide (sources, McDonald's en rumeur, rien de seulement américain ou japonais).
API js/data/calendar.js dans Chromium (calendar.json construit au test 3) :
13. load, entry, children, byCardmarket, dateLabel, unseen / markSeen / follow, refreshBadge, icsFor, feedUrls,
    données piégées, fichier absent.
Écrans (appli réelle, calendar.json de test) :
14. Acheter › Sorties (point éteint à l'ouverture, puces, passées, S'abonner) et fiches #/sortie/… (produits liés à
    #/produit seulement quand l'id est dans sealed.json, agenda, introuvable).
"""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'f2'))
from kit import ROOT, PORT, HARNESS, serve, Runner, check, eq, console_watch, Skip  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'calendar'))
import cal_build  # noqa: E402
import cal_dates  # noqa: E402
import cal_ics  # noqa: E402
import cal_rss  # noqa: E402

FIX = os.path.join(ROOT, 'tools', 'calendar', 'fixtures')
FIXMK = os.path.join(FIX, 'mk')
PRESS = os.path.join(FIX, 'press-2026-11-28.xml')
BUILDER = os.path.join(ROOT, 'tools', 'build_calendar.py')
MANUAL = os.path.join(ROOT, 'data', 'calendar', 'manual.json')
OUTS = ('data/calendar.json', 'data/calendar/auto.json', 'calendar.ics')
TMP = tempfile.mkdtemp(prefix='cal-test-')
STATE = {}


# ---------- outils ----------
def jload(p):
    with open(p, encoding='utf8') as f:
        return json.load(f)


def jsave(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf8', newline='\n') as f:
        json.dump(obj, f, ensure_ascii=False)


def make_root(name, manual=None):
    """racine de dépôt de test : sets.json et cm-map.json des copies de test, manual.json du dépôt (ou donné)"""
    r = os.path.join(TMP, name)
    shutil.rmtree(r, ignore_errors=True)
    os.makedirs(os.path.join(r, 'data', 'calendar'))
    os.makedirs(os.path.join(r, 'data', 'market'))
    shutil.copy(os.path.join(FIX, 'sets.json'), os.path.join(r, 'data', 'sets.json'))
    shutil.copy(os.path.join(FIX, 'cm-map.json'), os.path.join(r, 'data', 'market', 'cm-map.json'))
    if manual is None:
        # les entrées du dépôt qui cachent une entrée détectée (« hidden ») sont des choix éditoriaux : les copies de
        # test vérifient les détecteurs eux-mêmes, donc elles ne les reprennent pas
        m = jload(MANUAL)
        m['entries'] = [e for e in m['entries'] if not e.get('hidden')]
        jsave(os.path.join(r, 'data', 'calendar', 'manual.json'), m)
    else:
        jsave(os.path.join(r, 'data', 'calendar', 'manual.json'), manual)
    return r


def make_mk(name, edit=None):
    """copie du cache Cardmarket de test, modifiée par edit(catalogue, guide)"""
    d = os.path.join(TMP, name, 'cm')
    shutil.rmtree(os.path.dirname(d), ignore_errors=True)
    os.makedirs(d)
    ns = jload(os.path.join(FIXMK, 'cm', 'products_nonsingles_6.json'))
    pg = jload(os.path.join(FIXMK, 'cm', 'price_guide_6.json'))
    if edit:
        edit(ns, pg)
    jsave(os.path.join(d, 'products_nonsingles_6.json'), ns)
    jsave(os.path.join(d, 'price_guide_6.json'), pg)
    return os.path.dirname(d)


def run(root, mk=FIXMK, today='2026-11-28', rss=PRESS, extra=()):
    cmd = [sys.executable, '-P', BUILDER, '--root', root, '--mk-cache', mk, '--offline', '--min-rows', '0',
           '--today', today] + (['--rss-file', rss] if rss else ['--no-rss']) + list(extra)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    return p.returncode, p.stdout + p.stderr


def snapshot(root):
    out = {}
    for rel in OUTS:
        p = os.path.join(root, rel)
        out[rel] = open(p, 'rb').read() if os.path.exists(p) else None
    return out


def cal_of(root):
    return jload(os.path.join(root, 'data', 'calendar.json'))


def auto_of(root):
    return jload(os.path.join(root, 'data', 'calendar', 'auto.json'))


def ent(cal, i):
    return next((e for e in cal['entries'] if e['id'] == i), None)


def product(pid, name, exp, cat, added):
    return {'idProduct': pid, 'name': name, 'idCategory': cat, 'categoryName': '', 'idExpansion': exp, 'idMetacard': 0,
            'dateAdded': f'{added} 00:00:00'}


def guide_row(pid, low=None, trend=None):
    return {'idProduct': pid, 'idCategory': 0, 'avg': None, 'low': low, 'trend': trend, 'avg1': None, 'avg7': None,
            'avg30': None}


# ---------- 1. dates ----------
def t_dates():
    from datetime import date
    P = cal_dates.parse
    cases = [
        ('6 février 2027', ('2027-02-06', 'day', None)), ('samedi 6 février 2027', ('2027-02-06', 'day', None)),
        ('le 1er mars 2027', ('2027-03-01', 'day', None)), ('6 févr. 2027', ('2027-02-06', 'day', None)),
        ('06/02/2027', ('2027-02-06', 'day', None)), ('à partir du samedi 6 février 2027 dans les magasins', ('2027-02-06', 'day', None)),
        ('printemps 2027', ('2027-Q2', 'quarter', 'printemps 2027')), ('été 2027', ('2027-Q3', 'quarter', 'été 2027')),
        ('automne 2026', ('2026-Q4', 'quarter', 'automne 2026')), ('hiver 2027', ('2027-Q1', 'quarter', 'hiver 2027')),
        ('début 2027', ('2027-Q1', 'quarter', 'début 2027')), ('fin 2027', ('2027-Q4', 'quarter', 'fin 2027')),
        ('mi-2027', ('2027-Q2', 'quarter', 'mi-2027')), ('février 2027', ('2027-02', 'month', None)),
        ('fin janvier 2027', ('2027-01', 'month', 'fin janvier 2027')), ('début février 2027', ('2027-02', 'month', 'début février 2027')),
        ('courant mars 2027', ('2027-03', 'month', 'courant mars 2027')), ('2ᵉ trimestre 2027', ('2027-Q2', 'quarter', None)),
        ('1er trimestre 2027', ('2027-Q1', 'quarter', None)), ('deuxième trimestre 2027', ('2027-Q2', 'quarter', None)),
        ('T3 2027', ('2027-Q3', 'quarter', None)), ('2d semestre 2027', ('2027-Q3', 'quarter', '2d semestre 2027')),
        ('2027', ('2027', 'year', None)), ('courant 2027', ('2027', 'year', None)),
    ]
    for text, (v, p, lab) in cases:
        d = P(text)
        eq((d or {}).get('value'), v, f'« {text} » : valeur')
        eq(d['precision'], p, f'« {text} » : précision')
        eq(d['label'], lab, f'« {text} » : libellé')
        check(cal_dates.valid(d), f'« {text} » : date invalide', d)
    eq(P('dès le 6 novembre', date(2026, 8, 20))['value'], '2026-11-06', 'année déduite du communiqué')
    eq(P('le 10 janvier', date(2026, 11, 28))['value'], '2027-01-10', 'année suivante déduite')
    eq(P('date à venir'), None, 'date à venir')
    eq(cal_dates.parse_or_none('date à venir')['precision'], 'none', 'date à venir -> none')
    eq(P(''), None, 'texte vide')
    eq(cal_dates.bounds({'value': '2027-Q2', 'precision': 'quarter', 'label': 'printemps 2027'})[0].isoformat(), '2027-04-01', 'début du trimestre')
    eq(cal_dates.bounds({'value': '2027-02', 'precision': 'month', 'label': None})[1].isoformat(), '2027-02-28', 'fin du mois')
    keys = sorted([{'value': None, 'precision': 'none', 'label': None}, {'value': '2027', 'precision': 'year', 'label': None},
                   {'value': '2027-02-06', 'precision': 'day', 'label': None}, {'value': '2027-02', 'precision': 'month', 'label': None},
                   {'value': '2026-Q4', 'precision': 'quarter', 'label': None}], key=cal_dates.sort_key)
    eq([k['value'] for k in keys], ['2026-Q4', '2027', '2027-02', '2027-02-06', None], 'tri : premier jour possible, inconnue en dernier')
    check(not cal_dates.valid({'value': '2027-02-30', 'precision': 'day', 'label': None}), '30 février refusé')
    return f'{len(cases)} formulations'


# ---------- 2. RSS ----------
def t_rss():
    from datetime import date
    items = cal_rss.parse(open(PRESS, 'rb').read())
    eq(len(items), 20, 'communiqués dans la copie')
    rel = [i for i in items if cal_rss.relevant(i)]
    titles = ' | '.join(i['title'] for i in rel)
    check(all('Pocket' not in i['title'] + i['text'] for i in rel), 'JCC Pokémon Pocket écarté', titles)
    check(not any('Pokopia' in i['title'] for i in rel), 'Pokopia écarté')
    me07 = next(i for i in items if 'Poings' in i['text'])
    eq(me07['day'], date(2026, 11, 19), 'pubDate en « Z »')
    eq(cal_rss.product_name(me07), 'Méga-Évolution – Poings Fluides', 'nom du produit')
    eq(cal_rss.classify(me07, date(2026, 11, 28)), ('soon', {'value': '2027-02-06', 'precision': 'day', 'label': None}), 'annonce et date de sortie (pas la date de tête)')
    me06 = next(i for i in items if 'disponible aujourd' in i['title'] and 'Règne Delta' in i['title'])
    eq(cal_rss.classify(me06, date(2026, 11, 28))[0], 'now', 'sortie le jour du communiqué')
    eq(cal_rss.product_name(me06), 'Méga-Évolution – Règne Delta', 'tiret insécable U+2011 lu')
    try:
        cal_rss.parse(b'<html>pas un fil</html>')
        check(False, 'fil illisible accepté')
    except cal_rss.FeedError:
        pass
    return f'{len(rel)} communiqués JCC sur {len(items)}'


# ---------- 3. premier passage ----------
def t_build():
    root = make_root('base')
    code, out = run(root)
    eq(code, 0, f'code de sortie ({out[-400:]})')
    snap = snapshot(root)
    check(all(snap.values()), 'les trois fichiers sont écrits', {k: bool(v) for k, v in snap.items()})
    c = cal_of(root)
    eq(c['v'], 1, 'version')
    check(re.match(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$', c['built']), 'built ISO', c['built'])
    ids = [e['id'] for e in c['entries']]
    for i in ('me06', 'me07', 'me07-etb', 'me07-avant-premieres', 'fnac-30e', 'mega-rayquaza-tournoi-premium', 'mcdo-30-ans'):
        check(i in ids, f'entrée {i}')
    e = ent(c, 'me07-etb')
    eq(e['status'], 'precommande', 'ETB Poings Fluides en précommande (offre du 26/11)')
    eq(e['precommandeCardmarket'], '2026-11-26', 'date de la première offre')
    eq(e['date'], {'value': '2027-02-06', 'precision': 'day', 'label': None}, 'date héritée de l’extension')
    eq(e['cm'], {'low': 89.99, 'd': '2026-11-26'}, 'offre du jour')
    check(e['sources'] and e['sources'][0]['kind'] == 'officiel', 'sources héritées de l’extension')
    eq(ent(c, 'me07')['status'], 'precommande', 'extension en précommande')
    eq(ent(c, 'me06')['status'], 'sorti', 'Règne Delta sortie')
    eq(ent(c, 'me06')['links']['tcgdexSet'], 'me06', 'lien TCGdex')
    eq(ent(c, 'mcdo-30-ans')['confidence'], 'rumeur', 'McDonald’s en rumeur')
    eq(ent(c, 'fnac-30e-mewtwo')['precommandeCardmarket'], None, 'vente spéciale : jamais de précommande')
    eq(ent(c, 'fnac-30e-mewtwo')['status'], 'annonce', 'vente spéciale à venir')
    mk = [e for e in c['entries'] if e['confidence'] == 'marketplace']
    names = sorted(e['id'] for e in mk)
    eq(names, ['cm-6231-wonderful-waters', 'cm-923874'], 'entrées « vu sur Cardmarket » du premier passage')
    ww = ent(c, 'cm-6231-wonderful-waters')
    eq(len(ww['links']['cardmarket']), 5, 'les 5 Mini Tins Wonderful Waters regroupées')
    eq(ww['date']['precision'], 'none', 'date pas encore connue')
    eq(ww['auto'], True, 'entrée détectée')
    eq(ent(c, 'me07')['auto'], False, 'entrée manuelle')
    blob = json.dumps(c, ensure_ascii=False)
    for bad in ('Aura Storm', 'Valentine', 'Special Deck Set', 'Aura Seeker', 'Costco', 'Legendary Treasures', 'CSV', 'Pokémon Center Elite'):
        check(bad not in blob, f'« {bad} » écarté (gamme asiatique, américaine ou série sortie)')
    # ordre : premier jour possible, la date inconnue en dernier
    keys = [cal_dates.sort_key(e['date']) for e in c['entries']]
    eq(keys, sorted(keys), 'entrées triées par date')
    check(c['entries'][-1]['date']['precision'] == 'none', 'date inconnue en dernier')
    # évènements du premier passage
    ev = c['events']
    eq([x['seq'] for x in ev], list(range(1, len(ev) + 1)), 'numéros 1…n')
    kinds = {(x['id'], x['kind']) for x in ev}
    check(('me07', 'annonce') in kinds and ('me07-etb', 'precommande') in kinds, 'annonce et précommandes', ev)
    check(not any(x['kind'] in ('date', 'sortie') for x in ev), 'ni date ni sortie au premier passage', ev)
    check(not any(x['id'] == 'me06' for x in ev), 'pas d’annonce pour une sortie déjà passée')
    eq(next(x for x in ev if x['id'] == 'me07')['at'], '2026-11-19', 'annonce datée de sa première source')
    a = auto_of(root)
    eq(a['baseline'], '2026-11-28', 'jour de référence')
    eq(len(a['cm']['products']), 70, 'catalogue noté comme vu')
    check(a['rss']['seen'] and len(a['rss']['seen']) == 20, 'communiqués notés comme vus')
    eq(a['rss']['now'].get('me06'), '2026-11-06', 'communiqué de sortie de Règne Delta relié à me06')
    STATE['base'] = root
    STATE['cal'] = c
    return f"{len(c['entries'])} entrées, {len(ev)} évènements"


# ---------- 4. pas d'inondation ----------
def t_baseline():
    c = STATE['cal']
    auto = [e for e in c['entries'] if e['auto']]
    check(len(auto) <= 5, 'premier passage : peu d’entrées détectées', [e['id'] for e in auto])
    real = os.path.join(ROOT, '.cache', 'mk', 'cm', 'products_nonsingles_6.json')
    if not os.path.exists(real):
        return f'{len(auto)} entrées détectées (copies de test ; vrai cache absent)'
    root = make_root('real')
    shutil.copy(os.path.join(ROOT, 'data', 'sets.json'), os.path.join(root, 'data', 'sets.json'))
    shutil.copy(os.path.join(ROOT, 'data', 'market', 'cm-map.json'), os.path.join(root, 'data', 'market', 'cm-map.json'))
    code, out = run(root, mk=os.path.join(ROOT, '.cache', 'mk'), extra=('--min-rows', '4000'))
    eq(code, 0, f'vrai cache ({out[-300:]})')
    rc = cal_of(root)
    ra = auto_of(root)
    auto_real = [e['id'] for e in rc['entries'] if e['auto']]
    check(len(auto_real) <= 10, 'vrai catalogue : pas d’inondation', auto_real)
    check(len(ra['cm']['products']) > 4000, 'tout le vrai catalogue est noté comme vu', len(ra['cm']['products']))
    return f"copies : {len(auto)} ; vrai catalogue ({len(ra['cm']['products'])} produits) : {len(auto_real)} entrées détectées {auto_real}"


# ---------- 5. idempotence ----------
def t_idempotent():
    root = STATE['base']
    before = snapshot(root)
    code, out = run(root)
    eq(code, 0, 'second passage')
    after = snapshot(root)
    for k in OUTS:
        check(before[k] == after[k], f'{k} inchangé au second passage')
    check('0 nouveaux évènements' in out, 'aucun évènement', out[-300:])
    return 'aucun fichier réécrit'


# ---------- 6. passages suivants ----------
def t_next_days():
    root = make_root('days')
    eq(run(root)[0], 0, 'premier passage')
    seq0 = auto_of(root)['seq']

    def day2(ns, pg):
        ns['createdAt'] = '2026-11-29T16:53:12+0100'
        pg['createdAt'] = '2026-11-29T09:08:54+0100'
        ns['products'] += [
            product(990001, 'Flowing Fists Mini Tin: Hitmonchan', 6974, 1014, '2026-11-29'),       # extension suivie
            product(990010, 'Thunder Burst Elite Trainer Box', 6999, 1016, '2026-11-29'),          # nouvelle extension internationale
            product(990011, 'Thunder Burst Booster Box', 6999, 53, '2026-11-29'),
            product(990020, 'Storm Crown Booster Box', 7001, 53, '2026-11-29'),                     # langue inconnue : écartée
            product(990021, 'Storm Crown 10 Pack Plus Bundle', 7001, 1015, '2026-11-29'),           # asiatique
            product(990030, 'Pokémon TCG Valentine’s Box 2028', 6999, 1015, '2026-11-29'),         # américain
        ]
        for r in pg['priceGuides']:
            if r['idProduct'] == 924646:
                r['low'] = 39.99                                                                   # première offre du bundle
        pg['priceGuides'].append(guide_row(990011, low=230.0))
    mk = make_mk('mk-day2', day2)
    code, out = run(root, mk=mk, today='2026-11-29')
    eq(code, 0, f'deuxième jour ({out[-300:]})')
    c, a = cal_of(root), auto_of(root)
    tin = ent(c, 'cm-990001')
    check(tin and tin['parent'] == 'me07' and tin['confidence'] == 'marketplace', 'produit de Poings Fluides rattaché à me07', tin)
    eq(tin['date']['value'], '2027-02-06', 'date de l’extension')
    check('Poings Fluides' in tin['name']['fr'], 'nom français avec l’extension', tin['name'])
    new = ent(c, 'cm-e6999')
    check(new and new['type'] == 'set' and new['name']['en'] == 'Thunder Burst', 'nouvelle extension internationale', new)
    check(ent(c, 'cm-990010') and ent(c, 'cm-990010')['parent'] == 'cm-e6999', 'ses produits rattachés')
    check(ent(c, 'cm-990011')['status'] == 'precommande', 'première offre : précommande')
    check(not ent(c, 'cm-e7001') and not ent(c, 'cm-990030'), 'gammes inconnues, asiatiques et américaines écartées')
    eq(ent(c, 'me07-bundle')['precommandeCardmarket'], '2026-11-29', 'précommande du bundle')
    new_ev = [x for x in a['events'] if x['seq'] > seq0]
    kinds = sorted((x['kind'], x['id']) for x in new_ev)
    eq(kinds, [('annonce', 'cm-e6999'), ('precommande', 'cm-990011'), ('precommande', 'me07-bundle')], 'évènements du deuxième jour')
    eq([x['seq'] for x in new_ev], list(range(seq0 + 1, seq0 + 1 + len(new_ev))), 'numéros qui se suivent')
    check(all(x['at'] == '2026-11-29' for x in new_ev), 'datés du passage')

    # troisième jour : date de Poings Fluides changée à la main, la série arrive dans data/sets.json
    m = jload(os.path.join(root, 'data', 'calendar', 'manual.json'))
    for e in m['entries']:
        if e['id'] == 'me07':
            e['date'] = 'samedi 13 février 2027'
    jsave(os.path.join(root, 'data', 'calendar', 'manual.json'), m)
    seq1 = a['seq']
    code, out = run(root, mk=mk, today='2026-11-30')
    eq(code, 0, 'troisième jour')
    c, a = cal_of(root), auto_of(root)
    eq(ent(c, 'me07')['date']['value'], '2027-02-13', 'date écrite en français dans manual.json')
    eq(ent(c, 'me07-etb')['date']['value'], '2027-02-13', 'les produits suivent')
    ev3 = [x for x in a['events'] if x['seq'] > seq1]
    eq([(x['kind'], x['id']) for x in ev3], [('date', 'me07')], 'un seul évènement « date » (les produits sans date propre suivent)')
    eq(ent(c, 'me07')['updated'], '2026-11-30', 'updated suit le changement')
    eq(ent(c, 'fnac-30e')['updated'], '2026-11-28', 'updated inchangé ailleurs')
    sets = jload(os.path.join(root, 'data', 'sets.json'))
    sets['sets'].insert(0, {'id': 'me07', 'name': 'Poings Fluides', 'bloc': 'me', 'date': '2027-02-13'})
    # l'extension détectée (Cardmarket 6999) est publiée : cm-map la relie à la série tb1, data/sets.json la liste
    sets['sets'].insert(0, {'id': 'tb1', 'name': 'Tonnerre', 'bloc': 'me', 'date': '2027-02-12'})
    jsave(os.path.join(root, 'data', 'sets.json'), sets)
    cmap = jload(os.path.join(root, 'data', 'market', 'cm-map.json'))
    cmap.setdefault('exps', {})['6999'] = 'tb1'
    jsave(os.path.join(root, 'data', 'market', 'cm-map.json'), cmap)
    seq2 = a['seq']
    code, out = run(root, mk=mk, today='2027-02-13')
    c, a = cal_of(root), auto_of(root)
    tb = ent(c, 'cm-e6999')
    eq((tb['status'], tb['links']['tcgdexSet'], tb['date']['value']), ('sorti', 'tb1', '2027-02-12'),
       'extension détectée reliée par cm-map : sortie, lien TCGdex et date de data/sets.json')
    eq(ent(c, 'cm-990010')['status'], 'sorti', 'ses produits aussi (extension détectée)')
    eq(ent(c, 'me07')['status'], 'sorti', 'série dans data/sets.json : sortie')
    eq(ent(c, 'me07')['links']['tcgdexSet'], 'me07', 'lien TCGdex posé')
    eq(ent(c, 'me07-etb')['status'], 'sorti', 'ses produits aussi')
    ev4 = [(x['kind'], x['id']) for x in a['events'] if x['seq'] > seq2]
    check(('sortie', 'me07') in ev4, 'évènement « sortie »', ev4)
    check(('sortie', 'me07-etb') not in ev4, 'pas d’évènement par produit sorti le même jour', ev4)
    check(('sortie', 'fnac-30e') in ev4 and ('sortie', 'mega-rayquaza-tournoi-premium') not in ev4, 'date passée : sortie (officiel ou revendeur, jour connu)', ev4)
    check(('sortie', 'mcdo-30-ans') not in ev4, 'rumeur : jamais « sortie » à la date', ev4)
    seqs = [x['seq'] for x in a['events']]
    eq(seqs, sorted(set(seqs)), 'numéros strictement croissants')
    return f"{len(a['events'])} évènements, numéros 1…{a['seq']}"


# ---------- 7. manual.json l'emporte ----------
def t_manual_wins():
    m = jload(MANUAL)
    m['entries'] = [e for e in m['entries'] if not e.get('hidden')]   # comme make_root : sans les choix éditoriaux
    m['entries'].append({'id': 'cm-923874', 'name': {'fr': 'Coffret Journée Pokémon 2027'}, 'region': 'fr',
                         'date': 'fin janvier 2027', 'status': 'annonce', 'confidence': 'rumeur',
                         'sources': [{'url': 'https://www.gamewave.fr/pokemon-tcg/pokemon-tcg-le-premier-coffret-de-2027-se-devoile/', 'kind': 'presse', 'seen': '2026-11-20'}]})
    m['entries'].append({'id': 'cm-6231-wonderful-waters', 'hidden': True})
    for e in m['entries']:
        if e['id'] == 'me07-etb':
            e['status'] = 'annonce'                                  # statut forcé à la main
            e['precommandeCardmarket'] = None
    root = make_root('manual', m)
    code, out = run(root)
    eq(code, 0, f'passage ({out[-300:]})')
    c = cal_of(root)
    e = ent(c, 'cm-923874')
    eq(e['name']['fr'], 'Coffret Journée Pokémon 2027', 'nom manuel')
    eq(e['name']['en'], 'Pokémon Day 2027 Collection', 'nom anglais détecté gardé')
    eq(e['date'], {'value': '2027-01', 'precision': 'month', 'label': 'fin janvier 2027'}, 'date manuelle')
    eq(e['confidence'], 'rumeur', 'fiabilité manuelle')
    eq(e['region'], 'fr', 'région manuelle')
    eq(e['sources'][0]['kind'], 'presse', 'sources manuelles en tête')
    check(any(s['kind'] == 'marketplace' for s in e['sources']), 'source Cardmarket détectée gardée')
    eq(e['links']['cardmarket'], [923874], 'liens détectés gardés')
    eq(e['auto'], False, 'complétée à la main')
    check(not ent(c, 'cm-6231-wonderful-waters'), 'entrée détectée cachée')
    check('cm-6231-wonderful-waters' in {x['id'] for x in auto_of(root)['entries']}, 'mais gardée dans auto.json')
    etb = ent(c, 'me07-etb')
    eq((etb['status'], etb['precommandeCardmarket']), ('annonce', None), 'statut et précommande forcés à la main')
    # jamais supprimée : sans ses produits Cardmarket, sans communiqué, avec un auto.json qui ne la connaît pas
    def gone(ns, pg):
        ns['products'] = [p for p in ns['products'] if p['idExpansion'] != 6974]
        pg['priceGuides'] = [r for r in pg['priceGuides'] if r['idProduct'] < 924000]
    mk = make_mk('mk-gone', gone)
    code, out = run(root, mk=mk, rss=None, today='2026-12-01')
    eq(code, 0, 'passage sans Poings Fluides chez Cardmarket')
    c = cal_of(root)
    for i in ('me07', 'me07-etb', 'me07-avant-premieres', 'mcdo-30-ans'):
        check(ent(c, i), f'{i} toujours là')
    root2 = make_root('manual2', m)
    jsave(os.path.join(root2, 'data', 'calendar', 'auto.json'), {'v': 1, 'seq': 0, 'entries': [], 'events': []})
    eq(run(root2, rss=None)[0], 0, 'auto.json vide')
    check(ent(cal_of(root2), 'me07'), 'entrée manuelle présente avec un auto.json vide')
    # manual.json invalide : message précis, code 2
    bad = jload(MANUAL)
    bad['entries'][0]['status'] = 'bientot'
    root3 = make_root('manual3', bad)
    code, out = run(root3)
    eq(code, 2, 'statut inconnu refusé')
    check('status parmi' in out and 'me06' in out, 'message précis', out[-300:])
    return 'champs manuels prioritaires, entrées manuelles jamais supprimées'


# ---------- 8. 200 évènements ----------
def t_events_cap():
    root = make_root('cap')
    eq(run(root)[0], 0, 'premier passage')
    a = auto_of(root)
    base = a['events']
    extra = [{'seq': a['seq'] + i + 1, 'at': '2026-11-28', 'id': 'me07', 'kind': 'date'} for i in range(250)]
    a['events'] = base + extra
    a['seq'] += 250
    jsave(os.path.join(root, 'data', 'calendar', 'auto.json'), a)
    eq(run(root)[0], 0, 'passage avec 261 évènements')
    c, a2 = cal_of(root), auto_of(root)
    eq(len(c['events']), 200, '200 évènements dans calendar.json')
    eq(c['events'][-1]['seq'], a['seq'], 'les derniers')
    eq(len(a2['events']), len(a['events']), 'tous gardés dans auto.json')
    return f"{len(a2['events'])} dans auto.json, 200 publiés"


# ---------- 9. source cassée ----------
def t_broken():
    root = make_root('broken')
    eq(run(root)[0], 0, 'premier passage')
    before = snapshot(root)
    cases = []

    def trunc(ns, pg):
        ns['products'] = ns['products'][:3]
    mk = make_mk('mk-trunc', trunc)
    cases.append(('catalogue tronqué', lambda: run(root, mk=mk, extra=('--min-rows', '20'))))
    mk2 = os.path.join(TMP, 'mk-junk')
    os.makedirs(os.path.join(mk2, 'cm'), exist_ok=True)
    open(os.path.join(mk2, 'cm', 'products_nonsingles_6.json'), 'w').write('{"version": 1, "createdAt": "2026-11-27T')
    shutil.copy(os.path.join(FIXMK, 'cm', 'price_guide_6.json'), os.path.join(mk2, 'cm', 'price_guide_6.json'))
    cases.append(('catalogue illisible', lambda: run(root, mk=mk2)))
    cases.append(('cache absent', lambda: run(root, mk=os.path.join(TMP, 'nulle-part'))))
    for what, fn in cases:
        code, out = fn()
        eq(code, 2, f'{what} : code 2 ({out[-200:]})')
        check('Rien n' in out, f'{what} : « Rien n’est modifié »')
        eq(snapshot(root), before, f'{what} : fichiers précédents gardés')
    ap = os.path.join(root, 'data', 'calendar', 'auto.json')
    good = open(ap, 'rb').read()
    open(ap, 'wb').write(good[: len(good) // 2])
    code, out = run(root)
    eq(code, 2, 'auto.json illisible : code 2')
    eq(open(ap, 'rb').read(), good[: len(good) // 2], 'auto.json illisible gardé tel quel')
    eq(snapshot(root)['data/calendar.json'], before['data/calendar.json'], 'calendar.json gardé')
    open(ap, 'wb').write(good)
    # fil RSS illisible : pas une source cassée (sauté, le reste est construit)
    junk = os.path.join(TMP, 'junk.xml')
    open(junk, 'w').write('<html>maintenance</html>')
    code, out = run(root, rss=junk)
    eq(code, 0, 'fil illisible : code 0')
    check('fil RSS' in out, 'avertissement', out[-200:])
    return f'{len(cases) + 1} sources cassées refusées, fil RSS illisible sauté'


# ---------- 10. l'historique ne rétrécit jamais ----------
def t_never_shrinks():
    root = make_root('shrink')
    eq(run(root)[0], 0, 'premier passage')
    a1 = auto_of(root)

    def fewer(ns, pg):
        ns['products'] = ns['products'][10:]
    eq(run(root, mk=make_mk('mk-fewer', fewer), rss=None, today='2026-11-29')[0], 0, 'catalogue plus court, sans fil')
    a2 = auto_of(root)
    for k in (('cm', 'products'), ('cm', 'expansions'), ('cm', 'low'), ('rss', 'seen'), ('events',), ('entries',), ('prev',)):
        x1, x2 = a1, a2
        for kk in k:
            x1, x2 = x1[kk], x2[kk]
        check(len(x2) >= len(x1), f"{'.'.join(k)} ne rétrécit pas ({len(x1)} -> {len(x2)})")
    check(set(a1['cm']['products']) <= set(a2['cm']['products']), 'aucun produit vu n’est oublié')
    try:
        cal_build_check = __import__('build_calendar').check_never_shrinks
        cal_build_check(a2, {**a2, 'events': a2['events'][:-1]})
        check(False, 'garde-fou : historique raccourci accepté')
    except RuntimeError:
        pass
    return 'produits, extensions, offres, communiqués, évènements gardés'


# ---------- 11. calendar.ics ----------
def unfold(text):
    return text.replace('\r\n ', '')


def t_ics():
    root = STATE['base']
    raw = open(os.path.join(root, 'calendar.ics'), 'rb').read()
    check(raw.endswith(b'\r\n'), 'fin CRLF')
    check(b'\n' not in raw.replace(b'\r\n', b''), 'aucun LF seul')
    lines = raw.decode('utf8').split('\r\n')[:-1]
    for ln in lines:
        check(len(ln.encode('utf8')) <= 75, 'ligne de 75 octets au plus', ln)
    text = unfold(raw.decode('utf8'))
    L = text.split('\r\n')[:-1]
    eq(L[0], 'BEGIN:VCALENDAR', 'début')
    eq(L[-1], 'END:VCALENDAR', 'fin')
    check('X-WR-CALNAME:Cardex – sorties' in L, 'nom du calendrier')
    eq(L.count('BEGIN:VEVENT'), L.count('END:VEVENT'), 'évènements fermés')
    uids = [x[4:] for x in L if x.startswith('UID:')]
    eq(len(uids), len(set(uids)), 'UID uniques')
    check(all(u.endswith('@cardex') for u in uids), 'UID <id>@cardex', uids)
    check('me07@cardex' in uids and 'me07-avant-premieres@cardex' in uids and 'me06@cardex' in uids, 'sorties datées au jour', uids)
    check('me07-etb@cardex' not in uids, 'produit sorti le même jour : dans la description de l’extension')
    check('mega-rayquaza-tournoi-premium@cardex' not in uids and 'cm-923874@cardex' not in uids, 'pas de date au jour : pas d’évènement')
    starts = [x for x in L if x.startswith('DTSTART')]
    check(all(re.match(r'^DTSTART;VALUE=DATE:\d{8}$', x) for x in starts), 'DTSTART;VALUE=DATE', starts)
    check('DTSTART;VALUE=DATE:20270206' in L and 'DTEND;VALUE=DATE:20270207' in L, 'Poings Fluides le 6 février (fin le 7)')
    check(all(re.match(r'^DTSTAMP:\d{8}T\d{6}Z$', x) for x in L if x.startswith('DTSTAMP')), 'DTSTAMP UTC')
    check(any(x.startswith('SUMMARY:Méga-Évolution – Poings Fluides') for x in L), 'SUMMARY en français')
    desc = next(x for x in L if x.startswith('DESCRIPTION:Statut : en précommande'))
    check('\\,' in desc and '\\n' in desc and 'Source : https://pokemon.gamespress.com' in desc, 'DESCRIPTION échappée, avec la première source', desc[:200])
    # le pliage garde les caractères entiers et se déplie à l'identique
    long = 'DESCRIPTION:' + 'é' * 100 + '30ᵉ' * 20
    f = cal_ics.fold(long)
    eq(f.replace('\r\n ', ''), long, 'pliage réversible')
    check(all(len(x.encode('utf8')) <= 75 for x in f.split('\r\n')), 'pliage UTF-8 à 75 octets')
    eq(cal_ics.escape('a,b;c\\d\ne'), 'a\\,b\\;c\\\\d\\ne', 'échappement TEXT')
    # 60 jours : une sortie plus ancienne n'y est plus
    from datetime import date
    old = cal_ics.calendar_text([{'id': 'vieux', 'name': {'fr': 'Vieux'}, 'date': {'value': '2026-08-01', 'precision': 'day', 'label': None},
                                  'status': 'sorti', 'confidence': 'officiel', 'sources': []}], date(2026, 11, 28))
    check('UID:vieux@cardex' not in old, 'sortie de plus de 60 jours retirée')
    return f'{len(uids)} évènements, {len(lines)} lignes'


# ---------- 12. manual.json du dépôt ----------
def t_seed():
    m = jload(MANUAL)
    entries, ignore = cal_build.validate_manual(m)
    tops = [e for e in entries.values() if not e.get('parent') and not e.get('hidden')]   # une entrée qui cache seulement n'a pas de source
    check(all(e.get('sources') for e in tops), 'une source au moins par entrée de tête')
    check(all(s['url'].startswith('https://') for e in entries.values() for s in e.get('sources', [])), 'sources https')
    eq(entries['mcdo-30-ans']['confidence'], 'rumeur', 'McDonald’s en rumeur (une fuite, pas d’annonce)')
    eq(entries['me06']['status'], 'sorti', 'Règne Delta sortie')
    eq(entries['me07']['date']['value'], '2027-02-06', 'Poings Fluides le 6 février 2027')
    eq(entries['me07-avant-premieres']['date']['value'], '2027-01-23', 'avant-premières le 23 janvier')
    eq(entries['fnac-30e']['date']['value'], '2026-12-09', 'Fnac le 9 décembre')
    eq(entries['mega-rayquaza-tournoi-premium']['date']['label'], 'printemps 2027', 'Méga-Rayquaza au printemps 2027')
    blob = json.dumps(m, ensure_ascii=False).lower()
    for us in ('valentine', 'costco', 'mega×mega', 'parade'):
        check(us not in blob, f'« {us} » (États-Unis ou Japon seulement) absent')
    for e in entries.values():
        if (e.get('msrp') or {}).get('eur'):
            check(e['msrp'].get('src', {}).get('url', '').startswith('https://'), f"{e['id']} : prix public avec sa source")
    return f'{len(tops)} entrées de tête, {len(entries)} en tout'


# ---------- 13. API JS ----------
JS_PAGE = HARNESS
NOW = '2026-11-28T12:00:00'


def browser_tests(runner):
    from playwright.sync_api import sync_playwright
    root = STATE.get('base')
    if not root:
        runner.run('API JS', lambda: (_ for _ in ()).throw(Skip('calendar.json de test absent')))
        return
    overlay = os.path.join(TMP, 'overlay')
    os.makedirs(overlay, exist_ok=True)
    shutil.copy(os.path.join(root, 'data', 'calendar.json'), os.path.join(overlay, 'calendar.json'))
    srv = serve(ROOT, PORT, overlays={'data/': overlay}, pages={'__cal.html': JS_PAGE})
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(service_workers='block')
            ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1)'), lambda r: r.abort())
            runner.run('API JS : load, entry, children, byCardmarket, dateLabel', js_basics, ctx, srv)
            runner.run('API JS : unseen, markSeen, follow, refreshBadge', js_seen, ctx, srv)
            runner.run('API JS : icsFor, feedUrls', js_ics, ctx, srv)
            runner.run('API JS : données piégées, fichier absent', js_robust, ctx, srv)
            runner.run('Écrans : Sorties et fiches (390 et 1280 px, clair et sombre)', ui_screens, b, srv)
            b.close()
    finally:
        srv.close()


def page(ctx, srv, ls=None):
    pg = ctx.new_page()
    pg.clock.set_fixed_time(NOW)                     # les données de test datent du 28/11/2026
    pg.errs = []
    console_watch(pg, pg.errs, ['data/manifest.json', 'calendar-absent'])
    pg.goto(srv.url + '__cal.html')
    pg.evaluate('v => { localStorage.clear(); if (v) for (const [k, x] of Object.entries(v)) localStorage.setItem(k, x); }', ls or {})
    pg.evaluate("async () => { [window.K, window.N] = await load('./js/data/calendar.js', './js/core/net.js'); }")
    return pg


def js_basics(ctx, srv):
    pg = page(ctx, srv)
    r = pg.evaluate("""async () => {
      const d = await K.load();
      const lab = (p, v, l = null) => K.dateLabel({ date: { value: v, precision: p, label: l } });
      return {
        n: d.entries.length, ev: d.events.length, built: d.built,
        etb: K.entry('me07-etb')?.name.fr, kids: K.children('me07').map(e => e.id),
        byEtb: K.byCardmarket(924662)?.id, byStr: K.byCardmarket('924662')?.id, byFnac: K.byCardmarket(895575) ?? null,
        byNone: K.byCardmarket(1) ?? null, unknown: K.entry('nope') ?? null,
        labels: [lab('day', '2027-02-06'), lab('month', '2027-02'), lab('quarter', '2027-Q2'), lab('quarter', '2027-Q1'),
                 lab('quarter', '2027-Q2', 'printemps 2027'), lab('year', '2027'), lab('none', null), K.dateLabel({})],
        same: (await K.load()) === (await K.load()),
        past: [K.isPast(K.entry('me06'), '2026-11-28'), K.isPast(K.entry('me07'), '2026-11-28'), K.isPast(K.entry('mcdo-30-ans'), '2026-12-20'), K.isPast(K.entry('mcdo-30-ans'), '2027-01-22')],
      };
    }""")
    eq(r['etb'], 'Coffret Dresseur d’Élite – Poings Fluides', 'entry()')
    eq(r['kids'][:3], ['me07-display', 'me07-demi-display', 'me07-etb'], 'children() dans l’ordre des produits')
    check('me07-avant-premieres' in r['kids'], 'avant-premières parmi les produits')
    eq((r['byEtb'], r['byStr']), ('me07-etb', 'me07-etb'), 'byCardmarket (nombre ou texte)')
    eq(r['byFnac'], None, 'byCardmarket ignore les ventes spéciales (produit déjà en vente)')
    eq((r['byNone'], r['unknown']), (None, None), 'inconnus')
    eq(r['labels'], ['6 févr. 2027', 'février 2027', '2ᵉ trimestre 2027', '1er trimestre 2027', 'printemps 2027', '2027', 'date à venir', 'date à venir'], 'dateLabel')
    eq(r['past'], [True, False, False, True], 'isPast (fin d’une promotion comprise)')
    check(not pg.errs, 'aucune erreur', pg.errs)
    pg.close()
    return f"{r['n']} entrées, {r['ev']} évènements"


def js_seen(ctx, srv):
    pg = page(ctx, srv)
    r = pg.evaluate("""async () => {
      const got = [];
      document.addEventListener('cardex:tab-badge', e => got.push(e.detail));
      const P = (await load('./js/state/prefs.js'))[0];
      const before = K.unseen();                          // chargé ? pas encore : 0
      const on = await K.refreshBadge();
      const today = K.today();
      const d = new Date(); d.setDate(d.getDate() - 30);
      const cut = K.today(d);
      const d0 = K.loaded();
      const expect = d0.events.filter(x => x.at >= cut && x.kind === 'annonce').length;
      const first = K.unseen();
      K.markSeen();
      const afterSeen = K.unseen();
      const seen = P.get('calSeen');
      // évènements des produits de Poings Fluides (précommandes) : comptés seulement si l'extension est suivie
      const annSeq = d0.events.find(x => x.id === 'me07' && x.kind === 'annonce').seq;
      P.set('calSeen', annSeq);
      const notFollowed = K.unseen();
      K.follow('me07', true);
      const followed = K.unseen();
      const f = [K.followed('me07'), K.followed('me07-etb'), P.get('calFollow')];
      K.follow('me07', false);
      const unf = [K.followed('me07'), P.get('calFollow')];
      return { before, on, first, expect, afterSeen, seen, max: Math.max(...d0.events.map(x => x.seq)), notFollowed, followed, f, unf, got, pre: d0.events.filter(x => x.seq > annSeq).map(x => x.kind + ':' + x.id), today };
    }""")
    eq(r['before'], 0, 'unseen() avant load : 0')
    eq(r['first'], r['expect'], 'sans calSeen : les annonces des 30 derniers jours')
    eq(r['on'], r['expect'] > 0, 'refreshBadge() renvoie le point')
    eq((r['afterSeen'], r['seen']), (0, r['max']), 'markSeen() : calSeen = dernier numéro')
    annonces_after = [x for x in r['pre'] if x.startswith('annonce:')]
    check(r['notFollowed'] == len(annonces_after), 'précommandes non suivies : pas comptées', r['notFollowed'], r['pre'])
    check(r['followed'] == len(r['pre']), 'extension suivie : ses précommandes comptent', r['followed'], r['pre'])
    eq(r['f'], [True, False, ['me07']], 'follow / followed (prefs.calFollow)')
    eq(r['unf'], [False, []], 'ne plus suivre')
    badges = [g for g in r['got'] if g.get('key') == 'sorties']
    check(badges and all(g['tab'] == 'buy' and g['srText'] == 'nouvelle sortie annoncée' for g in badges), 'évènement cardex:tab-badge', r['got'])
    check(badges[0]['on'] == (r['expect'] > 0) and any(g['on'] is False for g in badges), 'point allumé puis éteint par markSeen', badges)
    check(not pg.errs, 'aucune erreur', pg.errs)
    pg.close()
    return f"{r['first']} nouveautés sans calSeen, {r['followed']} avec l’extension suivie"


def js_ics(ctx, srv):
    pg = page(ctx, srv)
    r = pg.evaluate("""async () => {
      await K.load();
      const now = new Date(Date.UTC(2026, 10, 28, 12, 0, 0));
      return { me07: K.icsFor(K.entry('me07'), { url: 'http://127.0.0.1/#/sortie/me07', now }), q: K.icsFor(K.entry('mega-rayquaza-tournoi-premium')),
               none: K.icsFor(K.entry('cm-923874')), fnac: K.icsFor(K.entry('fnac-30e'), { now }), feed: K.feedUrls(), FEED: K.FEED,
               fold: K.foldLine('X:' + 'é'.repeat(80)) };
    }""")
    t = r['me07']
    check(t.endswith('\r\n') and '\n' not in t.replace('\r\n', ''), 'CRLF')
    for ln in t.split('\r\n')[:-1]:
        check(len(ln.encode('utf8')) <= 75, 'ligne ≤ 75 octets', ln)
    L = unfold(t).split('\r\n')
    for need in ('BEGIN:VCALENDAR', 'BEGIN:VEVENT', 'UID:me07@cardex', 'DTSTAMP:20261128T120000Z', 'DTSTART;VALUE=DATE:20270206',
                 'DTEND;VALUE=DATE:20270207', 'SUMMARY:Méga-Évolution – Poings Fluides', 'URL:http://127.0.0.1/#/sortie/me07',
                 'STATUS:CONFIRMED', 'END:VEVENT', 'END:VCALENDAR'):
        check(need in L, f'icsFor : {need}', L)
    desc = next(x for x in L if x.startswith('DESCRIPTION:'))
    check('Avant-premières' in desc and 'Produits : ' in desc and '\\,' in desc, 'description', desc)
    eq((r['q'], r['none']), ('', ''), 'sans jour connu : chaîne vide')
    check('DTSTART;VALUE=DATE:20261209' in unfold(r['fnac']), 'vente Fnac le 9 décembre')
    eq(r['FEED'], 'calendar.ics', 'FEED')
    eq(r['feed']['https'], srv.url + 'calendar.ics', 'adresse https du calendrier')
    eq(r['feed']['webcal'], srv.url.replace('http:', 'webcal:') + 'calendar.ics', 'lien webcal://')
    eq(r['feed']['google'], 'https://calendar.google.com/calendar/r?cid=' + __import__('urllib.parse').parse.quote(r['feed']['webcal'], safe="-_.!~*'()"), 'lien Google Agenda (cid encodé)')
    eq(r['fold'].replace('\r\n ', ''), 'X:' + 'é' * 80, 'foldLine réversible')
    pg.close()
    return 'événement du 6 février 2027, abonnement webcal et Google'


def js_robust(ctx, srv):
    pg = page(ctx, srv)
    evil = {'v': 1, 'built': '2026-11-28T00:00:00Z', 'entries': [
        {'id': 'ok', 'name': {'fr': '<img src=x onerror="window.pwned=1">'}, 'type': 'coffret', 'date': {'value': '2027-13-01', 'precision': 'month'},
         'status': 'bientot', 'confidence': '<b>', 'sources': [{'url': 'javascript:alert(1)'}, {'url': 'https://ok.example/a', 'kind': 'x'}],
         'links': {'cardmarket': [1, '2', -3, 4.5]}, 'msrp': {'eur': 'cher'}},
        {'id': 'BAD ID', 'name': {'fr': 'x'}, 'type': 'set'}, {'id': 'x2', 'name': {'fr': 'x'}, 'type': 'virus'},
        {'id': '__proto__', 'name': {'fr': 'x'}, 'type': 'set'}, {'id': 'noname', 'type': 'set', 'name': {}}, None, 42,
        {'id': 'kid', 'parent': 'absent', 'name': {'en': 'Kid'}, 'type': 'booster', 'date': {'value': '2027-02-30', 'precision': 'day'}}],
        'events': [{'seq': 1, 'at': '2026-11-01', 'id': 'ok', 'kind': 'annonce'}, {'seq': '2', 'at': 'x', 'id': 'ok', 'kind': 'hack'}]}
    r = pg.evaluate("""async (evil) => {
      const orig = window.fetch;
      window.fetch = async (u, o) => (String(u).includes('calendar.json') ? new Response(JSON.stringify(evil), { headers: { 'Content-Type': 'application/json' } }) : orig(u, o));
      N._reset(); K._reset();
      const d = await K.load();
      const e = K.entry('ok');
      const out = { ids: d.entries.map(x => x.id), status: e.status, conf: e.confidence, date: e.date, src: e.sources.map(s => s.url),
                    cm: e.links.cardmarket, msrp: e.msrp, kid: K.entry('kid'), ev: d.events.length, proto: Object.prototype.polluted };
      window.fetch = async u => (String(u).includes('calendar.json') ? new Response('nope', { status: 404 }) : orig(u));
      N._reset(); K._reset();
      let err = null;
      try { await K.load(); } catch (x) { err = x.kind; }
      out.err = err;
      out.badge = await K.refreshBadge();
      out.unseen = K.unseen();
      window.fetch = orig;
      return out;
    }""", evil)
    eq(r['ids'], ['ok', 'kid'], 'entrées mal formées écartées (id, type, nom)')
    eq((r['status'], r['conf']), ('annonce', 'rumeur'), 'statut et fiabilité inconnus : valeurs prudentes')
    eq(r['date'], {'value': None, 'precision': 'none', 'label': None}, 'date impossible -> inconnue')
    eq(r['src'], ['https://ok.example/a'], 'seules les sources https')
    eq(r['cm'], [1], 'ids Cardmarket entiers seulement')
    eq(r['msrp'], {'eur': None}, 'prix non numérique écarté')
    check(r['kid']['parent'] is None and r['kid']['date']['precision'] == 'none', 'parent absent et 30 février : neutralisés', r['kid'])
    eq(r['ev'], 1, 'évènements mal formés écartés')
    eq(r['err'], 'notfound', 'fichier absent : NetError notfound')
    eq((r['badge'], r['unseen']), (False, 0), 'refreshBadge() sans fichier : pas d’erreur, pas de point')
    check(not pg.errs, 'aucune erreur', pg.errs)
    pg.close()
    return 'données nettoyées, absence tolérée'


# ---------- 14. écrans ----------
def ui_screens(b, srv):
    sample = open(os.path.join(ROOT, 'tools', 'sample_collection.json'), encoding='utf8').read()
    seen = []
    for w, h, theme in ((390, 844, 'light'), (1280, 800, 'dark')):
        ctx = b.new_context(viewport={'width': w, 'height': h}, service_workers='block', color_scheme=theme)
        ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1)'), lambda r: r.abort())
        ctx.add_init_script(f"try {{ if (!localStorage.getItem('cardex.collection.v1')) localStorage.setItem('cardex.collection.v1', {json.dumps(sample)}); }} catch {{}}")
        pg = ctx.new_page()
        pg.clock.set_fixed_time(NOW)
        errs = []
        console_watch(pg, errs, ['data/manifest.json', 'net::ERR_FAILED', 'Failed to load resource'])
        pg.goto(srv.url + '#/collection/cartes')
        pg.wait_for_function('window.__cardex && window.__cardex.settled')
        pg.evaluate('() => window.__cardex.settled()')
        # point « nouvelle sortie annoncée » posé au démarrage (main.js, au repos), éteint quand Sorties s'ouvre
        pg.wait_for_function("() => window.__cardex.tabBadge('buy', 'sorties')", timeout=8000)
        sr = pg.evaluate("() => document.querySelector('.tabbar [data-tab=\"buy\"] .bdg-sr')?.textContent")
        check('nouvelle sortie annoncée' in (sr or ''), 'texte du point pour les lecteurs d’écran', sr)
        pg.evaluate("h => window.__cardex.open(h)", '#/acheter/sorties')
        pg.wait_for_selector('#v-buy .cal-row')
        pg.wait_for_function("() => !window.__cardex.tabBadge('buy', 'sorties')", timeout=4000)
        m = pg.evaluate("""() => { const v = document.querySelector('#v-buy');
          const rows = [...v.querySelectorAll('.mk-sec[data-sec="sorties"] .cal-row')];
          const first = v.querySelector('.cal-next').getBoundingClientRect().top + scrollY;
          const small = [...v.querySelectorAll('.mk-sec[data-sec="sorties"] a, .mk-sec[data-sec="sorties"] button')].filter(x => { const r = x.getBoundingClientRect(); return r.width && r.height && r.height < 32; }).map(x => x.className);
          return { rows: rows.map(r => r.dataset.entry), labels: rows.map(r => r.getAttribute('aria-label')), first, sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                   next: v.querySelector('.cal-next').textContent, chips: [...v.querySelectorAll('.cal-chips .chip')].map(c => c.textContent.trim()), small }; }""")
        check(m['sw'] <= m['cw'], 'pas de débordement horizontal', m['sw'], m['cw'])
        check(m['first'] <= 260, 'premier contenu à 260 px au plus', m['first'])
        check('Poings Fluides' in m['next'] and '6 févr. 2027' in m['next'], 'prochaine sortie', m['next'])
        eq(m['rows'][:4], ['mcdo-30-ans', 'fnac-30e', 'me07-avant-premieres', 'me07'], 'liste par date (produits de l’extension repliés)')
        check('me07-etb' not in m['rows'], 'ETB sur la fiche de l’extension, pas en ligne à part')
        check(all(l for l in m['labels']), 'nom accessible de chaque ligne')
        check(any('Rumeur' in l for l in m['labels']), 'fiabilité dite quand ce n’est pas officiel')
        eq(len(m['chips']), 5, 'puces Tout, Extensions, Coffrets, Événements, Sorties passées')
        # puce Coffrets : les produits, avec « dès X € (vendeurs Cardmarket) · toutes langues »
        pg.click('.cal-chips [data-type="coffrets"]')
        pg.wait_for_function("() => location.hash.includes('type=coffrets')")
        txt = pg.evaluate("() => document.querySelector('.mk-sec[data-sec=\"sorties\"] .cal-list').textContent")
        check('dès 89,99 € (vendeurs Cardmarket) · toutes langues' in txt.replace(' ', ' ').replace(' ', ' '), 'offre Cardmarket qualifiée', txt[:400])
        pg.click('.cal-chips [data-past]')
        pg.wait_for_function("() => location.hash.includes('passees=1')")
        past = pg.evaluate("() => [...document.querySelectorAll('.mk-sec[data-sec=\"sorties\"] .cal-row')].map(r => r.dataset.entry)")
        check('me06-etb' in past and 'me07-etb' not in past, 'sorties passées', past)
        pg.click('.cal-chips [data-type=""]')
        pg.click('.cal-chips [data-past]')
        # S'abonner
        pg.click('.appbar .acts [data-act="0"]')
        pg.wait_for_selector('dialog.sheet[open] .cal-sub')
        sub = pg.evaluate("() => [...document.querySelectorAll('dialog.sheet[open] .cal-sub .row')].map(r => [r.dataset.sub, r.getAttribute('href'), r.getAttribute('target')])")
        eq([s[0] for s in sub], ['webcal', 'google', 'copy'], 'trois choix d’abonnement')
        eq(sub[0][1], srv.url.replace('http:', 'webcal:') + 'calendar.ics', 'lien webcal')
        check(sub[1][1].startswith('https://calendar.google.com/calendar/r?cid=webcal%3A%2F%2F') and sub[1][2] == '_blank', 'lien Google Agenda', sub[1])
        pg.keyboard.press('Escape')
        pg.wait_for_function("() => !document.querySelector('dialog.sheet[open]')", timeout=3000)
        # fiche de l'extension : produits liés à #/produit seulement s'ils sont dans sealed.json
        pg.evaluate("h => window.__cardex.open(h)", '#/sortie/me07')
        pg.wait_for_selector('#v-release .cal-prow')
        hrefs = pg.evaluate("() => [...document.querySelectorAll('#v-release .cal-prow')].map(a => a.getAttribute('href'))")
        check(all(h.startswith('#/sortie/') for h in hrefs), 'produits pas encore au catalogue : vers leur fiche de sortie', hrefs)
        st = pg.evaluate("() => ({ t: document.title, ics: !!document.querySelector('#v-release [data-ics]:not([disabled])'), follow: document.querySelector('#v-release [data-follow]').getAttribute('aria-pressed'), back: !document.querySelector('.appbar .back').hidden })")
        eq((st['ics'], st['follow'], st['back']), (True, 'false', True), 'agenda, suivre, ←')
        with pg.expect_download() as dl:
            pg.click('#v-release [data-ics]')
        path = dl.value.path()
        body = open(path, 'rb').read().decode('utf8')
        check('UID:me07@cardex' in body and 'DTSTART;VALUE=DATE:20270206' in body, 'fichier .ics téléchargé', body[:200])
        check(dl.value.suggested_filename == 'cardex-me07.ics', 'nom du fichier', dl.value.suggested_filename)
        pg.click('#v-release [data-follow]')
        eq(pg.get_attribute('#v-release [data-follow]', 'aria-pressed'), 'true', 'Suivre')
        eq(pg.evaluate("() => JSON.parse(localStorage.getItem('cardex.prefs.v1')).calFollow"), ['me07'], 'suivi gardé')
        pg.evaluate("h => window.__cardex.open(h)", '#/sortie/me06')
        pg.wait_for_selector('#v-release .cal-prow')
        hrefs6 = pg.evaluate("() => [...document.querySelectorAll('#v-release .cal-prow')].map(a => a.getAttribute('href'))")
        check('#/produit/903955' in hrefs6, 'produit au catalogue : vers sa fiche produit', hrefs6)
        t6 = pg.evaluate("() => document.querySelector('#v-release').textContent").replace(' ', ' ').replace('\xa0', ' ')
        check('prix public indicatif 55,99 €' in t6 and 'prix public 5' not in t6, 'prix donné par une source : « prix public indicatif » (§1.8)', t6[:600])
        pg.evaluate("h => window.__cardex.open(h)", '#/sortie/me07-etb')
        pg.wait_for_selector('#v-release .cal-hero')
        txt = pg.evaluate("() => document.querySelector('#v-release').textContent").replace(' ', ' ').replace(' ', ' ')
        check('Prix public indicatif de Règne Delta : 55,99 €' in txt, 'prix public indicatif du type, nommé par sa base (§1.8)', txt[:600])
        check('Prix public ' not in txt.replace('Prix public indicatif', ''), 'jamais « prix public » sans « indicatif » (§1.8)', txt[:600])
        check('toutes langues et tous états' in txt, 'offre Cardmarket : phrase complète', txt[:600])
        for bad in ('placement', 'rendement', 'bon plan', 'opportunité', 'prix conseillé', 'investis'):
            check(bad not in txt.lower(), f'mot interdit « {bad} »')
        pg.evaluate("h => window.__cardex.open(h)", '#/sortie/rien-du-tout')
        pg.wait_for_selector('#v-release .empty [data-back]')
        eq(pg.title(), 'Sortie introuvable · Cardex', 'id inconnu')
        sw = pg.evaluate('() => document.documentElement.scrollWidth <= document.documentElement.clientWidth')
        check(sw, 'pas de débordement sur les fiches')
        check(not errs, 'aucune erreur de console', errs)
        seen.append(f'{w}px {theme}')
        ctx.close()
    # hors ligne : fiche puis liste indisponibles (« Réessayer »), squelette pendant un chargement lent, puis reprise
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, service_workers='block')
    ctx.route(re.compile(r'^https?://(?!127\.0\.0\.1)'), lambda r: r.abort())
    off = {'on': True, 'slow': False}

    def cal_route(route):
        if off['on']:
            return route.abort('internetdisconnected')
        if off['slow']:
            import time
            time.sleep(1.2)
        return route.continue_()
    ctx.route(re.compile(r'/data/calendar\.json'), cal_route)
    pg = ctx.new_page()
    pg.clock.set_fixed_time(NOW)
    errs = []
    console_watch(pg, errs, ['data/manifest.json', 'net::ERR', 'Failed to load resource'])
    pg.goto(srv.url + '#/sortie/me07')
    pg.wait_for_selector('#v-release .empty [data-again]')
    eq(pg.evaluate("() => document.querySelector('#v-release .empty b').textContent"), 'Fiche indisponible', 'fiche hors ligne')
    pg.evaluate("h => window.__cardex.open(h)", '#/acheter/sorties')
    pg.wait_for_selector('#v-buy .mk-sec[data-sec="sorties"] .empty [data-reload]')
    eq(pg.evaluate("() => document.querySelector('#v-buy .mk-sec[data-sec=\"sorties\"] .empty b').textContent"), 'Calendrier indisponible', 'liste hors ligne')
    off['on'], off['slow'] = False, True
    pg.click('#v-buy .mk-sec[data-sec="sorties"] [data-reload]')
    pg.wait_for_selector('#v-buy .cal-row', timeout=8000)
    check(pg.evaluate("() => !document.querySelector('#v-buy .mk-sec[data-sec=\"sorties\"] .empty')"), 'Réessayer : la liste revient')
    check(not errs, 'aucune erreur de page', errs)
    ctx.close()
    seen.append('hors ligne puis Réessayer')
    return ', '.join(seen)


def main():
    R = Runner('Calendrier des sorties (CAL)')
    try:
        R.run('dates en français', t_dates)
        R.run('fil RSS (copie du 28/11/2026)', t_rss)
        R.run('premier passage hors ligne sur les copies de test', t_build)
        R.run('premier passage : pas d’inondation', t_baseline)
        R.run('second passage identique', t_idempotent)
        R.run('passages suivants : produits, précommandes, dates, sortie, numéros', t_next_days)
        R.run('manual.json l’emporte, entrée manuelle jamais supprimée', t_manual_wins)
        R.run('200 derniers évènements publiés', t_events_cap)
        R.run('source cassée : code 2, fichiers gardés', t_broken)
        R.run('auto.json ne rétrécit jamais', t_never_shrinks)
        R.run('calendar.ics (RFC 5545)', t_ics)
        R.run('manual.json du dépôt', t_seed)
        browser_tests(R)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return R.done()


if __name__ == '__main__':
    sys.exit(main())
