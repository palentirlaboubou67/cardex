"""Fil RSS des communiqués de presse officiels de The Pokémon Company International en français
(https://pokemon.gamespress.com/fr/News/RSS, robots.txt : tout autorisé, Crawl-Delay 5 s).

Une requête par passage au plus, avec If-None-Match / If-Modified-Since quand le serveur a donné un ETag ou une date
(le 28/11/2026 il n'en donne aucun : 18 Ko relus à chaque passage, l'empreinte SHA-256 évite de tout refaire).
Les dates de publication finissent souvent par « Z » au lieu d'un fuseau : lecture tolérante.
Un communiqué compte pour le JCC s'il parle du « JCC » ou du « Jeu de Cartes à Collectionner » et pas de JCC Pokémon
Pocket (l'appli). On en tire le nom du produit (« Méga-Évolution – Poings Fluides ») et la date de sortie lue dans le
texte, près des mots « disponible », « sortira »… (jamais la date de tête du communiqué).
"""
import email.utils
import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import date

import cal_dates as frdate

URL = "https://pokemon.gamespress.com/fr/News/RSS"
UA = "Cardex-calendar/1.0 (static release calendar builder, Python urllib)"


class FeedError(RuntimeError):
    """Fil illisible ou injoignable : le détecteur RSS est sauté, les autres continuent."""


def sha(body):
    return hashlib.sha256(body).hexdigest()


def _pubdate(s):
    try:
        d = email.utils.parsedate_to_datetime((s or "").strip())
    except (TypeError, ValueError, IndexError):
        return None
    return d.date() if d else None


def parse(body):
    """octets du fil -> [{guid, link, title, text, day}] (day = date de publication, datetime.date ou None)."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        raise FeedError(f"fil RSS illisible ({e})") from None
    ch = root.find("channel")
    if root.tag != "rss" or ch is None:
        raise FeedError("fil RSS : format inattendu (pas de <rss><channel>)")
    out = []
    for it in ch.findall("item"):
        guid = (it.findtext("guid") or it.findtext("link") or "").strip()
        if not guid:
            continue
        out.append({
            "guid": guid,
            "link": (it.findtext("link") or guid).strip(),
            "title": re.sub(r"\s+", " ", it.findtext("title") or "").strip(),
            "text": re.sub(r"\s+", " ", it.findtext("description") or "").strip(),
            "day": _pubdate(it.findtext("pubDate")),
        })
    return out


# ---------- lecture d'un communiqué ----------
_JCC = re.compile(r"\bJCC\b|Jeu de Cartes à Collection", re.I)
_POCKET = re.compile(r"\bPocket\b", re.I)
_LIVE = re.compile(r"\bJCC Pok[ée]mon Live\b", re.I)
_SHOPS = re.compile(r"\bmagasins?\b", re.I)
_NOW = re.compile(r"disponible (?:dès )?aujourd|sort aujourd|est (?:maintenant )?disponible|a sorti la nouvelle|"
                  r"maintenant disponible|disponible dès aujourd", re.I)
_SOON = re.compile(r"annonc|sera disponible|bientôt|arrivera|sortira|disponible à partir|disponible dès le|"
                   r"précommande", re.I)
# nom d'un produit d'une série : « Méga-Évolution – Poings Fluides », « Écarlate et Violet – Flammes Obsidiennes »
_SERIES = r"(?:Méga-Évolution|Écarlate et Violet|Épée et Bouclier|Soleil et Lune)"
_NAMED = re.compile(_SERIES + r"\s*[–—-]\s*(?P<n>[A-ZÉÈÀÂÎÔ0-9][^,.;:()«»\"]{1,60}?)"
                    r"(?=\s*[,.;:(]|\s+(?:qui|marque|font|fait|du|de la|est|sera|sort|arrive|disponible|bientôt)\b|\s*$)")
_KIND = [("prerelease", re.compile(r"avant-premi[eè]re", re.I)), ("coffret", re.compile(r"\bcoffret|\bcollection\b", re.I)),
         ("set", re.compile(r"\bextension\b", re.I)), ("booster", re.compile(r"booster à thème", re.I))]
# la date de sortie suit l'un de ces mots (la date de tête du communiqué, « Le 19 novembre 2026 », est ignorée)
_WHEN = re.compile(r"(?:disponible|sortira|sortie|arrivera|arrive|en vente|commercialisé|commercialisée|lancement)"
                   r"(?:\s+(?:en France|en magasin|dans les magasins))?\s+(?:à partir du|à partir de|dès le|dès|le|au|en|pour|courant|début|fin)?",
                   re.I)


def straight(s):
    return (s or "").replace("‑", "-").replace(" ", " ").replace("’", "'")


def relevant(item):
    t = f"{item['title']} {item['text']}"
    digital = bool(_POCKET.search(t)) or (bool(_LIVE.search(t)) and not _SHOPS.search(t))   # applis, pas des cartes
    return bool(_JCC.search(t)) and not digital


def product_name(item):
    """nom du produit cité (avec sa série), ou None"""
    for src in (item["text"], item["title"]):
        m = _NAMED.search(straight(src))
        if m:
            series = m.group(0)[:m.start("n") - m.start()].strip(" –—-")
            return f"{series} – {m.group('n').strip()}"
    return None


def release_date(item):
    """date de sortie lue après « disponible », « sortira »… -> date du calendrier, ou None"""
    text = straight(item["text"])
    ref = item.get("day")
    for m in _WHEN.finditer(text):
        window = text[m.end():m.end() + 48]
        d = frdate.parse(window, ref)
        if d and d["precision"] != "year":
            return d
    return None


def kind_of(item):
    t = f"{item['title']} {item['text']}"
    for k, rx in _KIND:
        if rx.search(t):
            return k
    return "set"


def classify(item, today):
    """-> ('now' | 'soon' | 'other', date ou None) ; 'now' = sortie le jour du communiqué"""
    t = f"{item['title']} {item['text']}"
    if _NOW.search(t):
        d = item.get("day")
        return "now", ({"value": d.isoformat(), "precision": "day", "label": None} if d else None)
    if _SOON.search(t):
        return "soon", release_date(item)
    return "other", None


def fetch(state, timeout=30):
    """Une requête au fil. state = auto.json["rss"] (etag, lastModified) -> (statut, octets, en-têtes utiles).
    statut 304 : rien de nouveau. Lève FeedError (réseau, 4xx/5xx) : jamais de nouvel essai (un passage par jour)."""
    import urllib.error
    import urllib.request
    import gzip
    h = {"User-Agent": UA, "Accept-Encoding": "gzip", "Accept": "application/rss+xml, application/xml;q=0.9"}
    if state.get("etag"):
        h["If-None-Match"] = state["etag"]
    if state.get("lastModified"):
        h["If-Modified-Since"] = state["lastModified"]
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, headers=h), timeout=timeout) as r:
            body = r.read()
            if (r.headers.get("Content-Encoding") or "").lower() == "gzip" or body[:2] == b"\x1f\x8b":
                body = gzip.decompress(body)
            return r.status, body, {"etag": r.headers.get("ETag"), "lastModified": r.headers.get("Last-Modified")}
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, b"", {}
        raise FeedError(f"fil RSS : HTTP {e.code}") from None
    except Exception as e:  # délai, connexion, gzip tronqué
        raise FeedError(f"fil RSS injoignable ({e})") from None


def is_today_or_later(d, today):
    lo, hi = frdate.bounds(d)
    return bool(hi and hi >= today)


__all__ = ["URL", "FeedError", "parse", "relevant", "product_name", "release_date", "kind_of", "classify", "fetch", "sha",
           "is_today_or_later", "date"]
