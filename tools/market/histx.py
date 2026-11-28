"""Historique complémentaire du scellé : data/market/histx/<fichier>.json (SPEC-ETAPE1 §4.4), ajouté chaque jour
depuis novembre 2026, sans reconstitution du passé :
  {"d":["2026-11-26",…],"a1":{"<idProduct>":[centimes|null,…]},"av":{…},"lo":{…}}
- a1 = moyenne des ventes de la veille (avg1), av = prix de vente moyen (avg), lo = offre la moins chère (low) :
  champs de base du guide (jamais -holo), bruts (sans la garde de plausibilité du catalogue), en centimes ; 0,02 EUR
  (plancher de Cardmarket) = null. Le guide ne donne aujourd'hui ni avg1 ni avg7 ni avg30 pour le scellé (0 produit
  sur 3 061 au 26/11/2026) : a1 reste vide tant que Cardmarket ne les publie pas, av garde le prix moyen ;
- même répartition que hist/ : un produit a le même nom de fichier dans les deux dossiers ; un produit sans fichier
  d'historique (jamais de prix) n'a pas de colonne ;
- un point par jour de guide (date = createdAt) : relire le même guide remplace les valeurs de son jour (fichiers
  identiques), un guide d'un jour plus ancien que le dernier enregistré n'ajoute rien (jamais de point dans le passé) ;
- d d'un fichier = les jours où l'un de ses produits a une valeur ; une colonne sans aucune valeur n'est pas écrite
  (lecteur : colonne absente = que des null) ;
- points quotidiens gardés 400 jours (les plus anciens sont retirés ; un compactage pourra les remplacer plus tard) ;
- un produit sorti du catalogue garde ses colonnes. Bibliothèque standard uniquement.
"""
import os
import re
from collections import defaultdict
from datetime import date, timedelta

from .util import num, read_json, write_json

FIELDS = (("a1", "avg1"), ("av", "avg"), ("lo", "low"))
FLOOR = 0.02
KEEP_DAYS = 400
SHARD_RX = re.compile(r"^[0-9a-z-]+$")
DAY_RX = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def cents(v):
    v = num(v)
    return int(round(v * 100)) if v is not None and v > FLOOR else None


class HistX:
    def __init__(self, folder):
        self.folder = folder
        self.cols = {f: defaultdict(dict) for f, _ in FIELDS}   # champ -> id -> {jour: centimes}
        self.shard = {}                                         # id -> nom du fichier
        self.loaded = set()
        self.days = set()                                       # jours enregistrés (tous fichiers)
        if not os.path.isdir(folder):
            return
        for fn in sorted(os.listdir(folder)):
            if not fn.endswith(".json") or not SHARD_RX.match(fn[:-5]):
                continue
            h = read_json(os.path.join(folder, fn))
            if not isinstance(h, dict) or not isinstance(h.get("d"), list):
                raise ValueError(f"histx illisible : {fn}")  # on ne réécrit rien plutôt que de perdre des données
            name = fn[:-5]
            self.loaded.add(name)
            d = h["d"]
            if not all(isinstance(x, str) and DAY_RX.match(x) for x in d):
                raise ValueError(f"histx : dates illisibles dans {fn}")
            self.days.update(d)
            for f, _ in FIELDS:
                block = h.get(f) or {}
                if not isinstance(block, dict):
                    raise ValueError(f"histx incohérent : {fn} / {f}")
                for pid, col in block.items():
                    if not isinstance(col, list) or len(col) != len(d):
                        raise ValueError(f"histx incohérent : {fn} / {f} / {pid}")
                    self.shard.setdefault(pid, name)
                    s = self.cols[f][pid]
                    for x, v in zip(d, col):
                        if isinstance(v, int) and v > FLOOR * 100:
                            s[x] = v

    def last_day(self):
        return max(self.days) if self.days else None

    def record(self, day, rows, shards):
        """Valeurs du guide du jour `day`. rows = {idProduct (int): ligne du guide} ; shards = {id (str): fichier
        d'historique ou None}. -> nombre de valeurs, ou None si le jour est plus ancien que le dernier enregistré."""
        last = self.last_day()
        if last and day < last:
            return None
        n = 0
        for pid, sh in shards.items():
            pid = str(pid)
            if not sh:
                continue
            g = rows.get(int(pid)) if pid.isdigit() else None
            g = g or {}
            for f, src in FIELDS:
                v = cents(g.get(src))
                s = self.cols[f].get(pid)
                if v is not None:
                    self.cols[f][pid][day] = v
                    self.shard.setdefault(pid, sh)
                    n += 1
                elif s and day in s:
                    del s[day]  # même jour relu : la valeur disparue est retirée
        self.days.add(day)
        return n

    def prune(self, keep=KEEP_DAYS):
        """Retire les jours de plus de `keep` jours avant le dernier enregistré."""
        last = self.last_day()
        if not last:
            return 0
        cut = (date.fromisoformat(last) - timedelta(days=keep - 1)).isoformat()
        old = {d for d in self.days if d < cut}
        if not old:
            return 0
        self.days -= old
        for f, _ in FIELDS:
            for s in self.cols[f].values():
                for d in old & set(s):
                    del s[d]
        return len(old)

    def files(self):
        by = defaultdict(set)
        for f, _ in FIELDS:
            for pid, s in self.cols[f].items():
                if s and pid in self.shard:
                    by[self.shard[pid]].add(pid)
        out = {}
        key = lambda x: int(x) if x.isdigit() else x  # noqa: E731
        for sh, pids in by.items():
            days = sorted({d for f, _ in FIELDS for pid in pids for d in self.cols[f].get(pid, {})})
            idx = {d: i for i, d in enumerate(days)}
            h = {"d": days}
            for f, _ in FIELDS:
                block = {}
                for pid in sorted(pids, key=key):
                    s = self.cols[f].get(pid)
                    if not s:
                        continue
                    col = [None] * len(days)
                    for d, v in s.items():
                        col[idx[d]] = v
                    block[pid] = col
                h[f] = block
            out[sh] = h
        return out

    def prepare(self):
        """-> ({nom: contenu, ou None pour un fichier à supprimer}, nombre de fichiers)."""
        files = self.files()
        out = {name: None for name in sorted(self.loaded - set(files))}
        for name, h in sorted(files.items()):
            if read_json(os.path.join(self.folder, name + ".json")) != h:
                out[name] = h
        return out, len(files)

    def commit(self, changed):
        os.makedirs(self.folder, exist_ok=True)
        for name, h in changed.items():
            path = os.path.join(self.folder, name + ".json")
            if h is None:
                if os.path.exists(path):
                    os.remove(path)
            else:
                write_json(path, h, sort=False)

    def products(self):
        return len({pid for f, _ in FIELDS for pid, s in self.cols[f].items() if s})
