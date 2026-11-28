"""Fabrique les petites copies de test du calendrier (tools/tests/calendar_test.py) à partir des vrais fichiers du
cache des cotes (.cache/mk/cm/, catalogue et guide du 26/11/2026) et de data/market/cm-map.json, data/sets.json.
Rien n'est téléchargé. À relancer seulement pour changer le jeu de test :

    python -P tools/calendar/fixtures/make_fixtures.py

Écrit tools/calendar/fixtures/mk/cm/{products_nonsingles_6,price_guide_6}.json, cm-map.json et sets.json : environ
90 produits choisis pour couvrir chaque règle (extension à venir Flowing Fists, gammes asiatiques Aura Storm et
CSV…C, produits américains Valentine's et Costco, extension « fourre-tout » 6231, Règne Delta sortie, boosters
sleeved d'anciennes séries ajoutés le 25/11, vieux produits).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
CACHE = os.path.join(ROOT, ".cache", "mk", "cm")
EXPS_ALL = {6974, 6978, 6968, 6963, 6932}                  # toutes leurs lignes
EXPS_RECENT = {6231: "2026-09-01", 6601: "2026-10-01"}       # ajouts récents seulement
IDS = {
    903944, 903945, 903946, 903948, 903949, 903954, 903955, 903956, 903957, 903958, 920176, 921361, 922985, 924030,  # Règne Delta
    895575, 895577,                                           # coffrets 30ᵉ Anniversaire (vente Fnac)
    926221, 926219, 926194,                                   # boosters sleeved d'anciennes séries (25/11)
    924176,                                                   # Costco (Héros Transcendants)
    918513, 918518, 917549,                                   # gammes chinoises
    924065,                                                   # « Epic Collection » rangée dans EX Émeraude
    271439,                                                   # Phantom Forces Booster (2007-01-01)
}


def main():
    ns = json.load(open(os.path.join(CACHE, "products_nonsingles_6.json"), encoding="utf8"))
    pg = json.load(open(os.path.join(CACHE, "price_guide_6.json"), encoding="utf8"))
    keep = []
    for p in ns["products"]:
        e, d = p["idExpansion"], p["dateAdded"][:10]
        if p["idProduct"] in IDS or e in EXPS_ALL or (e in EXPS_RECENT and d >= EXPS_RECENT[e]):
            keep.append(p)
    ids = {p["idProduct"] for p in keep}
    exps = {p["idExpansion"] for p in keep}
    rows = [r for r in pg["priceGuides"] if r.get("idProduct") in ids]
    out = os.path.join(HERE, "mk", "cm")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "products_nonsingles_6.json"), "w", encoding="utf8", newline="\n") as f:
        json.dump({"version": 1, "createdAt": ns["createdAt"], "products": keep}, f, ensure_ascii=False, indent=0)
    with open(os.path.join(out, "price_guide_6.json"), "w", encoding="utf8", newline="\n") as f:
        json.dump({"version": 1, "createdAt": pg["createdAt"], "priceGuides": rows}, f, ensure_ascii=False, indent=0)
    cm = json.load(open(os.path.join(ROOT, "data", "market", "cm-map.json"), encoding="utf8"))
    sub_exps = {k: v for k, v in cm["exps"].items() if int(k) in exps}
    sub = {"v": 1, "exps": sub_exps, "asia": {k: v for k, v in cm.get("asia", {}).items() if int(k) in exps},
           "sets": {s: cm["sets"][s] for s in sub_exps.values() if s in cm["sets"]}, "species": {}}
    with open(os.path.join(HERE, "cm-map.json"), "w", encoding="utf8", newline="\n") as f:
        json.dump(sub, f, ensure_ascii=False, indent=0)
    sets = json.load(open(os.path.join(ROOT, "data", "sets.json"), encoding="utf8"))
    sids = set(sub_exps.values())
    with open(os.path.join(HERE, "sets.json"), "w", encoding="utf8", newline="\n") as f:
        json.dump({"v": 1, "sets": [s for s in sets["sets"] if s["id"] in sids]}, f, ensure_ascii=False, indent=0)
    print(f"{len(keep)} produits, {len(rows)} lignes de prix, {len(exps)} extensions, {len(sids)} séries")


if __name__ == "__main__":
    main()
