"""Indice du scellé par ère : data/market/index.json, recalculé chaque jour depuis hist/ (SPEC-ETAPE1 §4.4).

Pour chaque ère (bloc de la série du produit dans data/sets.json) et chaque groupe de types — all : tous les types
sauf les cartons et les boosters à l'unité ; box : displays et demi-displays ; etb : Coffrets Dresseur d'élite :
- produits internationaux (l = int) dont la série est dans data/sets.json ;
- base 100 à la première date de l'historique où le groupe a un prix (2024-12-30 pour les ères anciennes) ;
- chaînage : I(t) = I(t-1) x moyenne géométrique des rapports p(t) / p(t-1) des produits cotés aux deux dates ;
- écartés à la date t : les cotes figées (prix inchangé depuis plus de 30 jours à cette date) et les rapports
  aberrants (plus de x3 ou /3 entre deux dates à 31 jours ou moins, plus de x10 ou /10 au-delà : vente isolée sur un
  vieux produit, display Neo Destiny passé de 10 000 EUR à 99,99 EUR) ;
- sans aucun rapport utilisable à une date, l'indice garde son niveau (n = 0) ;
- un groupe dont la médiane de n (dates après la base) est sous 5 produits est retiré ; une ère sans groupe « all »
  retenu est retirée.
Format : {"v":1,"base":"2024-12-30","built":"<dernière date de l'historique>","eras":{"sv":{"name":"Écarlate et Violet",
"all":{"d":[…],"v":[…],"n":[…]},"box":{…},"etb":{…}}}} ; v arrondi au centième ; n = produits comptés à cette date
(à la base : produits cotés). Les ères suivent l'ordre de data/sets.json. Bibliothèque standard uniquement.
"""
import math
from datetime import date

GROUPS = (("all", None), ("box", ("box", "halfbox")), ("etb", ("etb",)))
EXCLUDE = frozenset({"case", "booster"})
FROZEN_DAYS = 30
MIN_N = 5
SHORT_GAP, JUMP_SHORT, JUMP_LONG = 31, 3.0, 10.0


def eras_of(sets_json):
    """data/sets.json -> ({setId: bloc}, {bloc: nom}) dans l'ordre d'affichage des blocs ; ({}, {}) sans fichier."""
    if not isinstance(sets_json, dict):
        return {}, {}
    names = {}
    for b in sets_json.get("blocs") or []:
        if isinstance(b, dict) and isinstance(b.get("id"), str):
            names[b["id"]] = b.get("name") or b["id"]
    bloc_of = {}
    for s in sets_json.get("sets") or []:
        if isinstance(s, dict) and isinstance(s.get("id"), str) and s.get("bloc") in names:
            bloc_of[s["id"]] = s["bloc"]
    return bloc_of, names


def members(products, bloc_of):
    """products = [(idProduct, type, langue, setId ou None)] -> {bloc: {groupe: [id (str)]}}."""
    out = {}
    for pid, k, l, sid in products:
        if l != "int" or k in EXCLUDE:
            continue
        b = bloc_of.get(sid) if sid else None
        if not b:
            continue
        for g, kinds in GROUPS:
            if kinds is None or k in kinds:
                out.setdefault(b, {}).setdefault(g, []).append(str(pid))
    return out


def _d(s):
    return date.fromisoformat(s)


def chain(series, pids):
    """series = {id: {date: centimes}} ; -> {"d", "v", "n"} (premier point = 100) ou None sans aucun prix."""
    pts, run = {}, {}
    for pid in pids:
        s = series.get(pid) or {}
        if not s:
            continue
        pts[pid] = s
        start, prev, st = {}, None, None
        for d in sorted(s):
            if s[d] != prev:
                st = d
            start[d], prev = st, s[d]
        run[pid] = start  # date depuis laquelle le prix est celui de ce jour
    days = sorted({d for s in pts.values() for d in s})
    if not days:
        return None
    out = {"d": [days[0]], "v": [100.0], "n": [sum(1 for s in pts.values() if days[0] in s)]}
    acc = 0.0
    for a, b in zip(days, days[1:]):
        gap = (_d(b) - _d(a)).days
        lim = math.log(JUMP_SHORT if gap <= SHORT_GAP else JUMP_LONG)
        logs = []
        for pid, s in pts.items():
            if a not in s or b not in s:
                continue
            if (_d(b) - _d(run[pid][b])).days > FROZEN_DAYS:
                continue  # cote figée
            r = math.log(s[b] / s[a])
            if abs(r) > lim:
                continue  # rapport aberrant
            logs.append(r)
        if logs:
            acc += sum(logs) / len(logs)
        out["d"].append(b)
        out["v"].append(round(100 * math.exp(acc), 2))
        out["n"].append(len(logs))
    return out


def _median(xs):
    xs = sorted(xs)
    if not xs:
        return 0
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def kept(s):
    """Le groupe compte-t-il assez de produits ? (médiane de n après la base >= MIN_N)"""
    return bool(s) and len(s["n"]) > 1 and _median(s["n"][1:]) >= MIN_N


def build(series, products, bloc_of, names, base, built=None):
    """-> contenu de index.json. series = {id: {date: centimes}} (historique compacté) ; products comme members() ;
    names = {bloc: nom} dans l'ordre d'affichage ; base = première date de tout l'historique."""
    mem = members(products, bloc_of)
    eras = {}
    for b, name in names.items():
        groups = {}
        for g, _ in GROUPS:
            s = chain(series, mem.get(b, {}).get(g, []))
            if kept(s):
                groups[g] = s
        if "all" in groups:
            eras[b] = {"name": name, **groups}
    return {"v": 1, "base": base, "built": built, "eras": eras}
