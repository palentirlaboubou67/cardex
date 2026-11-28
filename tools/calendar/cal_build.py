"""Cœur du calendrier : validation de manual.json, fusion avec les entrées des détecteurs (auto.json), statuts,
précommandes, journal des évènements, sorties (data/calendar.json, calendar.ics, auto.json).

Règles (SPEC-ETAPE1 §4.1) :
- les champs de manual.json l'emportent toujours ; une entrée manuelle n'est jamais supprimée ; une entrée de manual.json
  qui porte l'id d'une entrée détectée la complète ou la cache (« hidden »: true) ;
- statut calculé quand manual.json ne le fixe pas : « sorti » si la série est dans data/sets.json (ou sur TCGdex), si
  la date au jour près est passée pour une annonce officielle ou d'un revendeur, si un communiqué annonce la sortie le
  jour même, ou si l'extension parente est sortie le même jour ; « precommande » dès qu'un produit lié a une offre de
  vendeur sur Cardmarket (jamais pour une vente spéciale ni une promotion : leurs produits sont déjà en vente) ;
  « annonce » sinon ;
- un produit d'une extension sans date propre prend celle de l'extension ;
- évènements (numéros croissants, jamais supprimés dans auto.json, les 200 derniers dans calendar.json) : « annonce »
  (nouvelle entrée de tête), « precommande » (première offre d'un produit), « date » (date changée), « sortie »
  (statut passé à sorti). Premier passage (aucun auto.json) : seulement les annonces des sorties à venir (datées du
  jour de leur première source) et les précommandes déjà ouvertes, ni « date » ni « sortie ».
"""
import copy
import hashlib
import json
import re
from datetime import date, timedelta

import cal_dates as frdate

TYPES = ("box", "halfbox", "etb", "bundle", "prerelease", "tin", "blister", "booster", "deck", "kit", "coffret", "case",
         "set", "event", "promo")
STATUSES = ("annonce", "precommande", "sorti")
CONFS = ("officiel", "revendeur", "rumeur", "marketplace")
SRC_KINDS = ("officiel", "presse", "communaute", "revendeur", "marketplace")
EXTRA = ("prerelease", "live", "end")
NO_PREORDER = ("event", "promo")              # ventes spéciales et promotions : pas de « précommande »
ID_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{0,63}$")
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KEYS = ("id", "parent", "name", "type", "region", "date", "extraDates", "status", "confidence", "msrp", "sources",
        "links", "precommandeCardmarket", "note", "hidden")
MAX_EVENTS = 200
NONE_DATE = {"value": None, "precision": "none", "label": None}


class InputError(Exception):
    """manual.json, auto.json ou une donnée locale invalide : rien n'est écrit (code 2)."""


# ---------- validation de manual.json ----------
def _day_ok(s):
    if not isinstance(s, str) or not DAY_RE.match(s):
        return False
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


def _date(v, where):
    if isinstance(v, str):
        d = frdate.parse_or_none(v)
        if d["precision"] == "none" and v.strip() and not frdate.NONE_WORDS.search(frdate.fold(v)):
            raise InputError(f"{where} : date illisible « {v} »")
        return d
    if not isinstance(v, dict):
        raise InputError(f"{where} : date attendue (objet ou texte)")
    d = {"value": v.get("value"), "precision": v.get("precision"), "label": v.get("label")}
    if not frdate.valid(d):
        raise InputError(f"{where} : date invalide {json.dumps(v, ensure_ascii=False)}")
    return d


def _sources(v, where):
    if not isinstance(v, list):
        raise InputError(f"{where} : sources attendues (liste)")
    out = []
    for i, s in enumerate(v):
        w = f"{where}.sources[{i}]"
        if not isinstance(s, dict) or not isinstance(s.get("url"), str) or not s["url"].startswith("https://"):
            raise InputError(f"{w} : url https:// attendue")
        if s.get("kind") not in SRC_KINDS:
            raise InputError(f"{w} : kind parmi {', '.join(SRC_KINDS)}")
        if not _day_ok(s.get("seen")):
            raise InputError(f"{w} : seen AAAA-MM-JJ attendu")
        x = {"url": s["url"], "kind": s["kind"], "seen": s["seen"]}
        if isinstance(s.get("title"), str) and s["title"].strip():
            x["title"] = s["title"].strip()[:160]
        out.append(x)
    return out


def _links(v, where):
    if not isinstance(v, dict):
        raise InputError(f"{where} : links attendu (objet)")
    out = {}
    for k, x in v.items():
        if k == "tcgdexSet":
            if x is not None and not (isinstance(x, str) and re.match(r"^[\w.-]{1,30}$", x)):
                raise InputError(f"{where}.links.tcgdexSet invalide")
        elif k == "cardmarketExpansion":
            if x is not None and not (isinstance(x, int) and not isinstance(x, bool) and x > 0):
                raise InputError(f"{where}.links.cardmarketExpansion : entier attendu")
        elif k == "cardmarket":
            if not isinstance(x, list) or not all(isinstance(i, int) and not isinstance(i, bool) and i > 0 for i in x):
                raise InputError(f"{where}.links.cardmarket : liste d'entiers attendue")
            x = list(dict.fromkeys(x))
        elif k == "jp":
            if x is not None and not isinstance(x, str):
                raise InputError(f"{where}.links.jp : texte attendu")
        else:
            raise InputError(f"{where}.links : clé inconnue « {k} »")
        out[k] = x
    return out


def validate_manual(doc, auto_ids=()):
    """manual.json -> ({id: entrée normalisée}, ignore). Lève InputError (message précis : à corriger à la main)."""
    if not isinstance(doc, dict) or doc.get("v") != 1 or not isinstance(doc.get("entries"), list):
        raise InputError("manual.json : { \"v\": 1, \"entries\": [...] } attendu")
    ig = doc.get("ignore") or {}
    if not isinstance(ig, dict):
        raise InputError("manual.json : ignore attendu (objet)")
    ignore = {"cardmarket": set(), "expansions": set(), "rss": set()}
    for k in ignore:
        v = ig.get(k) or []
        if not isinstance(v, list):
            raise InputError(f"manual.json : ignore.{k} attendu (liste)")
        ignore[k] = set(v)
    out = {}
    auto_ids = set(auto_ids)
    for i, e in enumerate(doc["entries"]):
        where = f"manual.json entries[{i}]"
        if not isinstance(e, dict):
            raise InputError(f"{where} : objet attendu")
        eid = e.get("id")
        if not isinstance(eid, str) or not ID_RE.match(eid):
            raise InputError(f"{where} : id invalide (minuscules, chiffres, « - », « . »)")
        where = f"manual.json « {eid} »"
        if eid in out:
            raise InputError(f"{where} : id en double")
        bad = [k for k in e if k not in KEYS and not k.startswith("_")]
        if bad:
            raise InputError(f"{where} : clé inconnue « {bad[0]} » (clés permises : {', '.join(KEYS)})")
        override = eid in auto_ids or eid.startswith(("cm-", "tpci-"))
        x = {"id": eid}
        if "hidden" in e:
            if not isinstance(e["hidden"], bool):
                raise InputError(f"{where} : hidden vrai ou faux")
            x["hidden"] = e["hidden"]
        if "parent" in e and e["parent"] is not None:
            if not isinstance(e["parent"], str) or not ID_RE.match(e["parent"]) or e["parent"] == eid:
                raise InputError(f"{where} : parent invalide")
            x["parent"] = e["parent"]
        if "name" in e:
            n = e["name"]
            if not isinstance(n, dict) or not all(isinstance(v, str) or v is None for v in n.values()) \
                    or set(n) - {"fr", "en"}:
                raise InputError(f"{where} : name {{ fr, en }} attendu")
            x["name"] = {k: (v.strip() if isinstance(v, str) else v) for k, v in n.items()}
        if "type" in e:
            if e["type"] not in TYPES:
                raise InputError(f"{where} : type parmi {', '.join(TYPES)}")
            x["type"] = e["type"]
        if "region" in e:
            if e["region"] not in ("fr", "int"):
                raise InputError(f"{where} : region fr ou int")
            x["region"] = e["region"]
        if "date" in e:
            x["date"] = _date(e["date"], where)
        if "extraDates" in e:
            xd = e["extraDates"]
            if not isinstance(xd, dict) or any(k not in EXTRA or not (_day_ok(v) or v is None) for k, v in xd.items()):
                raise InputError(f"{where} : extraDates {{ {', '.join(EXTRA)} : AAAA-MM-JJ }} attendu")
            x["extraDates"] = dict(xd)
        if "status" in e:
            if e["status"] not in STATUSES:
                raise InputError(f"{where} : status parmi {', '.join(STATUSES)}")
            x["status"] = e["status"]
        if "confidence" in e:
            if e["confidence"] not in CONFS:
                raise InputError(f"{where} : confidence parmi {', '.join(CONFS)}")
            x["confidence"] = e["confidence"]
        if "msrp" in e:
            m = e["msrp"]
            if not isinstance(m, dict) or not (m.get("eur") is None or (isinstance(m.get("eur"), (int, float))
                                                                         and not isinstance(m.get("eur"), bool) and 0 < m["eur"] < 100000)):
                raise InputError(f"{where} : msrp {{ eur: nombre ou null, src }} attendu")
            mm = {"eur": m.get("eur")}
            if m.get("eur") is not None:
                s = m.get("src")
                if not isinstance(s, dict) or not isinstance(s.get("name"), str) or not str(s.get("url", "")).startswith("https://"):
                    raise InputError(f"{where} : msrp.src {{ name, url https:// }} obligatoire avec un prix (une source par chiffre)")
                mm["src"] = {"name": s["name"], "url": s["url"]}
                if _day_ok(s.get("seen")):
                    mm["src"]["seen"] = s["seen"]
            x["msrp"] = mm
        if "sources" in e:
            x["sources"] = _sources(e["sources"], where)
        if "links" in e:
            x["links"] = _links(e["links"], where)
        if "precommandeCardmarket" in e:
            if not (e["precommandeCardmarket"] is None or _day_ok(e["precommandeCardmarket"])):
                raise InputError(f"{where} : precommandeCardmarket AAAA-MM-JJ ou null")
            x["precommandeCardmarket"] = e["precommandeCardmarket"]
        if "note" in e:
            if not (e["note"] is None or isinstance(e["note"], str)):
                raise InputError(f"{where} : note attendue (texte)")
            x["note"] = (e["note"] or "").strip()[:400] or None
        if not override and not x.get("hidden"):
            miss = [k for k in ("name", "type", "confidence") if k not in x]
            if "parent" not in x:
                miss += [k for k in ("date", "sources") if k not in x]
            if miss:
                raise InputError(f"{where} : champ obligatoire absent « {miss[0]} »")
            if not (x["name"].get("fr") or "").strip():
                raise InputError(f"{where} : name.fr obligatoire")
            if "parent" not in x and not x["sources"]:
                raise InputError(f"{where} : au moins une source")
        out[eid] = x
    for eid, x in out.items():
        p = x.get("parent")
        if p and p not in out and p not in auto_ids:
            raise InputError(f"manual.json « {eid} » : parent « {p} » inconnu")
    return out, ignore


# ---------- fusion ----------
def merge_one(a, m):
    """entrée détectée a (ou None) + champs manuels m (ou None) -> entrée ; les champs manuels l'emportent"""
    e = copy.deepcopy(a) if a else {}
    for k, v in (m or {}).items():
        if k in ("links", "extraDates", "msrp") and isinstance(v, dict):
            base = dict(e.get(k) or {})
            for kk, vv in v.items():
                if kk == "cardmarket" and isinstance(vv, list):
                    base[kk] = list(dict.fromkeys(list(vv) + list(base.get(kk) or [])))
                elif vv is not None or kk not in base:
                    base[kk] = copy.deepcopy(vv)
            e[k] = base
        elif k == "sources":
            urls = {s["url"] for s in v}
            e[k] = copy.deepcopy(v) + [s for s in (e.get("sources") or []) if s["url"] not in urls]
        elif k == "name":
            n = dict(e.get("name") or {})
            n.update({kk: vv for kk, vv in v.items() if vv is not None})
            e["name"] = n
        else:
            e[k] = copy.deepcopy(v)
    e["auto"] = not m
    return e


def merged(auto_entries, manual):
    ids = list(dict.fromkeys(list(manual) + list(auto_entries)))
    out = {i: merge_one(auto_entries.get(i), manual.get(i)) for i in ids}
    for e in out.values():                 # parent absent : entrée de tête
        if e.get("parent") and e["parent"] not in out:
            e.pop("parent")
    return out


def visible(entries):
    """sans les entrées cachées ni les produits d'une entrée cachée"""
    hid = {i for i, e in entries.items() if e.get("hidden")}
    return {i: e for i, e in entries.items() if i not in hid and e.get("parent") not in hid}


# ---------- statuts ----------
def first_seen(e):
    days = [s["seen"] for s in e.get("sources") or [] if s.get("seen")]
    if e.get("first"):
        days.append(e["first"])
    return min(days) if days else None


def family_type(e, entries):
    p = entries.get(e.get("parent")) if e.get("parent") else None
    return (p or e).get("type")


def resolve(entries, manual, ctx):
    """Complète les entrées en place : date héritée, liens TCGdex, précommande, offre Cardmarket du jour, statut.
    ctx = { today, set_ids (data/sets.json), set_dates {id: 'YYYY-MM-DD'} (data/sets.json, facultatif), exp_sets
            {idExpansion: id TCGdex} (cm-map.json « exps », facultatif), tcgdex_found, rss_now, low_first {id: [jour, prix]},
            low_now {id: prix}, guide_day }"""
    today = ctx["today"]
    tops = [e for e in entries.values() if not e.get("parent")]
    kids = {}
    for e in entries.values():
        if e.get("parent"):
            kids.setdefault(e["parent"], []).append(e)
    for e in tops:
        e.setdefault("date", dict(NONE_DATE))
        e["_inh"] = False
    # liens TCGdex et sortie des séries : lien écrit, id de l'entrée, ou extension Cardmarket reliée à une série par
    # cm-map (« exps » : extension détectée cm-e<exp>) ; une série publiée sans date connue prend celle de data/sets.json
    # (avant l'héritage : ses produits la suivent)
    for e in entries.values():
        if e.get("type") != "set":
            continue
        L = e.setdefault("links", {})
        x = L.get("cardmarketExpansion")
        cand = L.get("tcgdexSet") or (ctx.get("exp_sets") or {}).get(str(x) if x is not None else "") or e["id"]
        if cand in ctx["set_ids"] or cand in ctx["tcgdex_found"]:
            if not L.get("tcgdexSet"):
                L["tcgdexSet"] = cand
            d = (ctx.get("set_dates") or {}).get(cand)
            m = manual.get(e["id"]) or {}
            if (e.get("date") or {}).get("precision") == "none" and "date" not in m and _day_ok(d):
                e["date"] = {"value": d, "precision": "day", "label": None}
    for e in entries.values():
        if e.get("parent"):
            if "date" not in e or e.get("_inh"):
                e["date"] = copy.deepcopy(entries[e["parent"]].get("date") or NONE_DATE)
                e["_inh"] = True
            else:
                e["_inh"] = False
        e.setdefault("region", "fr")
        e.setdefault("links", {})
        e.setdefault("msrp", {"eur": None})
        if not e.get("sources") and e.get("parent"):    # produit sans source propre : celles de son extension
            e["sources"] = copy.deepcopy(entries[e["parent"]].get("sources") or [])
        e.setdefault("sources", [])
        e["name"] = {"fr": (e.get("name") or {}).get("fr"), "en": (e.get("name") or {}).get("en")}
    # précommande (date de la première offre d'un produit lié), offre du jour
    for e in entries.values():
        ids = e["links"].get("cardmarket") or []
        m = manual.get(e["id"]) or {}
        if "precommandeCardmarket" not in m:
            days = [ctx["low_first"][str(i)][0] for i in ids if str(i) in ctx["low_first"]]
            e["precommandeCardmarket"] = min(days) if days and family_type(e, entries) not in NO_PREORDER else None
        now = [ctx["low_now"][i] for i in ids if i in ctx["low_now"]]
        if now:
            e["cm"] = {"low": min(now), "d": ctx["guide_day"]}
        else:
            e.pop("cm", None)

    def own_out(e):
        L, d = e["links"], e.get("date") or {}
        if e.get("type") == "set" and L.get("tcgdexSet") and (L["tcgdexSet"] in ctx["set_ids"] or L["tcgdexSet"] in ctx["tcgdex_found"]):
            return True
        if e["id"] in ctx["rss_now"]:
            return True
        lo, hi = frdate.bounds(d)
        return bool(d.get("precision") == "day" and hi and hi <= today and e.get("confidence") in ("officiel", "revendeur"))

    for e in tops:
        m = manual.get(e["id"]) or {}
        pre = [x["precommandeCardmarket"] for x in [e] + kids.get(e["id"], []) if x.get("precommandeCardmarket")]
        if e.get("type") == "set" and pre and "precommandeCardmarket" not in m:
            e["precommandeCardmarket"] = min(pre)
        e["status"] = m.get("status") or ("sorti" if own_out(e) else "precommande" if e.get("precommandeCardmarket") else "annonce")
    for e in entries.values():
        if not e.get("parent"):
            continue
        m = manual.get(e["id"]) or {}
        p = entries[e["parent"]]
        same = e["_inh"] or (e.get("date") or {}).get("value") == (p.get("date") or {}).get("value")
        out = own_out(e) or (p.get("status") == "sorti" and same)
        e["status"] = m.get("status") or ("sorti" if out else "precommande" if e.get("precommandeCardmarket") else "annonce")
    return entries


# ---------- sortie ----------
ORDER = ("id", "parent", "name", "type", "region", "date", "extraDates", "status", "confidence", "msrp", "sources",
         "links", "precommandeCardmarket", "cm", "note", "auto", "updated")


def public(e):
    """entrée telle qu'écrite dans data/calendar.json (sans les champs internes)"""
    out = {}
    for k in ORDER:
        if k not in e:
            continue
        v = e[k]
        if k in ("parent", "extraDates", "cm", "note") and not v:
            continue
        if k == "links":
            v = {"tcgdexSet": v.get("tcgdexSet"), "cardmarketExpansion": v.get("cardmarketExpansion"),
                 "cardmarket": list(v.get("cardmarket") or []), **({"jp": v["jp"]} if v.get("jp") else {})}
        out[k] = v
    return out


def content_hash(e):
    x = {k: v for k, v in public(e).items() if k not in ("updated", "auto")}
    return hashlib.sha1(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def date_key(e):
    d = e.get("date") or {}
    return f"{d.get('value')}|{d.get('precision')}|{d.get('label') or ''}"


# ordre des produits d'une extension (comme le catalogue du scellé)
KIND_ORDER = ("set", "box", "halfbox", "etb", "bundle", "coffret", "tin", "blister", "booster", "deck", "prerelease", "kit",
              "case", "event", "promo")


def sort_entries(entries):
    def key(e):
        k = KIND_ORDER.index(e["type"]) if e.get("type") in KIND_ORDER else len(KIND_ORDER)
        return (frdate.sort_key(e.get("date")), 1 if e.get("parent") else 0, k, e["id"])
    return sorted(entries, key=key)


def upcoming(e, today):
    lo, hi = frdate.bounds(e.get("date"))
    return hi is None or hi >= today


KIND_RANK = {"annonce": 0, "date": 1, "precommande": 2, "sortie": 3}


def events(entries, prev, today, baseline, log_seq):
    """nouveaux évènements (sans numéro) d'après l'état précédent prev {id: {d, s, p}}"""
    out = []
    t = today.isoformat()
    for e in entries.values():
        pv = prev.get(e["id"])
        top = not e.get("parent")
        own_date = top or not e.get("_inh")
        has_ids = bool(e["links"].get("cardmarket"))
        if pv is None:
            if top and (not baseline or (e["status"] != "sorti" and upcoming(e, today))):
                at = (first_seen(e) or t) if baseline else t
                out.append({"at": min(at, t), "id": e["id"], "kind": "annonce"})
            if e.get("precommandeCardmarket") and has_ids and e["status"] != "sorti":
                out.append({"at": min(e["precommandeCardmarket"], t), "id": e["id"], "kind": "precommande"})
            continue
        if e.get("precommandeCardmarket") and not pv.get("p") and has_ids and e["status"] != "sorti":
            out.append({"at": t, "id": e["id"], "kind": "precommande"})
        if own_date and pv.get("d") and pv["d"] != date_key(e):
            out.append({"at": t, "id": e["id"], "kind": "date"})
        if own_date and pv.get("s") and pv["s"] != "sorti" and e["status"] == "sorti":
            out.append({"at": t, "id": e["id"], "kind": "sortie"})
    out.sort(key=lambda x: (x["at"], KIND_RANK[x["kind"]], x["id"]))
    seq = log_seq
    for x in out:
        seq += 1
        x["seq"] = seq
    return [{"seq": x["seq"], "at": x["at"], "id": x["id"], "kind": x["kind"]} for x in out], seq


# ---------- écriture lisible (une entrée par ligne : petits diffs) ----------
def dumps_lines(obj, list_keys=("entries", "events", "candidates")):
    parts = []
    for k, v in obj.items():
        if k in list_keys and isinstance(v, list):
            inner = ",\n  ".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in v)
            parts.append(f'"{k}":[' + (f"\n  {inner}]" if v else "]"))
        else:
            parts.append(f'"{k}":' + json.dumps(v, ensure_ascii=False, separators=(",", ":")))
    return "{" + ",\n ".join(parts) + "}\n"


def days_ago(today, n):
    return (today - timedelta(days=n)).isoformat()
