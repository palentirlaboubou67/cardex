"""Détecteurs Cardmarket du calendrier : nouveaux produits scellés (comparaison du catalogue avec celui des passages
précédents) et premières offres de vendeurs (précommandes). Lit les copies que l'étape des cotes laisse dans le cache
(.cache/mk/cm/products_nonsingles_6.json et price_guide_6.json) : rien n'est jamais téléchargé ici.

Lignes gardées : produits internationaux encore à venir.
- Extension déjà dans data/sets.json (série sortie) : produit ajouté tard (réimpression, booster sleeved…), ignoré.
- Extension inconnue de la table Cardmarket -> TCGdex : internationale seulement si un de ses produits n'existe que
  dans les gammes internationales (Coffret Dresseur d'Élite, bundle, Boîtier Stratégies et Combats, booster sleeved,
  blister « checklane » ou « N-Pack »…) ; asiatique si un nom ou une règle de langue de sealed.py le dit (« Plus
  Bundle », « Special Set », « S-Ch », « JP »…) ; sinon inconnue, ignorée (on ne devine pas).
- Extensions « fourre-tout » internationales de Cardmarket (coffrets sans série) : chaque produit nouveau compte,
  regroupé par gamme (« Wonderful Waters: … Mini Tin » -> une entrée).
- Toujours écartés : pièces, lots, sets de cartes, accessoires, cartons et présentoirs (vente aux boutiques),
  produits réservés aux États-Unis (Valentine's, Costco, Walmart, Target…) ou aux Pokémon Center.
"""
import re
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from market import names as mnames, sealed as msealed  # noqa: E402
from market.util import straight, typo  # noqa: E402

FLOOR = 0.02               # offre « plancher » de Cardmarket : jamais un prix
BASELINE_DAYS = 30         # premier passage : seuls les produits ajoutés depuis 30 jours peuvent être « à venir »
SKIP_KINDS = set(msealed.DROP) | {"case"}
INT_ONLY = re.compile(r"elite trainer box|booster bundle|build (?:&|and) battle|sleeved booster|checklane|"
                      r"\b[1-9]-pack (?:binder )?blister|premium collection|poster collection|binder collection|"
                      r"mini tins?\b", re.I)
ASIA = re.compile(r"plus bundle|special set|high.class|gift box|jumbo|\bs-?ch\b|starter set|deck build box|card gym|"
                  r"\bjp\b|japanese|korean|chinese|indonesian|\bthai\b|vstar universe|vmax climax|special deck set|"
                  r"start(?:er)? decks?\b|expansion pack|enhanced expansion|\bcsv|\bcs\d|\bcbb", re.I)
US_ONLY = re.compile(r"valentine|costco|walmart|\btarget\b|sam'?s club|dollar (?:tree|general)|best buy|gamestop|"
                     r"meijer|kroger|general mills|cereal|trick or trade|pok[eé]mon center|five below|\bbj'?s\b", re.I)


def cm_search(q):
    from urllib.parse import quote
    return f"https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString={quote(q)}"


def en_line(products):
    """nom anglais commun d'une extension : début commun des noms (avant « : »), « Flowing Fists »"""
    heads = [straight(p["name"]).split(":")[0].split() for p in products]
    if not heads:
        return ""
    common = heads[0]
    for h in heads[1:]:
        i = 0
        while i < min(len(common), len(h)) and common[i].lower() == h[i].lower():
            i += 1
        common = common[:i]
    # mots de type en fin de préfixe (« Flowing Fists Booster » si tous les produits sont des boosters)
    while common and common[-1].lower() in ("booster", "boosters", "elite", "build", "pokémon", "pokemon", "mini", "tin"):
        common.pop()
    return " ".join(common).strip()


def expansion_lines(nonsingles, cm, misc=None):
    """{idExpansion: 'set' (série connue) | 'misc' (fourre-tout international) | 'int' | 'asia' | None}"""
    misc = {e for e, l in msealed.EXP_LANG.items() if l == "int"} if misc is None else misc
    exps = {int(k) for k in (cm.get("exps") or {})}
    asia = {int(e) for e in (cm.get("asia") or {})}
    by = {}
    for p in nonsingles:
        by.setdefault(p["idExpansion"], []).append(p)
    out = {}
    for e, ps in by.items():
        if e in exps:
            out[e] = "set"
        elif e in misc:
            out[e] = "misc"
        elif e in asia or e in msealed.EXP_LANG:
            out[e] = "asia"
        else:
            names = [straight(p["name"]) for p in ps]
            hints = [msealed.lang_hint(n) for n in names]
            if any(h and h != "int" for h in hints) or any(ASIA.search(n) for n in names):
                out[e] = "asia"
            elif any(INT_ONLY.search(n) for n in names):
                out[e] = "int"
            else:
                out[e] = None
    return out, by


def slug(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", straight(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40] or "x"


def _namer(cm, short_fr, en):
    return mnames.Namer(cm.get("species") or {}, {"__x": (short_fr or en, en)})


def product_name(p, k, cm, set_fr=None, set_en=None):
    """nom français d'un produit (formules de sealed.py : « Coffret Dresseur d'Élite – Poings Fluides »)"""
    if set_en:
        return typo(_namer(cm, set_fr, set_en).name(p["name"], k, "__x"))
    return typo(mnames.Namer(cm.get("species") or {}, {}).name(p["name"], k, None))


def detect(nonsingles, created, cm, set_ids, state, known, auto_entries, ignore, day, baseline):
    """Nouveaux produits du catalogue -> (entrées détectées à ajouter ou compléter {id: entrée}, nouvel état, journal).
    state = auto.json["cm"] ; known = entrées existantes {id: entrée effective (manuelle ou détectée)} ;
    auto_entries = entrées détectées seules (celles qu'on complète : jamais les champs de manual.json) ;
    ignore = {"cardmarket": set, "expansions": set} ; day = jour du catalogue ('YYYY-MM-DD')."""
    from datetime import date, timedelta
    seen = set(state.get("products") or [])
    exp_seen = dict(state.get("expansions") or {})
    lines, by = expansion_lines(nonsingles, cm)
    linked = {}
    owner = {}
    for e in known.values():
        L = e.get("links") or {}
        for i in L.get("cardmarket") or []:
            linked.setdefault(i, e["id"])
        x = L.get("cardmarketExpansion")
        if isinstance(x, int) and (x not in owner or not e.get("parent")):
            owner[x] = e.get("parent") or e["id"]       # l'entrée de tête qui tient l'extension
    cut = (date.fromisoformat(day) - timedelta(days=BASELINE_DAYS)).isoformat()
    exps = cm.get("exps") or {}
    out, notes = {}, []
    ig_p, ig_e = set(ignore.get("cardmarket") or ()), set(ignore.get("expansions") or ())

    def get(eid):                                      # entrée détectée (celles qu'on crée ou complète ici)
        return out.get(eid) or auto_entries.get(eid)

    def shown(eid):                                    # entrée connue (détectée ou manuelle), pour le nom de l'extension
        return out.get(eid) or known.get(eid)

    def kept(p):                                       # produit qui compte pour le nom anglais commun d'une extension
        return msealed.kind(p["name"], p["idCategory"]) not in SKIP_KINDS and not US_ONLY.search(straight(p["name"]))

    for p in nonsingles:
        pid, e, n = p["idProduct"], p["idExpansion"], straight(p["name"])
        added = msealed.first_seen(p) or day
        if str(e) not in exp_seen:
            exp_seen[str(e)] = added if baseline else day
        if pid in seen:
            continue
        seen.add(pid)
        if baseline and added < cut:
            continue                                   # premier passage : déjà là avant, pas une nouveauté
        k = msealed.kind(p["name"], p["idCategory"])
        line = lines.get(e)
        why = None
        if k in SKIP_KINDS:
            why = "type écarté"
        elif US_ONLY.search(n):
            why = "réservé aux États-Unis ou aux Pokémon Center"
        elif pid in ig_p or e in ig_e:
            why = "ignoré (manual.json)"
        elif line in ("asia", None):
            why = "gamme asiatique" if line == "asia" else "langue inconnue"
        elif line == "set":
            why = "série déjà sortie"                  # extension reliée à une série TCGdex : TCGdex n'a que des séries sorties
        elif pid in linked:
            why = f"déjà lié à {linked[pid]}"
        if why:
            continue
        own = owner.get(e)
        if baseline and own:
            continue                                   # extension déjà tenue à la main : ses produits y sont
        if line == "misc":
            head = n.split(":")[0].strip() if ":" in n else ""
            gid = f"cm-{e}-{slug(head)}" if head else f"cm-{pid}"
            base = get(gid)
            if base:                                   # gamme déjà vue : le produit s'y ajoute
                g = out.setdefault(gid, dict(base, links=dict(base.get("links") or {})))
                ids = list(g["links"].get("cardmarket") or [])
                if pid not in ids:
                    g["links"]["cardmarket"] = sorted(ids + [pid])
                continue
            fr = product_name(p, k, cm)
            if head:
                fr = typo(f"{msealed_kind_fr(k)} {head}")
            out[gid] = new_entry(gid, None, {"fr": fr, "en": head or p["name"]}, k, added, [pid],
                                 cm_search(head or p["name"]), None)
            notes.append(f"nouveau : {fr} ({pid}, {added})")
            continue
        # extension internationale pas encore sortie
        en = en_line([x for x in by[e] if kept(x)] or by[e])
        if not own:
            own = f"cm-e{e}"
            if not get(own):
                out[own] = new_entry(own, None, {"fr": None, "en": en or f"Extension {e}"}, "set", added, [],
                                     cm_search(en or p["name"]), e)
                notes.append(f"nouvelle extension : {en} ({e}, {added})")
        par = shown(own)
        short = (((par or {}).get("name") or {}).get("fr") or "").split(" – ")[-1] or None
        cid = f"cm-{pid}"
        if get(cid):
            continue
        fr = product_name(p, k, cm, short, en or None)
        out[cid] = new_entry(cid, own, {"fr": fr, "en": p["name"]}, k, added, [pid], cm_search(p["name"]), None)
        notes.append(f"nouveau produit de {own} : {fr} ({pid})")
    st = dict(state)
    st["products"] = sorted(seen)
    st["expansions"] = dict(sorted(exp_seen.items(), key=lambda x: int(x[0])))
    st["catalogue"] = created
    return out, st, notes


def msealed_kind_fr(k):
    return {"tin": "Mini Tins", "coffret": "Coffrets", "blister": "Blisters", "booster": "Boosters", "deck": "Decks",
            "etb": "Coffrets Dresseur d'Élite", "bundle": "Bundles", "box": "Displays"}.get(k, "Produits")


def new_entry(eid, parent, name, k, seen, ids, url, exp):
    e = {"id": eid, "name": name, "type": k, "region": "int",
         "date": {"value": None, "precision": "none", "label": None},
         "confidence": "marketplace",
         "sources": [{"url": url, "kind": "marketplace", "seen": seen, "title": "Cardmarket"}],
         "links": {"cardmarket": list(ids)}, "first": seen}
    if parent:
        e["parent"] = parent
        e.pop("date")                                  # date de l'extension (héritée)
    if exp is not None:
        e["links"]["cardmarketExpansion"] = exp
    return e


def lows(rows, ids):
    """{id: offre la moins chère (> plancher)} pour les produits donnés"""
    out = {}
    for i in ids:
        r = rows.get(i) or {}
        v = r.get("low")
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > FLOOR:
            out[i] = round(float(v), 2)
    return out
