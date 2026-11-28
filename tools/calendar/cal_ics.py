"""Fichier d'agenda calendar.ics (RFC 5545) : abonnement webcal:// (iPhone, Mac) ou Google Agenda.

- fins de ligne CRLF, lignes pliées à 75 octets (UTF-8, jamais au milieu d'un caractère), suite précédée d'une espace ;
- un évènement d'une journée (DTSTART;VALUE=DATE, DTEND = lendemain) par entrée datée au jour près, UID stable
  « <id>@cardex », DTSTAMP = jour de la dernière modification de l'entrée (le fichier ne change que si une entrée
  change) ;
- les sorties à venir et celles des 60 derniers jours ;
- SUMMARY en français, DESCRIPTION : statut, fiabilité, première source.
Le même format sert à « Ajouter à mon agenda » dans l'appli (js/data/calendar.js icsFor).
"""
from datetime import date, timedelta

import cal_dates as frdate

PRODID = "-//Cardex//Calendrier des sorties//FR"
CALNAME = "Cardex – sorties"
KEEP_PAST = 60
STATUS_FR = {"annonce": "annoncée", "precommande": "en précommande", "sorti": "sortie"}
CONF_FR = {"officiel": "annonce officielle", "revendeur": "d'après un revendeur", "rumeur": "rumeur, non confirmée",
           "marketplace": "vu sur Cardmarket"}


def escape(s):
    """TEXT (RFC 5545 §3.3.11) : \\ ; , et retours à la ligne"""
    return (str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n"))


def fold(line):
    """plie une ligne à 75 octets au plus (la suite commence par une espace, qui compte dans les 75)"""
    b = line.encode("utf-8")
    if len(b) <= 75:
        return line
    parts, cur, size, limit = [], [], 0, 75
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > limit:
            parts.append("".join(cur))
            cur, size, limit = [], 0, 74       # lignes suivantes : 1 octet pour l'espace
        cur.append(ch)
        size += n
    parts.append("".join(cur))
    return "\r\n ".join(parts)


def _d(s):
    return s.replace("-", "")


def event_lines(uid, day, summary, description, stamp, url=None, tentative=False):
    d = date.fromisoformat(day)
    out = ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{_d(stamp)}T000000Z", f"DTSTART;VALUE=DATE:{_d(day)}",
           f"DTEND;VALUE=DATE:{(d + timedelta(days=1)).strftime('%Y%m%d')}", f"SUMMARY:{escape(summary)}",
           f"DESCRIPTION:{escape(description)}", f"STATUS:{'TENTATIVE' if tentative else 'CONFIRMED'}",
           "TRANSP:TRANSPARENT"]
    if url:
        out.append(f"URL:{url}")
    out.append("END:VEVENT")
    return out


def describe(e, kids=()):
    st = STATUS_FR.get(e.get("status"), e.get("status") or "")
    conf = CONF_FR.get(e.get("confidence"), "")
    lines = [f"Statut : {st} · {conf}"]
    x = e.get("extraDates") or {}
    for k, lab in (("prerelease", "Avant-premières"), ("live", "JCC Pokémon Live"), ("end", "Jusqu'au")):
        if x.get(k):
            lines.append(f"{lab} : {frdate.label_fr({'value': x[k], 'precision': 'day', 'label': None})}")
    if kids:
        lines.append("Produits : " + ", ".join(k["name"].get("fr") or k["name"].get("en") or k["id"] for k in kids))
    src = (e.get("sources") or [{}])[0].get("url")
    if src:
        lines.append(f"Source : {src}")
    lines.append("Calendrier Cardex (dates indicatives, vérifie auprès du magasin).")
    return "\n".join(lines)


def events_of(entries, today):
    """[(uid, jour, titre, description, tampon, provisoire)] des entrées datées au jour près ; les produits d'une
    extension qui sortent le même jour qu'elle sont dans la description de l'extension."""
    by = {e["id"]: e for e in entries}
    kids = {}
    for e in entries:
        if e.get("parent") in by:
            kids.setdefault(e["parent"], []).append(e)
    lo = (today - timedelta(days=KEEP_PAST)).isoformat()
    out = []
    for e in entries:
        d = e.get("date") or {}
        if d.get("precision") != "day" or not d.get("value") or d["value"] < lo:
            continue
        p = by.get(e.get("parent"))
        if p and (p.get("date") or {}).get("value") == d["value"] and (p.get("date") or {}).get("precision") == "day":
            continue                                   # même jour que l'extension : déjà dans son évènement
        same = [k for k in kids.get(e["id"], []) if (k.get("date") or {}).get("value") == d["value"]]
        name = e["name"].get("fr") or e["name"].get("en") or e["id"]
        out.append((f"{e['id']}@cardex", d["value"], name, describe(e, same), e.get("updated") or d["value"],
                    e.get("confidence") in ("rumeur", "marketplace")))
        # avant-premières d'une extension sans entrée à part
        pre = (e.get("extraDates") or {}).get("prerelease")
        if pre and pre >= lo and not any(k.get("type") == "prerelease" for k in kids.get(e["id"], [])):
            out.append((f"{e['id']}.avant-premieres@cardex", pre, f"Avant-premières {name}", describe(e),
                        e.get("updated") or pre, e.get("confidence") in ("rumeur", "marketplace")))
    out.sort(key=lambda x: (x[1], x[0]))
    return out


def calendar_text(entries, today):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{escape(CALNAME)}",
             f"X-WR-CALDESC:{escape('Sorties du JCC Pokémon en France : extensions, coffrets, avant-premières (Cardex).')}",
             "REFRESH-INTERVAL;VALUE=DURATION:P1D", "X-PUBLISHED-TTL:P1D"]
    for uid, day, summary, desc, stamp, tent in events_of(entries, today):
        lines += event_lines(uid, day, summary, desc, stamp, tentative=tent)
    lines.append("END:VCALENDAR")
    return "".join(fold(l) + "\r\n" for l in lines)
