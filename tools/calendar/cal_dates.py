"""Dates écrites en français -> date du calendrier { value, precision, label } (SPEC-ETAPE1 §4.1).

precision : day ('2027-02-06') · month ('2027-02') · quarter ('2027-Q2') · year ('2027') · none (value None).
label : le texte d'origine quand la précision ne le dit pas seule (« printemps 2027 », « début 2027 », « fin janvier
2027 ») ; None sinon (l'appli écrit elle-même « 6 févr. 2027 », « février 2027 », « 2ᵉ trimestre 2027 »).
Saisons et approximations, rangées dans un trimestre pour le tri (le libellé reste celui du texte) :
  hiver AAAA -> T1, printemps -> T2, été -> T3, automne -> T4 ; début AAAA -> T1, mi-AAAA -> T2, fin AAAA -> T4 ;
  1er semestre -> T1, 2d semestre -> T3. « début / fin / courant <mois> AAAA » -> le mois, avec son libellé.
Sans année (« dès le 6 novembre »), l'année est déduite de la date de référence (le communiqué) : la première
occurrence qui ne tombe pas plus de 7 jours avant elle.
"""
import calendar
import re
import unicodedata
from datetime import date, timedelta

MONTHS = {
    "janvier": 1, "janv": 1, "jan": 1, "fevrier": 2, "fevr": 2, "fev": 2, "mars": 3, "avril": 4, "avr": 4, "mai": 5,
    "juin": 6, "juillet": 7, "juil": 7, "aout": 8, "septembre": 9, "sept": 9, "sep": 9, "octobre": 10, "oct": 10,
    "novembre": 11, "nov": 11, "decembre": 12, "dec": 12,
}
MONTH_NAMES = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
               "novembre", "décembre"]
SEASONS = {"hiver": 1, "printemps": 2, "ete": 3, "automne": 4}
_MON = r"(janvier|janv|jan|fevrier|fevr|fev|mars|avril|avr|mai|juin|juillet|juil|aout|septembre|sept|sep|octobre|oct|novembre|nov|decembre|dec)\.?"
_DAYNAME = r"(?:(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\s+)?"
_Y = r"((?:19|20)\d{2})"
_ORD = {"1er": 1, "1re": 1, "premier": 1, "premiere": 1, "1e": 1, "1": 1, "2e": 2, "2eme": 2, "2nd": 2, "2d": 2,
        "deuxieme": 2, "second": 2, "seconde": 2, "2": 2, "3e": 3, "3eme": 3, "troisieme": 3, "3": 3, "4e": 4,
        "4eme": 4, "quatrieme": 4, "dernier": 4, "4": 4}
_ORDX = r"(1er|1re|premier|premiere|1e|2e|2eme|2nd|2d|deuxieme|second|seconde|3e|3eme|troisieme|4e|4eme|quatrieme|dernier|[1-4])"


def fold(s):
    """minuscules sans accents, espaces simples ; « 2ᵉ » -> « 2e », « 1ᵉʳ » -> « 1er » (positions gardées à peu près)."""
    s = str(s or "").replace("ᵉʳ", "er").replace("ᵉ", "e").replace("ʳ", "r").replace("ᵈ", "d")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[   \s]+", " ", s)
    return s.replace("’", "'")


def _ok_day(y, m, d):
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _infer_year(m, d, ref):
    """première occurrence du jour d/m qui ne tombe pas plus de 7 jours avant ref"""
    if not ref:
        return None
    for y in (ref.year, ref.year + 1):
        x = _ok_day(y, m, d)
        if x and x >= ref - timedelta(days=7):
            return x
    return None


def _q(y, n):
    return f"{y}-Q{n}"


# motifs, dans l'ordre (le plus précis d'abord) ; chacun -> fonction(m, ref) -> dict ou None
def _day_numeric(m, ref):
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    x = _ok_day(y, mo, d)
    return {"value": x.isoformat(), "precision": "day", "label": None} if x else None


def _day_named(m, ref):
    d = 1 if m.group(1) in ("1er", "1re") else int(m.group(1))
    mo = MONTHS[m.group(2)]
    if m.group(3):
        x = _ok_day(int(m.group(3)), mo, d)
    else:
        x = _infer_year(mo, d, ref)
    return {"value": x.isoformat(), "precision": "day", "label": None} if x else None


def _month_approx(m, ref):
    word, mo, y = m.group(1), MONTHS[m.group(2)], int(m.group(3))
    label = None
    if word in ("debut", "fin", "mi", "mi-", "courant", "milieu", "fin du mois de", "debut du mois de"):
        w = {"mi-": "mi", "milieu": "mi", "fin du mois de": "fin", "debut du mois de": "début"}.get(word, word)
        w = {"debut": "début"}.get(w, w)
        label = f"{w}-{MONTH_NAMES[mo]} {y}" if w == "mi" else f"{w} {MONTH_NAMES[mo]} {y}"
    return {"value": f"{y}-{mo:02d}", "precision": "month", "label": label}


def _month(m, ref):
    mo, y = MONTHS[m.group(1)], int(m.group(2))
    return {"value": f"{y}-{mo:02d}", "precision": "month", "label": None}


def _quarter(m, ref):
    n, y = _ORD[m.group(1)], int(m.group(2))
    return {"value": _q(y, n), "precision": "quarter", "label": None}


def _quarter_code(m, ref):
    return {"value": _q(int(m.group(2)), int(m.group(1))), "precision": "quarter", "label": None}


def _semester(m, ref):
    n, y = _ORD[m.group(1)], int(m.group(2))
    if n not in (1, 2):
        return None
    return {"value": _q(y, 1 if n == 1 else 3), "precision": "quarter",
            "label": f"{'1er' if n == 1 else '2d'} semestre {y}"}


def _season(m, ref):
    s, y = m.group(1), int(m.group(2))
    name = {"ete": "été"}.get(s, s)
    return {"value": _q(y, SEASONS[s]), "precision": "quarter", "label": f"{name} {y}"}


def _year_approx(m, ref):
    w, y = m.group(1), int(m.group(2))
    w = {"mi-": "mi", "milieu": "mi", "debut": "début", "courant": "courant"}.get(w, w)
    if w == "courant":
        return {"value": str(y), "precision": "year", "label": None}
    n = {"début": 1, "mi": 2, "fin": 4}[w]
    return {"value": _q(y, n), "precision": "quarter", "label": f"mi-{y}" if w == "mi" else f"{w} {y}"}


def _year(m, ref):
    return {"value": m.group(1), "precision": "year", "label": None}


PATTERNS = [
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/((?:19|20)\d{2})\b"), _day_numeric),
    (re.compile(r"\b" + _DAYNAME + r"(1er|1re|[0-3]?\d)\s+" + _MON + r"(?:\s+" + _Y + r")?(?![\w])"), _day_named),
    (re.compile(r"\b(debut du mois de|fin du mois de|debut|fin|mi-|mi|courant|milieu)\s*(?:de |d')?\s*" + _MON + r"\s+" + _Y + r"\b"), _month_approx),
    (re.compile(r"\b" + _MON + r"\s+" + _Y + r"\b"), _month),
    (re.compile(r"\b" + _ORDX + r"\s+trimestre\s+(?:de\s+|d')?" + _Y + r"\b"), _quarter),
    (re.compile(r"\b[tq]([1-4])\s+" + _Y + r"\b"), _quarter_code),
    (re.compile(r"\b" + _ORDX + r"\s+semestre\s+(?:de\s+|d')?" + _Y + r"\b"), _semester),
    (re.compile(r"\b(printemps|ete|automne|hiver)\s+(?:de\s+|d')?" + _Y + r"\b"), _season),
    (re.compile(r"\b(debut|fin|mi-|milieu|courant)\s*(?:de\s+|d')?(?:l'annee\s+)?" + _Y + r"\b"), _year_approx),
    (re.compile(r"(?<![\d/-])" + _Y + r"(?![\d/-])"), _year),
]
NONE_WORDS = re.compile(r"\b(a venir|inconnue?|non annoncee?|pas encore (connue?|annoncee?)|tba|tbd)\b")


def parse(text, ref=None):
    """Texte français -> { value, precision, label } ou None (aucune date lisible).
    ref : date de référence (datetime.date) pour une date sans année. Le premier motif trouvé dans l'ordre de
    précision l'emporte (un jour avant un mois, un mois avant une saison, une année seule en dernier)."""
    s = fold(text)
    if not s.strip():
        return None
    best = None
    for rx, fn in PATTERNS:
        m = rx.search(s)
        while m:
            out = fn(m, ref)
            if out:
                best = out
                break
            m = rx.search(s, m.end())
        if best:
            return best
    return None


def parse_or_none(text, ref=None):
    """Comme parse(), mais « date à venir » et assimilés donnent la date inconnue (precision none)."""
    if NONE_WORDS.search(fold(text)):
        return {"value": None, "precision": "none", "label": None}
    return parse(text, ref) or {"value": None, "precision": "none", "label": None}


# ---------- bornes et validation ----------
_VALID = {
    "day": re.compile(r"^\d{4}-\d{2}-\d{2}$"), "month": re.compile(r"^\d{4}-(0[1-9]|1[0-2])$"),
    "quarter": re.compile(r"^\d{4}-Q[1-4]$"), "year": re.compile(r"^\d{4}$"),
}


def valid(d):
    """date du calendrier bien formée ?"""
    if not isinstance(d, dict):
        return False
    p, v = d.get("precision"), d.get("value")
    if p == "none":
        return v is None
    rx = _VALID.get(p)
    if not rx or not isinstance(v, str) or not rx.match(v):
        return False
    if p == "day":
        try:
            date.fromisoformat(v)
        except ValueError:
            return False
    lab = d.get("label")
    return lab is None or isinstance(lab, str)


def bounds(d):
    """-> (premier jour possible, dernier jour possible) en date, ou (None, None) pour une date inconnue."""
    if not valid(d) or d["precision"] == "none":
        return None, None
    v, p = d["value"], d["precision"]
    if p == "day":
        x = date.fromisoformat(v)
        return x, x
    y = int(v[:4])
    if p == "month":
        mo = int(v[5:7])
        return date(y, mo, 1), date(y, mo, calendar.monthrange(y, mo)[1])
    if p == "quarter":
        q = int(v[-1])
        m0 = 3 * (q - 1) + 1
        return date(y, m0, 1), date(y, m0 + 2, calendar.monthrange(y, m0 + 2)[1])
    return date(y, 1, 1), date(y, 12, 31)


def sort_key(d):
    """clé de tri : le premier jour possible, la date inconnue en dernier ; à premier jour égal, la plus précise"""
    lo, hi = bounds(d)
    rank = {"day": 0, "month": 1, "quarter": 2, "year": 3}.get((d or {}).get("precision"), 4)
    return (0, lo.isoformat(), rank) if lo else (1, "", rank)


def label_fr(d):
    """libellé lisible (journal, agenda) ; l'appli a le sien (js/data/calendar.js dateLabel)"""
    if not valid(d) or d["precision"] == "none":
        return "date à venir"
    if d.get("label"):
        return d["label"]
    v, p = d["value"], d["precision"]
    if p == "day":
        x = date.fromisoformat(v)
        return f"{'1er' if x.day == 1 else x.day} {MONTH_NAMES[x.month]} {x.year}"
    if p == "month":
        return f"{MONTH_NAMES[int(v[5:7])]} {v[:4]}"
    if p == "quarter":
        q = int(v[-1])
        return f"{'1er' if q == 1 else f'{q}e'} trimestre {v[:4]}"
    return v
