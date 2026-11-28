"""Calendrier des sorties de Cardex (SPEC-ETAPE1 §4.1) : data/calendar.json, calendar.ics, data/calendar/auto.json.

  python tools/build_calendar.py              chaque jour, après l'étape des cotes : fil RSS des communiqués officiels
                                              (une requête), catalogue et guide des prix Cardmarket du cache laissé par
                                              tools/build_market.py (jamais téléchargés ici), TCGdex pour une série dans
                                              les 7 jours autour de sa date (une requête par série et par jour au plus)
  python tools/build_calendar.py --offline    aucun réseau (tests, poste local, envoi de code) : le fil est relu dans
                                              la copie du cache s'il y en a une
  python tools/build_calendar.py --no-rss     sans le fil RSS
Options : --root DIR (racine du dépôt), --mk-cache DIR (cache des cotes, défaut .cache/mk), --cache DIR (copie du fil,
          défaut .cache/cal), --rss-file FICHIER (fil lu dans un fichier, tests), --today AAAA-MM-JJ (tests),
          --min-rows N (tests : taille minimale des fichiers Cardmarket, défaut 4000 produits / 60000 lignes de prix).

Sources de vérité : data/calendar/manual.json (tenu à la main, ses champs l'emportent, jamais supprimé) et
data/calendar/auto.json (état des détecteurs : communiqués vus, produits et extensions Cardmarket vus, premières
offres, état précédent de chaque entrée, journal des évènements ; il ne rétrécit jamais).
Premier passage (pas d'auto.json) : le catalogue du jour est noté comme déjà vu ; seuls les produits ajoutés depuis
30 jours, internationaux et d'une extension pas encore sortie (absente de data/sets.json), donnent des entrées.

Codes de sortie : 0 écrit (ou rien à changer) ; 2 rien d'écrit, les fichiers précédents restent (catalogue ou guide
Cardmarket absent ou tronqué, manual.json invalide, auto.json illisible, data/sets.json ou cm-map.json absent) ;
1 erreur du programme. Le fil RSS injoignable n'est pas une source cassée : il est sauté (avertissement).
Bibliothèque standard uniquement. tools/calendar/ n'a pas de __init__.py : le module « calendar » de Python reste
celui de la bibliothèque standard.
"""
import argparse
import json
import os
import sys
import traceback
from datetime import date, datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "calendar"))
import cal_build as B  # noqa: E402
import cal_cm  # noqa: E402
import cal_dates as frdate  # noqa: E402
import cal_ics  # noqa: E402
import cal_rss  # noqa: E402

ROOT = os.path.dirname(HERE)
TCGDEX = "https://api.tcgdex.net/v2/fr/sets/{}"
TCGDEX_WINDOW = 7


def log(*a):
    print(*a, flush=True)


def warn(msg):
    print(f"::warning::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"  ! {msg}", flush=True)


def read_json(path, what, required=True):
    try:
        with open(path, encoding="utf8") as f:
            return json.load(f)
    except FileNotFoundError:
        if required:
            raise B.InputError(f"{what} absent : {path}") from None
        return None
    except (OSError, ValueError) as e:
        raise B.InputError(f"{what} illisible ({e}) : {path}") from None


def write_text(path, text, newline="\n"):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf8", newline=newline) as f:
        f.write(text)
    os.replace(tmp, path)


def same_text(path, text):
    try:
        with open(path, encoding="utf8", newline="") as f:
            return f.read() == text
    except OSError:
        return False


# ---------- Cardmarket (copies du cache) ----------
def cm_file(mk_cache, name, key, min_rows):
    path = os.path.join(mk_cache, "cm", name)
    j = read_json(path, f"Cardmarket {name} (lancer d'abord tools/build_market.py)")
    rows = j.get(key) if isinstance(j, dict) else None
    if not isinstance(j, dict) or j.get("version") != 1 or not isinstance(rows, list):
        raise B.InputError(f"Cardmarket {name} : format inattendu")
    try:
        datetime.strptime(j["createdAt"], "%Y-%m-%dT%H:%M:%S%z")
    except (KeyError, TypeError, ValueError):
        raise B.InputError(f"Cardmarket {name} : createdAt absent ou illisible") from None
    if len(rows) < min_rows:
        raise B.InputError(f"Cardmarket {name} : {len(rows)} lignes seulement (fichier tronqué ?)")
    rows = [r for r in rows if isinstance(r, dict) and isinstance(r.get("idProduct"), int)]
    return j["createdAt"], rows


def created_day(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").date().isoformat()


# ---------- TCGdex (série sortie) ----------
def tcgdex_check(entries, set_ids, state, today, online):
    found = dict(state.get("found") or {})
    checked = dict(state.get("checked") or {})
    if not online:
        return {"found": found, "checked": checked}
    import urllib.error
    import urllib.request
    t = today.isoformat()
    for e in entries.values():
        if e.get("type") != "set" or e.get("parent") or e.get("hidden"):
            continue
        d = e.get("date") or {}
        sid = (e.get("links") or {}).get("tcgdexSet") or e["id"]
        if d.get("precision") != "day" or sid in set_ids or sid in found or checked.get(sid) == t:
            continue
        if abs((date.fromisoformat(d["value"]) - today).days) > TCGDEX_WINDOW:
            continue
        checked[sid] = t
        try:
            req = urllib.request.Request(TCGDEX.format(sid), headers={"User-Agent": cal_rss.UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                j = json.loads(r.read())
            if isinstance(j, dict) and j.get("id") == sid:
                found[sid] = t
                log(f"  TCGdex : {sid} publiée")
        except urllib.error.HTTPError as ex:
            if ex.code != 404:
                warn(f"TCGdex {sid} : HTTP {ex.code}")
        except Exception as ex:  # délai, réseau
            warn(f"TCGdex {sid} injoignable ({ex})")
    return {"found": found, "checked": checked}


# ---------- fil RSS ----------
def rss_items(args, state, cache_dir):
    """-> (communiqués à lire ou [], nouvel état du fil)"""
    st = dict(state)
    body = None
    if args.rss_file:
        with open(args.rss_file, "rb") as f:
            body = f.read()
    elif args.offline:
        p = os.path.join(cache_dir, "press.xml")
        if os.path.exists(p):
            with open(p, "rb") as f:
                body = f.read()
        else:
            log("  fil RSS : hors ligne et pas de copie en cache, sauté")
            return [], st
    else:
        try:
            status, body, hd = cal_rss.fetch(st)
        except cal_rss.FeedError as e:
            warn(f"{e} : communiqués non lus aujourd'hui")
            return [], st
        if status == 304:
            log("  fil RSS : inchangé (304)")
            return [], st
        st["etag"], st["lastModified"] = hd.get("etag"), hd.get("lastModified")
        os.makedirs(cache_dir, exist_ok=True)
        write_bytes(os.path.join(cache_dir, "press.xml"), body)
    digest = cal_rss.sha(body)
    try:
        items = cal_rss.parse(body)
    except cal_rss.FeedError as e:
        warn(f"{e} : communiqués sautés")
        return [], st
    if digest == st.get("sha"):
        log(f"  fil RSS : {len(items)} communiqués, identique au précédent")
    st["sha"] = digest
    return items, st


def write_bytes(path, body):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(body)
    os.replace(tmp, path)


def rss_detect(items, state, known, auto, today, baseline, ignore, notes):
    """communiqués nouveaux -> entrées officielles ou candidats à revoir à la main"""
    seen = dict(state.get("seen") or {})
    cands = list(state.get("candidates") or [])
    now = dict(state.get("now") or {})
    out = {}
    by_url = {}
    for e in known.values():
        for s in e.get("sources") or []:
            by_url.setdefault(s["url"], e.get("parent") or e["id"])

    def find(it, name):
        for u in (it["link"], it["guid"]):
            if u in by_url:
                return by_url[u]
        if not name:
            return None
        key = cal_cm.slug(name.split(" – ")[-1])
        for e in list(known.values()) + list(out.values()):
            if e.get("parent"):
                continue
            n = (e.get("name") or {}).get("fr") or ""
            if key and key in cal_cm.slug(n):
                return e["id"]
        return None

    for it in items:
        g = it["guid"]
        if g in seen or g in ignore:
            continue
        day = it["day"] or today
        seen[g] = day.isoformat()
        if not cal_rss.relevant(it):
            continue
        kind, d = cal_rss.classify(it, today)
        name = cal_rss.product_name(it)
        match = find(it, name)
        if kind == "now":
            if match and match not in now:
                now[match] = day.isoformat()
                notes.append(f"communiqué : {match} sorti le {day.isoformat()}")
            continue
        if (today - day).days > 60:
            continue                                   # vieux communiqué (premier passage) : seulement noté
        if kind == "soon" and d and cal_rss.is_today_or_later(d, today) and name:
            if match:
                e = out.get(match) or auto.get(match)
                if e and match.startswith("tpci-") and B.date_key(e) != B.date_key({"date": d}):
                    x = out.setdefault(match, dict(e))
                    x["date"] = d                      # entrée détectée : la nouvelle date (manual.json l'emporte)
                    notes.append(f"communiqué : nouvelle date pour {match} ({frdate.label_fr(d)})")
                continue
            eid = "tpci-" + cal_cm.slug(name.split(" – ")[-1])
            out[eid] = {"id": eid, "name": {"fr": name, "en": None}, "type": cal_rss.kind_of(it), "region": "fr",
                        "date": d, "confidence": "officiel",
                        "sources": [{"url": it["link"], "kind": "officiel", "seen": day.isoformat(),
                                     "title": "Communiqué de The Pokémon Company International"}],
                        "links": {"cardmarket": []}, "first": day.isoformat()}
            notes.append(f"communiqué : {name}, {frdate.label_fr(d)}")
        else:
            why = "sortie" if kind == "now" else "pas de date de sortie lisible" if not d else \
                "date passée" if d and not cal_rss.is_today_or_later(d, today) else "pas de nom de produit" if not name \
                else "pas une annonce"
            if not match:
                cands.append({"guid": g, "day": day.isoformat(), "title": it["title"][:200], "why": why})
                notes.append(f"communiqué à relire : {it['title'][:90]} ({why})")
    return out, {**state, "seen": seen, "candidates": cands, "now": now}


# ---------- passage ----------
def build(args):
    today = args.today
    root = args.root
    paths = {
        "manual": os.path.join(root, "data", "calendar", "manual.json"),
        "auto": os.path.join(root, "data", "calendar", "auto.json"),
        "calendar": os.path.join(root, "data", "calendar.json"),
        "ics": os.path.join(root, "calendar.ics"),
        "sets": os.path.join(root, "data", "sets.json"),
        "cmap": os.path.join(root, "data", "market", "cm-map.json"),
    }
    auto = read_json(paths["auto"], "data/calendar/auto.json", required=False)
    if auto is not None and (not isinstance(auto, dict) or auto.get("v") != 1):
        raise B.InputError("data/calendar/auto.json : format inattendu (rien n'est réécrit)")
    baseline = auto is None
    auto = auto or {"v": 1}
    auto_entries = {e["id"]: e for e in auto.get("entries") or [] if isinstance(e, dict) and isinstance(e.get("id"), str)}
    manual, ignore = B.validate_manual(read_json(paths["manual"], "data/calendar/manual.json"), auto_entries)
    sets = read_json(paths["sets"], "data/sets.json")
    set_ids = {s["id"] for s in sets.get("sets", []) if isinstance(s, dict) and s.get("id")}
    set_dates = {s["id"]: s.get("date") for s in sets.get("sets", []) if isinstance(s, dict) and s.get("id")}
    cm = read_json(paths["cmap"], "data/market/cm-map.json")
    created, products = cm_file(args.mk_cache, "products_nonsingles_6.json", "products", args.min_products)
    gcreated, guide = cm_file(args.mk_cache, "price_guide_6.json", "priceGuides", args.min_guide)
    rows = {r["idProduct"]: r for r in guide}
    gday = created_day(gcreated)
    notes = []
    log(f"Calendrier du {today.isoformat()}{' (premier passage : référence)' if baseline else ''}")
    log(f"  Cardmarket : {len(products)} produits ({created}), guide du {gcreated}")

    # détecteurs
    known = B.merged(auto_entries, manual)
    items, rss_state = ([], dict(auto.get("rss") or {})) if args.no_rss else rss_items(args, auto.get("rss") or {}, args.cache)
    new_rss, rss_state = rss_detect(items, rss_state, known, auto_entries, today, baseline, ignore["rss"], notes)
    auto_entries.update(new_rss)
    known = B.merged(auto_entries, manual)
    cm_state = dict(auto.get("cm") or {})
    new_cm, cm_state, cm_notes = cal_cm.detect(products, created, cm, set_ids, cm_state, known, auto_entries, ignore,
                                               created_day(created), baseline)
    notes += cm_notes
    for k, v in new_cm.items():
        auto_entries[k] = v
    entries = B.visible(B.merged(auto_entries, manual))
    for i in [i for i, e in entries.items() if not e.get("type") or not (e.get("name") or {})]:
        warn(f"entrée « {i} » incomplète (type ou nom manquant) : ignorée")
        entries.pop(i)
    tstate = tcgdex_check(entries, set_ids, auto.get("tcgdex") or {}, today, not args.offline)

    # premières offres des produits liés à une entrée à venir (précommandes)
    low_first = dict(cm_state.get("low") or {})
    all_ids = sorted({i for e in entries.values() for i in (e.get("links") or {}).get("cardmarket") or []})
    low_now = cal_cm.lows(rows, all_ids)
    for e in entries.values():
        if (manual.get(e["id"]) or {}).get("status") == "sorti" or B.family_type(e, entries) in B.NO_PREORDER:
            continue
        d = e.get("date") or (entries.get(e.get("parent")) or {}).get("date") or {}
        lo, hi = frdate.bounds(d)
        if hi and hi < today:
            continue                                   # déjà sorti : une offre n'est plus une précommande
        for i in (e.get("links") or {}).get("cardmarket") or []:
            if i in low_now and str(i) not in low_first:
                low_first[str(i)] = [gday, low_now[i]]
                notes.append(f"première offre Cardmarket : {e['id']} ({i}) dès {low_now[i]} €")
    cm_state["low"] = dict(sorted(low_first.items(), key=lambda x: int(x[0])))
    cm_state["guide"] = gcreated

    ctx = {"today": today, "set_ids": set_ids, "set_dates": set_dates,
           "exp_sets": {str(k): v for k, v in (cm.get("exps") or {}).items() if isinstance(v, str)},
           "tcgdex_found": tstate["found"], "rss_now": rss_state.get("now") or {},
           "low_first": low_first, "low_now": low_now, "guide_day": gday}
    B.resolve(entries, manual, ctx)

    # évènements, date de mise à jour de chaque entrée
    prev = dict(auto.get("prev") or {})
    log_events = list(auto.get("events") or [])
    new_events, seq = B.events(entries, prev, today, baseline, int(auto.get("seq") or 0))
    log_events += new_events
    for e in entries.values():
        h = B.content_hash(e)
        pv = prev.get(e["id"]) or {}
        e["updated"] = pv["u"] if pv.get("h") == h and pv.get("u") else today.isoformat()
        prev[e["id"]] = {"d": B.date_key(e), "s": e["status"], "p": e.get("precommandeCardmarket"), "h": h,
                         "u": e["updated"]}

    pub = [B.public(e) for e in B.sort_entries(entries.values())]
    vis = {e["id"] for e in pub}
    ev_pub = [x for x in log_events if x["id"] in vis][-B.MAX_EVENTS:]
    old_cal = read_json(paths["calendar"], "data/calendar.json", required=False) or {}
    same = old_cal.get("entries") == pub and old_cal.get("events") == ev_pub and old_cal.get("built")
    built = old_cal["built"] if same else datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    cal_text = B.dumps_lines({"v": 1, "built": built, "entries": pub, "events": ev_pub})
    ics_text = cal_ics.calendar_text(pub, today)
    new_auto = {
        "v": 1,
        "baseline": auto.get("baseline") or today.isoformat(),
        "seq": seq,
        "rss": rss_state,
        "cm": cm_state,
        "tcgdex": tstate,
        "entries": [auto_entries[i] for i in sorted(auto_entries)],
        "prev": dict(sorted(prev.items())),
        "events": log_events,
    }
    check_never_shrinks(auto, new_auto)
    auto_text = B.dumps_lines(new_auto)
    return {"paths": paths, "cal": cal_text, "ics": ics_text, "auto": auto_text, "notes": notes, "events": new_events,
            "entries": pub, "baseline": baseline}


def check_never_shrinks(old, new):
    """garde-fou : l'historique d'auto.json ne rétrécit jamais (sinon : erreur, rien d'écrit)"""
    def n(d, *keys):
        for k in keys:
            d = (d or {}).get(k) if isinstance(d, dict) else None
        return len(d or ())
    for keys in (("events",), ("rss", "seen"), ("rss", "candidates"), ("cm", "products"), ("cm", "expansions"),
                 ("cm", "low"), ("entries",), ("prev",)):
        if n(new, *keys) < n(old, *keys):
            raise RuntimeError(f"auto.json : {'.'.join(keys)} rétrécirait ({n(old, *keys)} -> {n(new, *keys)})")
    if int(new.get("seq") or 0) < int(old.get("seq") or 0):
        raise RuntimeError("auto.json : numéro d'évènement en recul")


def write_all(res):
    p = res["paths"]
    wrote = []
    for key, text, nl in (("auto", res["auto"], "\n"), ("calendar", res["cal"], "\n"), ("ics", res["ics"], "")):
        if same_text(p[key], text):
            continue
        write_text(p[key], text, newline=nl)
        wrote.append(os.path.relpath(p[key], ROOT) if p[key].startswith(ROOT) else p[key])
    return wrote


def summary(res, wrote):
    lines = [f"### Calendrier des sorties", "",
             f"- {len(res['entries'])} entrées, {len(res['events'])} nouveaux évènements"
             + (" (premier passage)" if res["baseline"] else ""),
             f"- fichiers écrits : {', '.join(wrote) if wrote else 'aucun (rien de changé)'}"]
    lines += [f"- {n}" for n in res["notes"][:60]]
    for x in res["events"]:
        lines.append(f"- évènement {x['seq']} : {x['kind']} {x['id']} ({x['at']})")
    text = "\n".join(lines) + "\n"
    sp = os.environ.get("GITHUB_STEP_SUMMARY")
    if sp:
        try:
            with open(sp, "a", encoding="utf8") as f:
                f.write(text)
        except OSError:
            pass
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(description="Calendrier des sorties de Cardex")
    ap.add_argument("--offline", action="store_true", help="aucun réseau")
    ap.add_argument("--no-rss", action="store_true", help="sans le fil RSS")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--mk-cache", default=None)
    ap.add_argument("--cache", default=None)
    ap.add_argument("--rss-file", default=None)
    ap.add_argument("--today", default=None)
    ap.add_argument("--min-rows", type=int, default=None, help="tests : taille minimale des fichiers Cardmarket")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    args.root = os.path.abspath(args.root)
    args.mk_cache = args.mk_cache or os.path.join(args.root, ".cache", "mk")
    args.cache = args.cache or os.path.join(args.root, ".cache", "cal")
    args.min_products = 4000 if args.min_rows is None else args.min_rows
    args.min_guide = 60000 if args.min_rows is None else args.min_rows
    try:
        args.today = date.fromisoformat(args.today) if args.today else datetime.now(timezone.utc).date()
    except ValueError:
        print("--today AAAA-MM-JJ attendu", file=sys.stderr)
        return 1
    try:
        res = build(args)
    except B.InputError as e:
        print(f"::error::{e}" if os.environ.get("GITHUB_ACTIONS") else f"ERREUR source : {e}", file=sys.stderr)
        print("Rien n'est modifié.", file=sys.stderr)
        return 2
    except Exception:
        traceback.print_exc()
        print("Rien n'est modifié.", file=sys.stderr)
        return 1
    wrote = write_all(res)
    log(summary(res, wrote).rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
