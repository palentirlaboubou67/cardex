"""Tests de tools/build_market.py et tools/market/ (bibliothèque standard ; Playwright pour les lecteurs JS) :

  python -P tools/market/test_market.py              tests unitaires + bout en bout hors ligne (cache .cache/mk/
                                                     requis) + lecteurs de js/data/sealed.js dans Chromium
  python -P tools/market/test_market.py --port 8813  port du serveur de test des lecteurs JS (défaut 8813)
  python -P tools/market/test_market.py --no-browser sans le test Chromium (sauté aussi sans Playwright)

Bout en bout : construit tout dans un dossier temporaire depuis le cache, puis vérifie qu'une source cassée
(guide tronqué) fait sortir en erreur sans rien modifier, et que l'historique ne reçoit qu'un point par guide.
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

from market import cmap, hist, histx, index, names, prices, sealed  # noqa: E402

PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8813
CACHE = os.path.join(ROOT, ".cache", "mk")

FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  ÉCHEC ") + msg)
    if not cond:
        FAILS.append(msg)


def test_prices():
    print("cotes des cartes")
    g = {"trend": 0.02, "avg7": 19.83, "avg30": 84.26, "avg1": 13.9, "low": 5.99}
    check(prices.card_values(g, 0)[0] == 1983, "tendance cassée remplacée par la moyenne 7 j (neo2-10)")
    g = {"trend": 0, "avg": None, "trend-holo": 1.63, "avg30-holo": 1.85, "avg7-holo": 1.33}
    check(prices.card_values(g, 3)[0] == 163, "produit séparé Master Ball lu dans les champs -holo")
    check(prices.card_values(g, 0) == [None, None, None, None, None] or prices.card_values(g, 0) is None,
          "champs de base vides : pas de prix inventé")
    g = {"trend": 1.21, "trend-holo": 0}
    check(prices.card_values(g, 2)[0] == 121, "Cosmo de type holo : champs de base")
    g = {"trend": None, "avg30": 2.5, "avg7": None}
    check(prices.card_values(g, 0)[0] == 250, "sans tendance : moyenne 30 j")
    st = prices.sane_trend
    check(st(1124.38, 9.99, 77.32, 571.18) == 77.32,
          "tendance confirmée par la seule moyenne 30 j, contredite par la veille et la semaine : médiane (ex5-94)")
    check(st(4.08, 0.05, 0.17, 2.27) == 0.17, "commune à 4,08 € de tendance, 0,17 € sur 7 j : 0,17 € (bw1-63)")
    check(st(100, 95, 15, 110) == 100, "une vente bon marché sur 7 jours ne remplace pas une tendance confirmée")
    check(st(5, None, 1, None) == 5, "une seule moyenne qui confirme : tendance gardée")
    g = {"trend": 3096.21, "avg7": 2900, "avg30": 3000}
    out, _ = prices.build({"cards": {"base1": {"4": {"holo": [1, 0], "firstEdition": [2, 2, 1]}}}},
                          {1: {"trend": 420.64}, 2: g}, "2026-11-26")
    e = out["base1"]["c"]["4"]
    check(len(e["holo"]) == 5 and e["firstEdition"][5:] == [1],
          "1re édition sur un produit qui sert aussi l'impression sans tampon : 6e valeur 1 (prix toutes éditions)")


def test_cmap():
    print("table Cardmarket : finitions et noms")

    def card(variants, rarity="Rare"):
        return {"variants": variants, "top": None, "rarity": rarity, "en": "X", "local": "1", "stage": None}

    def v(t, cm, foil=None, stamp=None):
        e = {"type": t, "thirdParty": {"cardmarket": cm}}
        if foil:
            e["foil"] = foil
        if stamp:
            e["stamp"] = stamp
        return e
    _, _, plan = cmap.plan_card(card([v("holo", 10), v("reverse", 11, "friendball"), v("reverse", 12, "energy")]))
    check(plan.get("reverse", [None])[0] == 12, "reverse : la reverse Énergie, pas la Copain Ball (me02.5-153)")
    _, _, plan = cmap.plan_card(card([v("holo", 20), v("normal", 21, stamp=["gym-challenge"])]))
    check("normal" not in plan, "normale qui n'existe que tamponnée : pas de prix « normale » (sv03-022)")
    _, _, plan = cmap.plan_card(card([v("normal", 30, stamp=["mcdonalds"]), v("holo", 31, stamp=["mcdonalds"])]))
    check(plan.get("normal", [None])[0] == 30 and plan.get("holo", [None])[0] == 31,
          "tampon commun à toute la série (McDonald's) : normale et holo cotées")
    _, _, plan = cmap.plan_card(card([v("normal", 40), v("reverse", 41, "pokeball")]))
    check("reverse" not in plan, "reverses seulement Poké Ball : pas de reverse simple inventée")
    check(cmap.card_key(cmap.tcgdex_name({"en": "Unit Energy GrassFireWater", "local": "137"}))
          in cmap.cm_keys("Unit Energy [GRW]"), "« Unit Energy GrassFireWater » = « Unit Energy [GRW] »")
    check(cmap.card_key(cmap.tcgdex_name({"en": "Fairy Charm Lightning", "local": "172"}))
          in cmap.cm_keys("Fairy Charm [L]"), "« Fairy Charm Lightning » = « Fairy Charm [L] »")
    check(cmap.card_key("Nidoran♀") in cmap.cm_keys("Nidoran &female; [Call for Family | Scratch]"),
          "Cardmarket « Nidoran &female; » = Nidoran♀")
    check(cmap.card_key("δ Rainbow Energy") in cmap.cm_keys("Rainbow Energy Delta"), "« δ Rainbow Energy »")


def test_sealed():
    print("scellé : types, langues, prix")
    k = sealed.kind
    check(k("Perfect Order Build & Battle Box Display", 1015) == "case", "présentoir de Boîtiers = carton")
    check(k("Celebrations Mini Tins: 8-Tin Display Box", 1014) == "case", "présentoir de Mini Tins = carton")
    check(k("Back to School 2023 Pencil Case", 1014) == "tin", "trousse métal = pokébox")
    check(k("151 Booster Bundle Display", 53) == "case", "présentoir de bundles = carton")
    check(k("Detective Pikachu: Charizard GX Case File", 1015) != "case", "Case File n'est pas un carton")
    check(k("Detective Pikachu On the Case Collection", 1015) != "case", "On the Case n'est pas un carton")
    check(k("Evolving Skies 6 Booster Box Case", 53) == "case", "carton de 6 displays")
    check(k("Paldean Fates Booster Box (18 Boosters)", 53) == "halfbox", "demi-display")
    check(k("Fall 2016 Collector Chest", 1014) == "coffret", "coffre de collection = coffret")
    check(sealed.lang_hint("Trick or Trade BOOster Bundle (120 Packs)") == "int", "Trick or Trade = international")
    check(sealed.lang_hint("Mario Pikachu Special Box") == "ja", "Special Box (Pokémon Center Japon) = japonais")
    check(sealed.lang_hint('WCD 2025: Yuya Okita "JP Raging Bolt"') == "int", "deck des Mondiaux = international")
    check(sealed.lang_hint("Korean Terastal Festival ex Binder Set") == "ko", "coréen dans une extension japonaise")
    eur, low = sealed.sealed_price({"trend": 2239.24, "avg": 2103, "low": 100000})
    check(eur == 2239.24 and low is None, "Phantom Forces : « dès 100 000 € » masqué")
    eur, low = sealed.sealed_price({"trend": None, "avg": 12.5, "low": 10})
    check(eur == 12.5 and low == 10, "sans tendance : moyenne de vente confirmée par l'offre")
    eur, low = sealed.sealed_price({"trend": 0, "avg": None, "low": 5, "trend-holo": 3.93})
    check(eur is None and low is None, "jamais les champs -holo pour le scellé")
    sp = sealed.sealed_price
    check(sp({"trend": 0.02, "avg": None, "low": None})[0] is None, "tendance 0,02 € (plancher) : pas de prix")
    check(sp({"trend": 0.02, "avg": 69.95, "low": None})[0] is None,
          "plancher + moyenne seule non confirmée (display EX Émeraude à 69,95 €) : pas de prix")
    check(sp({"trend": 0.02, "avg": 1.91, "low": 0.99})[0] == 1.91, "plancher + moyenne confirmée par l'offre : moyenne")
    check(sp({"trend": 24261, "avg": 150, "low": None})[0] == 24261,
          "pas de garde tendance/moyenne générale (display Collection Légendaire 24 261 €)")
    check(sp({"trend": 43.41, "avg": 1.27, "low": 0.6}, "booster", "2026-05-22")[0] == 1.27,
          "pic d'un booster récent (fun pack à 43,41 €) : moyenne")
    check(sp({"trend": 447.47, "avg": 839.96, "low": 1.7}, "booster", "2022-09-09")[0] is None,
          "pic d'un booster récent, moyenne aussi aberrante : pas de prix")
    check(sp({"trend": 7.15, "avg": 6.53, "low": 2}, "booster", "2025-09-26")[0] == 7.15,
          "booster récent sans pic : tendance")
    check(sp({"trend": 2.01, "avg": 1.87, "low": 0.4}, "booster", "2025-03-28")[0] == 2.01,
          "petit écart (2,01 € pour 0,40 € d'offre) : tendance gardée")
    check(sp({"trend": 182.82, "avg": 200, "low": 9.95}, "booster", "2008-11-01")[0] == 182.82,
          "booster ancien (offre la moins chère peu fiable) : tendance gardée")
    check(sp({"trend": 5292.92, "avg": 100, "low": 250}, "coffret", None)[0] == 5292.92,
          "coffret Mario Pikachu : tendance gardée")
    check(sealed.lang_hint("High-Class Deck Double Box: Gengar VMAX & Inteleon VMAX") == "ja",
          "High Class Deck = japonais (même dans l'extension 1645)")
    check(sealed.lang_hint("Silver Lance & Jet Black Spirit Expansion Pack Special Edition") == "ja",
          "Silver Lance / Jet-Black Spirit = japonais")
    check(sealed.lang_hint("Crimson Invasion Booster Box") is None, "Crimson Invasion reste sans indice (série internationale)")


def test_names():
    print("noms français")
    sp = {"Charizard": "Dracaufeu", "Iron Leaves": "Vert-de-Fer", "Milotic": "Milobellus", "Pikachu": "Pikachu",
          "Zekrom": "Zekrom", "Vulpix": "Goupix", "Gyarados": "Léviator", "Magikarp": "Magicarpe", "Moltres": "Sulfura",
          "Garchomp": "Carchacrok", "Palkia": "Palkia", "Gengar": "Ectoplasma", "Crobat": "Nostenfer",
          "Victini": "Victini"}
    sets = {"sv03.5": ("151", "151"), "sv05": ("Forces Temporelles", "Temporal Forces"),
            "swsh2": ("Clash des Rebelles", "Rebel Clash"), "bw8": ("Tempète Plasma", "Plasma Storm"),
            "swsh3.5": ("La Voie du Maître", "Champion's Path"), "hgss1": ("HeartGold SoulSilver", "HeartGold SoulSilver")}
    n = names.Namer(sp, sets)
    cases = [
        (("151 Elite Trainer Box", "etb", "sv03.5"), "Coffret Dresseur d'Élite – 151"),
        (("Temporal Forces Iron Leaves Elite Trainer Box", "etb", "sv05"),
         "Coffret Dresseur d'Élite – Forces Temporelles (Vert-de-Fer)"),
        (("Rebel Clash Booster (6 Cards)", "booster", "swsh2"), "Booster (6 cartes) – Clash des Rebelles"),
        (("Kanto Power Mini Tins: Charizard Empty Tin", "tin", None), "Mini Tin Dracaufeu (Kanto Power, vide)"),
        (("Champion’s Path: Stow-on-Side Special Pin Collection", "coffret", "swsh3.5"),
         "Coffret pin's – La Voie du Maître (Stow-on-Side)"),
        (("Plasma Storm: Plasma Claw Theme Deck", "deck", "bw8"), "Deck à thème – Tempête Plasma (Plasma Claw)"),
        (("151 10 Elite Trainer Box Case", "case", "sv03.5"), "Carton de 10 Coffrets Dresseur d'Élite – 151"),
        (("2007 Spring Collector's Tins: Milotic Tin (North American)", "tin", None),
         "Pokébox de collection Milobellus (printemps 2007, version nord-américaine)"),
        (("HeartGold & SoulSilver Booster Box", "box", "hgss1"), "Display – HeartGold SoulSilver"),
        (("Tag Team Tins: Pikachu & Zekrom GX Tin", "tin", None), "Pokébox Pikachu et Zekrom-GX (Tag Team)"),
        (("Pokémon Card 151 Booster Box Case", "case", None, True), "Carton de displays – Pokémon Card 151"),
        (("Pokémon Card Gym Promo MEGA Vol. 2 Booster (1 Card)", "booster", None, True),
         "Booster (1 carte) – Pokémon Card Gym Promo MEGA Vol. 2"),
        (("EX Deck Tins: Fire Red and Leaf Green Tin", "tin", None), "Pokébox Rouge Feu et Vert Feuille (EX Deck)"),
        (("Legendary Battle Deck: Moltres", "deck", None), "Deck de combat légendaire Sulfura"),
        (("Garchomp vs Charizard SP Deck Kit", "deck", None), "Kit de decks SP Carchacrok contre Dracaufeu"),
        (("Cyrus / Klara Premium Tournament Collection Display", "case", None),
         "Présentoir de coffrets Premium Tournoi Cyrus / Klara"),
        (("Origin Forme Palkia VSTAR Premium Collection", "coffret", None), "Coffret Premium Palkia Originel VSTAR"),
        (("30th Celebration Charizard Collector’s Figure Box", "coffret", None, True),
         "Coffret 30th Celebration Dracaufeu Collector's Figure"),
        (("The Glory of Team Rocket Collector's Set", "coffret", None, True), "Coffret The Glory of Team Rocket Collector's Set"),
        (("MEGA Starter Set Mega Gengar ex", "deck", None, True), "Set de démarrage Méga-Ectoplasma-ex (MEGA)"),
        (("Fire Charizard GX Deck", "deck", None, True), "Deck Dracaufeu-GX (type Feu)"),
        (("Shiny Star V: Crobat V Shiny Box", "coffret", None, True), "Coffret Nostenfer V chromatique (Shiny Star V)"),
        (("Black & White Victini Box", "coffret", None), "Coffret Noir et Blanc Victini"),
    ]
    for args, want in cases:
        got = n.name(args[0], args[1], args[2], asia=len(args) > 3)
        check(got == want, f"{args[0]!r} -> {got!r}" + ("" if got == want else f" (attendu {want!r})"))
    check(n.set_fr("bw8") == "Tempête Plasma", "faute TCGdex « Tempète » corrigée")


def test_hist():
    print("historique")
    d = tempfile.mkdtemp(prefix="mk-hist-")
    try:
        H = hist.History(d)
        for day, v in (("2024-12-30", 100), ("2026-11-01", 200), ("2026-11-02", 200), ("2026-11-03", 210),
                       ("2026-11-04", 210), ("2026-11-25", 210)):
            H.add(day, {"1": v, "2": v * 2})
        H.add("2026-11-25", {"3": 999})
        H.assign({"1": (100, "box"), "2": (100, "etb"), "3": (200, "tin"), "4": (200, "tin")})
        check(H.shard == {"1": "100", "2": "100", "3": "200"}, "fichiers par extension, rien pour un produit sans prix")
        H.compact(date(2026, 11, 25))
        files, n = H.prepare()
        H.commit(files)
        h = json.load(open(os.path.join(d, "100.json"), encoding="utf8"))
        check(h["d"][0] == "2024-12-30" and h["p"]["1"][-1] == 210, "points gardés, dernier point du jour")
        s = hist.summary(H.points("1"), date(2026, 11, 25))
        check(s["chg"] == "2026-11-03", f"date depuis laquelle le prix ne bouge pas : {s['chg']}")
        check(s["first"] == 1.0 and s["since"] == "2024-12-30" and s["max"] == 2.1, "premier prix, date, maximum")
        check(s["c7"] is None, "pas de variation 7 j sans point à ±2 jours")
        # le même jour relu deux fois : un seul point
        H2 = hist.History(d)
        H2.add("2026-11-25", {"1": 210})
        files, _ = H2.prepare()
        check(not files, "relire le même guide ne modifie rien")
        # compactage hebdomadaire : rien ne se perd
        H3 = hist.History(tempfile.mkdtemp(prefix="mk-hist-"))
        H3.add("2025-06-02", {"9": 50})          # lundi
        H3.add("2025-06-04", {"9": 60, "8": 70})  # même semaine : « 8 » n'a qu'un point
        H3.assign({"9": (5, "box"), "8": (5, "box")})
        H3.compact(date(2026, 11, 25))
        check(H3.points("8") == [("2025-06-02", 70)] and H3.points("9") == [("2025-06-02", 50)],
              "compactage : un point par semaine, valeur de chaque produit gardée")
        # valeurs fausses : 0,02 € jamais relu, jour recalculé (correction), colonne retirée si tout était faux
        d5 = tempfile.mkdtemp(prefix="mk-hist-")
        with open(os.path.join(d5, "7.json"), "w", encoding="utf8") as f:
            json.dump({"d": ["2026-11-01", "2026-11-02"], "p": {"70": [2, 2], "71": [2, 500], "72": [4300, 120]}}, f)
        with open(os.path.join(d5, "8.json"), "w", encoding="utf8") as f:
            json.dump({"d": ["2026-11-01"], "p": {"80": [2]}}, f)
        H5 = hist.History(d5)
        check(H5.points("71") == [("2026-11-02", 500)] and not H5.points("70"), "0,02 € n'est jamais relu")
        H5.set_day("2026-11-01", {"72": 130}, ["70", "71", "72"])
        H5.set_day("2026-11-02", {}, ["72"])
        check(H5.points("72") == [("2026-11-01", 130)], "jour recalculé : valeur remplacée ou retirée")
        H5.compact(date(2026, 11, 25))
        files, _ = H5.prepare()
        H5.commit(files)
        h5 = json.load(open(os.path.join(d5, "7.json"), encoding="utf8"))
        check(set(h5["p"]) == {"71", "72"} and not os.path.exists(os.path.join(d5, "8.json")),
              "colonne et fichier qui n'avaient que des valeurs fausses retirés, rien d'autre")
        check(H5.shard_of("70") is None and H5.shard_of("71") == "7", "fichier d'historique seulement avec des points")
        s5 = hist.summary([("2026-10-01", 2), ("2026-11-24", 100), ("2026-11-25", 110)], date(2026, 11, 25))
        check(s5["first"] == 1.0 and s5["since"] == "2026-11-24", "variations : jamais le plancher comme base")
        shutil.rmtree(d5, ignore_errors=True)
        # ne rétrécit jamais
        H4 = hist.History(d)
        H4.series["2"] = {}
        try:
            H4.prepare()
            check(False, "un fichier qui perdrait un produit est refusé")
        except ValueError:
            check(True, "un fichier qui perdrait un produit est refusé")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_boosters():
    print("nombre de boosters (nb) sur de vrais noms du catalogue Cardmarket")
    path = os.path.join(CACHE, "cm", "products_nonsingles_6.json")
    if not os.path.exists(path):
        print("  (cache absent : test ignoré)")
        return
    with open(path, encoding="utf8") as f:
        prods = {p["name"]: p for p in json.load(f)["products"]}
    # (nom exact, langue, date de sortie de la série, série) -> attendu
    cases = [
        ("Delta Reign Booster Box", "int", "2026-11-06", "me06", 36),
        ("Delta Reign Booster Box (18 Boosters)", "int", "2026-11-06", "me06", 18),
        ("Delta Reign Elite Trainer Box", "int", "2026-11-06", "me06", 9),
        ("Delta Reign Pokémon Center Elite Trainer Box", "int", "2026-11-06", "me06", None),
        ("Delta Reign Booster Bundle", "int", "2026-11-06", "me06", 6),
        ("Delta Reign: Seel 3-Pack Blister", "int", "2026-11-06", "me06", 3),
        ("Delta Reign: Delphox Premium Checklane Blister", "int", "2026-11-06", "me06", None),
        ("151 Elite Trainer Box", "int", "2023-09-22", "sv03.5", 9),
        ("Evolving Skies Elite Trainer Box [SEGV]", "int", "2021-08-27", "swsh7", 8),
        ("Hidden Fates Elite Trainer Box", "int", "2019-08-23", "sm115", 10),
        ("Shining Legends Elite Trainer Box", "int", "2017-10-06", "sm3.5", None),
        ("Battle Styles: Empty Elite Trainer Box (Rapid Strike)", "int", "2021-03-19", "swsh5", None),
        ("Sword & Shield Elite Trainer Box Plus: Zacian", "int", None, None, None),
        ("Journey Together Enhanced Booster Box", "int", "2025-03-28", "sv09", None),
        ("Darkness Ablaze Bonus Pack Display", "int", "2020-08-14", "swsh3", None),
        ("Base Set Booster Box", "int", "1999-01-09", "base1", 36),
        ("Trick or Trade BOOster Bundle", "int", None, None, None),
        ("Trick or Trade BOOster Bundle (120 Packs)", "int", None, None, None),
        ("Black Bolt & White Flare: Unova Eelektross Mini Tin", "int", None, None, 2),
        ("Kanto Power Mini Tins: Charizard Empty Tin", "int", None, None, None),
        ("Kanto Power Mini Tin 5-Pack Box", "int", None, None, None),
        ("Lost Origin: 2-Pack Klappblister", "int", "2022-09-09", "swsh11", 2),
        ("Unified Minds: Umbreon Stage 1 Blister", "int", "2019-08-02", "sm11", None),
        ("Phantom Forces Booster", "int", "2014-11-05", "xy4", 1),
        ("Supreme Victors Sampling Pack (3 Cards)", "int", "2009-08-19", "pl3", None),
        ("Storm Emeralda Booster Box", "ja", "2026-07-31", None, None),
    ]
    for name, lang, rel, sid, want in cases:
        p = prods.get(name)
        if not p:
            check(False, f"produit absent du catalogue en cache : {name!r}")
            continue
        k = sealed.kind(p["name"], p["idCategory"])
        got = sealed.boosters(p["name"], k, lang, rel, sid)
        check(got == want, f"{name!r} ({k}) -> {got}" + ("" if got == want else f" (attendu {want})"))
    # règles par nom, tout le catalogue : blisters « N-Pack » = N, jamais de « Stage 1 » compté
    bl = [(p["name"], sealed.boosters(p["name"], "blister")) for p in prods.values()
          if sealed.kind(p["name"], p["idCategory"]) == "blister"]
    bad = [n for n, v in bl if ("-pack" in n.lower()) != (v is not None)]
    check(not bad, f"blisters : nb seulement quand le nom dit « N-Pack » ({len(bl)} blisters) {bad[:3]}")
    check(sealed.first_seen({"dateAdded": "2026-11-19 10:02:33"}) == "2026-11-19"
          and sealed.first_seen({"dateAdded": None}) is None and sealed.first_seen({}) is None,
          "fs = dateAdded (AAAA-MM-JJ), sinon null")


def test_index():
    print("indice du scellé par ère")
    # chaînage sur un historique synthétique
    d0, d1, d2, d3 = "2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"
    series = {"1": {d0: 1000, d1: 1100, d2: 1210, d3: 1331},     # +10 % par jour
              "2": {d0: 2000, d1: 2000 * 0.9, d2: 1800},         # -10 %, puis stable (pas figé : 1 jour)
              "3": {d1: 500, d2: 600, d3: 660}}                  # entre au 2e jour
    s = index.chain(series, ["1", "2", "3"])
    g1 = 100 * math.sqrt(1.1 * 0.9)
    g2 = g1 * (1.1 * 1.0 * 1.2) ** (1 / 3)
    g3 = g2 * (1.1 * 1.1) ** 0.5
    check(s["d"] == [d0, d1, d2, d3] and s["v"][0] == 100.0, "base 100 à la première date")
    check([round(x, 2) for x in (g1, g2, g3)] == s["v"][1:],
          f"chaînage géométrique des produits cotés aux deux dates : {s['v']} (attendu {[round(x, 2) for x in (g1, g2, g3)]})")
    check(s["n"] == [2, 2, 3, 2], f"n = produits comptés à chaque date : {s['n']}")
    # cote figée : inchangée depuis plus de 30 jours à la date -> écartée (et pas avant)
    fr = {"1": {"2026-01-01": 100, "2026-01-20": 110, "2026-02-15": 121},
          "2": {"2026-01-01": 500, "2026-01-20": 500, "2026-02-15": 500}}
    s = index.chain(fr, ["1", "2"])
    check(s["n"] == [2, 2, 1], f"cote figée depuis plus de 30 jours écartée à cette date seulement : n = {s['n']}")
    check(s["v"][2] == round(100 * math.sqrt(1.1) * 1.1, 2), "sans la cote figée, l'indice suit les autres produits")
    # rapport aberrant (vente isolée) : écarté ; aucun rapport utilisable : l'indice garde son niveau
    ab = {"1": {"2026-03-01": 100, "2026-03-02": 102}, "2": {"2026-03-01": 1000000, "2026-03-02": 9999}}
    s = index.chain(ab, ["1", "2"])
    check(s["n"] == [2, 1] and s["v"][1] == 102.0, "rapport aberrant (÷100 en un jour) écarté")
    lg = {"1": {"2024-12-30": 100, "2026-06-17": 800}}
    check(index.chain(lg, ["1"])["v"][1] == 800.0, "×8 sur 18 mois : gardé (seuil ×10 au-delà de 31 jours)")
    s = index.chain({"1": {"2026-03-01": 100, "2026-03-02": 400}}, ["1"])
    check(s["n"] == [1, 0] and s["v"][1] == 100.0, "aucun rapport utilisable : niveau gardé, n = 0")
    check(index.chain({}, ["1"]) is None, "aucun prix : pas de série")
    # membres : international seulement, ni cartons ni boosters, série connue de data/sets.json
    bloc_of = {"sv01": "sv", "me06": "me"}
    prods = [(1, "box", "int", "sv01"), (2, "halfbox", "int", "sv01"), (3, "etb", "int", "sv01"),
             (4, "case", "int", "sv01"), (5, "booster", "int", "sv01"), (6, "box", "ja", None),
             (7, "box", "int", "xx9"), (8, "coffret", "int", "me06"), (9, "etb", "int", None)]
    m = index.members(prods, bloc_of)
    check(m == {"sv": {"all": ["1", "2", "3"], "box": ["1", "2"], "etb": ["3"]}, "me": {"all": ["8"]}},
          f"membres : cartons, boosters, japonais et séries inconnues écartés ; box = displays + demi {m}")
    # groupe retenu si la médiane de n (après la base) atteint 5 ; ère retirée sans groupe « all »
    days = [(date(2026, 9, 1) + timedelta(days=i)).isoformat() for i in range(6)]
    big = {str(i): {d: 1000 + 10 * j + i for j, d in enumerate(days)} for i in range(1, 7)}
    small = {str(i): {d: 1000 + 10 * j + i for j, d in enumerate(days)} for i in range(11, 15)}
    prods = [(int(i), "box", "int", "sv01") for i in big] + [(int(i), "etb", "int", "sv01") for i in small]
    out = index.build({**big, **small}, prods, {"sv01": "sv", "me01": "me"}, {"me": "Méga", "sv": "EV"},
                      base=days[0], built=days[-1])
    sv = out["eras"].get("sv") or {}
    check(set(out["eras"]) == {"sv"} and "all" in sv and "box" in sv and "etb" not in sv,
          f"groupe de 4 produits retiré, ère sans produit retirée : {sorted(out['eras'])} / {sorted(sv)}")
    check(out["base"] == days[0] and out["built"] == days[-1] and sv.get("name") == "EV",
          "base, jour de construction et nom de l'ère")
    # correspondance série -> ère avec le vrai data/sets.json
    sj = os.path.join(ROOT, "data", "sets.json")
    if os.path.exists(sj):
        with open(sj, encoding="utf8") as f:
            bo, nm = index.eras_of(json.load(f))
        check(bo.get("sv03.5") == "sv" and bo.get("me06") == "me" and bo.get("swsh12.5") == "swsh"
              and nm.get("sv") == "Écarlate et Violet" and list(nm)[0] == "me",
              "ère = bloc de la série dans data/sets.json, dans l'ordre d'affichage")
    check(index.eras_of(None) == ({}, {}), "data/sets.json absent : aucune ère, pas d'erreur")


def test_histx():
    print("histx : moyennes de vente et offre la moins chère")
    d = tempfile.mkdtemp(prefix="mk-histx-")
    try:
        X = histx.HistX(os.path.join(d, "absent"))
        check(X.last_day() is None and X.prepare() == ({}, 0), "dossier absent : historique vide, pas d'erreur")
        folder = os.path.join(d, "histx")
        rows = {1: {"avg1": 12.5, "avg": 13, "low": 10, "avg1-holo": 99, "avg-holo": 98},
                2: {"avg1": None, "low": 0.02, "trend": 7}, 3: {"avg1": 5, "low": 4}}
        shards = {"1": "100", "2": "100", "3": None}
        X = histx.HistX(folder)
        check(X.record("2026-11-28", rows, shards) == 3, "valeurs du jour (jamais -holo ni le plancher 0,02 €)")
        files, n = X.prepare()
        X.commit(files)
        h = json.load(open(os.path.join(folder, "100.json"), encoding="utf8"))
        check(h == {"d": ["2026-11-28"], "a1": {"1": [1250]}, "av": {"1": [1300]}, "lo": {"1": [1000]}},
              f"format {{d, a1, av, lo}} en centimes, colonne sans valeur absente, produit sans fichier ignoré : {h}")
        # même createdAt relu : un seul point, fichiers identiques
        X2 = histx.HistX(folder)
        X2.record("2026-11-28", rows, shards)
        check(X2.prepare()[0] == {}, "même guide relu : un seul point, rien ne change")
        # jour suivant : ajouté ; jour plus ancien : refusé
        rows2 = {1: {"avg1": None, "low": 11}, 2: {"avg1": 3, "low": 2.5}}
        check(X2.record("2026-11-29", rows2, shards) == 3, "jour suivant ajouté")
        check(X2.record("2026-11-27", rows, shards) is None, "jour plus ancien que le dernier : rien n'est ajouté")
        X2.commit(X2.prepare()[0])
        h = json.load(open(os.path.join(folder, "100.json"), encoding="utf8"))
        check(h == {"d": ["2026-11-28", "2026-11-29"], "a1": {"1": [1250, None], "2": [None, 300]},
                    "av": {"1": [1300, None]}, "lo": {"1": [1000, 1100], "2": [None, 250]}},
              f"colonnes alignées sur d : {h}")
        # ancien fichier sans « av » : relu sans erreur
        with open(os.path.join(d, "old.json"), "w", encoding="utf8") as f:
            f.write('{"d":["2026-11-20"],"a1":{},"lo":{"7":[500]}}')
        os.makedirs(os.path.join(d, "old"), exist_ok=True)
        shutil.move(os.path.join(d, "old.json"), os.path.join(d, "old", "7.json"))
        check(histx.HistX(os.path.join(d, "old")).files()["7"] == {"d": ["2026-11-20"], "a1": {}, "av": {}, "lo": {"7": [500]}},
              "fichier sans « av » relu, champ ajouté vide")
        # un produit absent du guide du jour garde son passé ; le même jour relu sans valeur retire la valeur
        X3 = histx.HistX(folder)
        X3.record("2026-11-29", {2: {"avg1": 3, "low": 2.5}}, {"1": "100", "2": "100"})
        h3 = X3.files()["100"]
        check(h3["lo"]["1"] == [1000, None] and h3["a1"]["1"] == [1250, None],
              "même jour relu : la valeur disparue est retirée, le passé gardé")
        # 400 jours gardés
        X4 = histx.HistX(os.path.join(d, "h4"))
        start = date(2026, 1, 1)
        for i in range(405):
            X4.record((start + timedelta(days=i)).isoformat(), {1: {"low": 10 + i}}, {"1": "5"})
        X4.prune()
        f4 = X4.files()["5"]
        check(len(f4["d"]) == 400 and f4["d"][0] == (start + timedelta(days=5)).isoformat(),
              f"points quotidiens gardés 400 jours ({len(f4['d'])}, depuis {f4['d'][0]})")
        # fichier illisible : erreur, rien n'est réécrit
        with open(os.path.join(folder, "bad.json"), "w", encoding="utf8") as f:
            f.write('{"d":["2026-11-28"],"a1":{"9":[1,2]}}')
        try:
            histx.HistX(folder)
            check(False, "fichier incohérent refusé")
        except ValueError:
            check(True, "fichier incohérent refusé")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_readers_js():
    """js/data/sealed.js : index(), prixRefs(), boosters(), avec et sans les nouveaux fichiers (ancien déploiement)."""
    print("lecteurs JS (Chromium)")
    if "--no-browser" in sys.argv:
        print("  (--no-browser : test ignoré)")
        return
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("  (Playwright absent : test ignoré)")
        return
    sys.path.insert(0, os.path.join(TOOLS, "tests", "f2"))
    from server import HARNESS, serve
    tmp = tempfile.mkdtemp(prefix="mk-js-")
    try:
        # sealed.json : un produit avec nb/fs, un autre comme un ancien fichier (sans ces champs)
        sealed_j = {"updatedAt": "2026-11-26T08:00:00+00:00", "priceDate": "2026-11-26", "source": "Cardmarket",
                    "products": [{"id": 1, "k": "etb", "l": "int", "sid": "me06", "set": "Règne Delta",
                                  "rel": "2026-11-06", "fr": "Coffret Dresseur d’Élite – Règne Delta", "n": "x",
                                  "eur": 60, "nb": 9, "fs": "2026-08-20"},
                                 {"id": 2, "k": "blister", "l": "int", "fr": "Tripack", "n": "Seel 3-Pack Blister",
                                  "eur": 18, "nb": 3},
                                 {"id": 3, "k": "box", "l": "int", "fr": "Display", "n": "y", "eur": 200}]}
        idx_j = {"v": 1, "base": "2024-12-30", "built": "2026-11-26",
                 "eras": {"sv": {"name": "Écarlate et Violet",
                                 "all": {"d": ["2024-12-30", "2026-06-17"], "v": [100, 195.31], "n": [178, 177]},
                                 "box": {"d": ["2024-12-30", "x"], "v": [100, 1], "n": [3, 3]}},
                          "bad": {"name": "sans all", "box": {"d": ["2024-12-30"], "v": [100], "n": [1]}}}}
        for name, obj in (("sealed.json", sealed_j), ("index.json", idx_j)):
            with open(os.path.join(tmp, name), "w", encoding="utf8") as f:
                json.dump(obj, f, ensure_ascii=False)
        srv = serve(ROOT, PORT, overlays={"data/market/": tmp}, pages={"__mk2.html": HARNESS})
        errs = []
        try:
            with sync_playwright() as pw:
                br = pw.chromium.launch()
                page = br.new_page()
                page.on("pageerror", lambda e: errs.append(str(e)))
                srv.fail["data/manifest.json"] = 404  # développement : pas de manifeste
                page.goto(srv.url + "__mk2.html")
                page.evaluate("async () => { [window.N, window.S] = await load('./js/core/net.js', './js/data/sealed.js'); }")
                r = page.evaluate("""async () => {
                  await S.load();
                  const idx = await S.index(), refs = await S.prixRefs();
                  return { nb: [1, 2, 3].map(id => S.boosters(S.get(id))), nbId: S.boosters(1), fs: [S.get(1).fs, S.get(3).fs],
                           tri: S.refKey(S.get(2)), etb: S.refKey(S.get(1)),
                           eras: Object.keys(idx.eras), box: idx.eras.sv.box?.d, pts: S.indexPoints(idx, 'sv').length,
                           none: S.indexPoints(idx, 'me').length, base: idx.base,
                           kinds: Object.keys(refs.kinds).sort(), etbPp: refs.kinds.etb.pp.eur,
                           boxC: refs.kinds.box.constate.eur, src: refs.kinds.box.constate.src.url.slice(0, 8),
                           half: refs.kinds.halfbox.constate, label: refs.labels.pp };
                }""")
                check(r["nb"] == [9, 3, None] and r["nbId"] == 9 and r["fs"] == ["2026-08-20", None],
                      f"boosters() : nb, null pour un ancien sealed.json sans nb ; fs {r}")
                check(r["tri"] == "tripack" and r["etb"] == "etb", "refKey() : tripack pour un blister de 3 boosters")
                check(r["eras"] == ["sv"] and r["box"] == ["2024-12-30"] and r["pts"] == 2 and r["none"] == 0
                      and r["base"] == "2024-12-30", f"index() : ères valides seulement, points nettoyés {r}")
                check(r["kinds"] == ["booster", "box", "bundle", "etb", "halfbox", "tripack"] and r["etbPp"] == 55.99
                      and r["boxC"] == 239.9 and r["src"] == "https://" and r["half"] is None
                      and r["label"] == "prix public indicatif", f"prixRefs() : data/refs/prix.json {r}")
                # fichiers absents (ancien déploiement, sans manifeste) : null, jamais d'erreur
                srv.fail["data/market/index.json"] = 404
                srv.fail["data/refs/prix.json"] = 404
                r = page.evaluate("async () => { N._reset(); S._reset(); await S.load(); return [await S.index(), await S.prixRefs()]; }")
                check(r == [None, None], f"index.json et prix.json absents : null {r}")
                # ancien déploiement avec manifeste : fichiers absents du manifeste, aucune requête
                del srv.fail["data/manifest.json"], srv.fail["data/market/index.json"], srv.fail["data/refs/prix.json"]
                srv.pages["data/manifest.json"] = (json.dumps({"v": "x", "files": {"data/market/sealed.json": "abcd1234"}}),
                                                   "application/json")
                before = len(srv.requests("data/market/index.json")) + len(srv.requests("data/refs/prix.json"))
                r = page.evaluate("async () => { N._reset(); S._reset(); await S.load(); return [await S.index(), await S.prixRefs()]; }")
                after = len(srv.requests("data/market/index.json")) + len(srv.requests("data/refs/prix.json"))
                check(r == [None, None] and after == before, f"absents du manifeste : null sans requête {r}")
                del srv.pages["data/manifest.json"]
                # serveur en panne : rejet (état « hors ligne » de la vue), puis nouvel essai qui réussit
                srv.fail["data/manifest.json"] = 404
                srv.fail["data/market/index.json"] = 503
                r = page.evaluate("""async () => { N._reset(); S._reset();
                  let kind = null; try { await S.index(); } catch (e) { kind = e.kind; }
                  return kind; }""")
                del srv.fail["data/market/index.json"]
                ok = page.evaluate("async () => { N._reset(); return Object.keys((await S.index()).eras); }")
                check(r == "server" and ok == ["sv"], f"panne : NetError (« {r} »), puis nouvel essai réussi {ok}")
                left = page.evaluate("window.errors")
                check(not errs and not left, f"aucune erreur de page {errs + left}")
                br.close()
        finally:
            srv.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run(args, **kw):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, "-P", os.path.join(TOOLS, "build_market.py")] + args, env=env,
                          capture_output=True, text=True, encoding="utf-8", **kw)


def test_end_to_end():
    print("bout en bout (hors ligne, depuis le cache)")
    cache = os.path.join(ROOT, ".cache", "mk")
    need = [os.path.join(cache, "cm", f) for f in ("price_guide_6.json", "products_nonsingles_6.json",
                                                   "products_singles_6.json")] + [os.path.join(cache, "cards-database.zip")]
    if not all(os.path.exists(p) for p in need):
        print("  (cache absent : test ignoré)")
        return
    out = tempfile.mkdtemp(prefix="mk-out-")
    try:
        # historique versionné recopié : l'indice par ère a besoin de plusieurs dates (sans meta.json, le guide du cache
        # est traité comme nouveau)
        if os.path.isdir(os.path.join(ROOT, "data", "market", "hist")):
            shutil.copytree(os.path.join(ROOT, "data", "market", "hist"), os.path.join(out, "hist"))
        r = run(["--weekly", "--offline", "--out", out])
        check(r.returncode == 0, "hebdomadaire + quotidien : code 0" + ("" if r.returncode == 0 else "\n" + r.stderr[-800:]))
        files = sorted(os.listdir(os.path.join(out, "prices")))
        check(len(files) > 150, f"{len(files)} fichiers de cotes")
        p = json.load(open(os.path.join(out, "prices", "sv03.5.json"), encoding="utf8"))
        check(p["v"] == 1 and len(p["d"]) == 10 and all(len(v) == 5 for e in p["c"].values() for v in e.values()),
              "format prices/<série>.json : v, d, 5 valeurs en centimes")
        s = json.load(open(os.path.join(out, "sealed.json"), encoding="utf8"))
        keys = {"id", "k", "l", "e", "sid", "set", "rel", "fr", "n", "img", "eur", "low", "c7", "c30", "c90", "c365",
                "first", "since", "max", "chg", "h", "nb", "fs"}
        check(all(set(x) == keys for x in s["products"]), "format sealed.json : tous les champs, partout")
        check(all(x["fr"] for x in s["products"]) and {x["l"] for x in s["products"]} <= {"int", "ja"},
              "noms français jamais vides, langues int/ja seulement")
        byn = {x["n"]: x for x in s["products"]}
        want = {"Delta Reign Elite Trainer Box": 9, "Delta Reign Booster Box": 36, "Delta Reign Booster Bundle": 6,
                "Delta Reign Booster Box (18 Boosters)": 18, "Evolving Skies Elite Trainer Box [SEGV]": 8,
                "Delta Reign Pokémon Center Elite Trainer Box": None}
        got = {n: (byn.get(n) or {}).get("nb", "absent") for n in want}
        check(got == want, f"sealed.json : nb des produits connus {got}")
        nbs = [x for x in s["products"] if x["l"] == "int" and x["k"] in ("box", "halfbox", "etb", "bundle")]
        check(sum(1 for x in nbs if x["nb"]) >= 0.75 * len(nbs),
              f"nb connu pour {sum(1 for x in nbs if x['nb'])}/{len(nbs)} displays, demis, ETB et bundles")
        check(all(x["fs"] is None or (len(x["fs"]) == 10 and x["fs"][4] == "-") for x in s["products"])
              and sum(1 for x in s["products"] if x["fs"]) > 0.95 * len(s["products"]), "fs = AAAA-MM-JJ (dateAdded)")
        # indice par ère
        ij = json.load(open(os.path.join(out, "index.json"), encoding="utf8"))
        blocs = [b["id"] for b in json.load(open(os.path.join(ROOT, "data", "sets.json"), encoding="utf8"))["blocs"]]
        check(ij["v"] == 1 and ij["base"] == sorted({d for f in os.listdir(os.path.join(out, "hist"))
                                                    for d in json.load(open(os.path.join(out, "hist", f), encoding="utf8"))["d"]})[0],
              "index.json : base = première date de l'historique")
        check(list(ij["eras"]) == [b for b in blocs if b in ij["eras"]] and {"sv", "swsh", "me"} <= set(ij["eras"]),
              f"index.json : ères de data/sets.json dans l'ordre ({', '.join(ij['eras'])})")
        series_ok = all(len(e[g]["d"]) == len(e[g]["v"]) == len(e[g]["n"]) and e[g]["v"][0] == 100
                        for e in ij["eras"].values() for g in ("all", "box", "etb") if g in e)
        check(series_ok and all(e.get("name") and "all" in e for e in ij["eras"].values()),
              "index.json : séries alignées, base 100, nom et groupe « all » partout")
        # la taille suit l'historique (120 jours quotidiens, puis hebdomadaires, puis mensuels) : on borne le coût d'un
        # point (date, valeur au centième, n), pas le total, qui grandit chaque jour avec hist/
        isize = os.path.getsize(os.path.join(out, "index.json"))
        npts = sum(len(e[g]["d"]) for e in ij["eras"].values() for g in ("all", "box", "etb") if g in e)
        check(npts and isize <= 30 * npts,
              f"index.json : {isize / 1024:.1f} Ko, {isize / max(npts, 1):.1f} octets par point (30 au plus)")
        xdir = os.path.join(out, "histx")
        hx = {f: json.load(open(os.path.join(xdir, f), encoding="utf8")) for f in os.listdir(xdir)}
        hnames = set(os.listdir(os.path.join(out, "hist")))
        check(hx and set(hx) <= hnames and all(set(h) == {"d", "a1", "av", "lo"} and len(h["d"]) == 1 for h in hx.values()),
              f"histx : {len(hx)} fichiers, mêmes noms que hist/, un point")
        check(sum(len(h["av"]) for h in hx.values()) > 2000 and sum(len(h["lo"]) for h in hx.values()) > 2000,
              f"histx : prix moyen (av) et offre la moins chère (lo) gardés pour {sum(len(h['av']) for h in hx.values())} "
              f"et {sum(len(h['lo']) for h in hx.values())} produits")
        m1 = json.load(open(os.path.join(out, "meta.json"), encoding="utf8"))
        hist0 = {f: open(os.path.join(out, "hist", f), "rb").read() for f in os.listdir(os.path.join(out, "hist"))}
        histx0 = {f: open(os.path.join(xdir, f), "rb").read() for f in os.listdir(xdir)}
        index0 = open(os.path.join(out, "index.json"), "rb").read()
        # même guide : pas de nouveau point d'historique
        sealed0 = open(os.path.join(out, "sealed.json"), "rb").read()
        r = run(["--offline", "--out", out])
        check(r.returncode == 0 and "pas de nouveau point" in r.stdout, "même createdAt : pas de nouveau point")
        hist1 = {f: open(os.path.join(out, "hist", f), "rb").read() for f in os.listdir(os.path.join(out, "hist"))}
        check(hist0 == hist1, "même createdAt : historique inchangé")
        histx1 = {f: open(os.path.join(xdir, f), "rb").read() for f in os.listdir(xdir)}
        check(histx0 == histx1 and "histx : 0 fichiers modifiés" in r.stdout, "même createdAt : histx inchangé (un point)")
        check(open(os.path.join(out, "index.json"), "rb").read() == index0 and "index.json inchangé" in r.stdout,
              "même guide : index.json identique")
        check(m1.get("histx", {}).get("last") and m1["histx"].get("days") == 1, "meta.json : histx (dernier createdAt)")
        check(open(os.path.join(out, "sealed.json"), "rb").read() == sealed0 and "sealed.json inchangé" in r.stdout,
              "même guide : sealed.json identique (updatedAt gardé, même hachage dans le manifeste)")
        check("table TCGdex -> Cardmarket refaite" not in r.stdout, "table à jour : pas reconstruite par le quotidien")
        cmj = json.load(open(os.path.join(out, "cm-map.json"), encoding="utf8"))
        check(isinstance(cmj.get("unlinked"), list), f"cm-map.json : {len(cmj.get('unlinked') or [])} cartes sans lien notées")
        app = {}
        for sp in os.listdir(os.path.join(ROOT, "data", "sets")):
            j = json.load(open(os.path.join(ROOT, "data", "sets", sp), encoding="utf8"))
            for c in j.get("cards", []):
                app[f"{j['id']}-{c['l']}"] = c.get("f") or []
        extra = [(sid, loc, f) for sid in os.listdir(os.path.join(out, "prices"))
                 for loc, fins in json.load(open(os.path.join(out, "prices", sid), encoding="utf8"))["c"].items()
                 for f in fins if f"{sid[:-5]}-{loc}" not in app or (f in ("stamp", "firstEdition")
                                                                    and f not in app[f"{sid[:-5]}-{loc}"])]
        check(not extra, f"cotes : seulement les cartes de l'appli, 1re édition / tampon là où elles sont listées {extra[:3]}")
        same = bad_same = 0
        for sid, cards in cmj["cards"].items():
            pf = os.path.join(out, "prices", f"{sid}.json")
            if not os.path.exists(pf):
                continue
            c = json.load(open(pf, encoding="utf8"))["c"]
            for loc, fins in cards.items():
                base = fins.get("normal") or fins.get("holo")
                for f in ("firstEdition", "stamp"):
                    if f in fins and base and fins[f] == base and f in c.get(loc, {}):
                        same += 1
                        b = c[loc].get("normal" if "normal" in fins and fins["normal"] == base else "holo")
                        bad_same += c[loc][f] != b
        check(same > 100 and not bad_same, f"1re édition sans produit à part : tableau identique à la carte de base ({same})")
        # produits jumeaux : pas un idProduct pour deux numéros d'une série quand un produit libre du même nom (de la
        # même époque) existe
        prods = {r["idProduct"]: r for r in json.load(open(os.path.join(cache, "cm", "products_singles_6.json"),
                                                           encoding="utf8"))["products"]}
        use = {}
        for sid, cards in cmj["cards"].items():
            for loc, fins in cards.items():
                for f, link in fins.items():
                    if f not in ("firstEdition", "stamp"):
                        use.setdefault(link[0], set()).add((sid, loc))
        twins = {}
        for i, pr in prods.items():
            twins.setdefault((pr["idExpansion"], pr["name"]), []).append(i)
        bad = []
        for prod, who in use.items():
            if len(who) < 2 or len({s for s, _ in who}) != 1 or prod not in prods:
                continue
            pr = prods[prod]
            free = [i for i in twins[(pr["idExpansion"], pr["name"])] if i != prod and i not in use
                    and cmap._close(cmap._added(pr), cmap._added(prods[i]))]
            if free:
                bad.append((sorted(who), prod, free))
        check(not bad, f"aucun produit partagé par deux numéros d'une série quand un jumeau libre existe {bad[:3]}")
        for cid, want in (("xy2-100", 281583), ("sm10-205", 372487), ("ecard1-40", 274915), ("sm12-237", 398524),
                          ("sm12-29", 407794), ("xya-24a", 297894), ("sm5-170", 316094)):
            sid, loc = cid.rsplit("-", 1)
            got = [x[0] for x in (cmj["cards"].get(sid) or {}).get(loc, {}).values()]
            check(want in got and len(set(got)) == 1, f"{cid} -> produit {want} ({got})")
        b1 = cmj["cards"]["base1"]["4"]["firstEdition"]
        pb1 = json.load(open(os.path.join(out, "prices", "base1.json"), encoding="utf8"))["c"]["4"]["firstEdition"]
        check(b1[2:] == [1] and pb1[5:] == [1], "base1-4 : 1re édition « Shadowless » marquée prix toutes éditions")
        b2 = cmj["cards"]["base2"]["17"]
        check(b2["firstEdition"] == b2["normal"], "base2-17 : 1re édition sans le produit de la holo base2-1")
        sv = cmj["cards"]["sv03"]["022"]
        check("normal" not in sv, "sv03-022 : pas de « normale » cotée avec le produit Gym Challenge")
        check(not [x["fr"] for x in s["products"] if "'" in x["fr"] or "'" in (x["set"] or "")],
              "scellé : apostrophes typographiques dans les noms")
        # carte de l'appli inconnue de la table : le quotidien refait la table
        cmj2 = dict(cmj, unlinked=[])
        with open(os.path.join(out, "cm-map.json"), "w", encoding="utf8") as f:
            json.dump(cmj2, f, ensure_ascii=False)
        r = run(["--offline", "--out", out])
        check(r.returncode == 0 and "table TCGdex -> Cardmarket refaite" in r.stdout,
              "carte de l'appli inconnue de la table : table refaite par le quotidien")
        snap = {f: open(os.path.join(dp, f), "rb").read() for dp, _, fs in os.walk(out) for f in fs}
        # source cassée : sortie 2, rien n'est modifié
        bad = tempfile.mkdtemp(prefix="mk-cache-")
        try:
            os.makedirs(os.path.join(bad, "cm"))
            for f in ("products_nonsingles_6.json",):
                shutil.copyfile(os.path.join(cache, "cm", f), os.path.join(bad, "cm", f))
            with open(os.path.join(cache, "cm", "price_guide_6.json"), "rb") as f:
                head = f.read(2_000_000)
            with open(os.path.join(bad, "cm", "price_guide_6.json"), "wb") as f:
                f.write(head)  # tronqué
            r = run(["--offline", "--cache", bad, "--out", out])
            check(r.returncode == 2, f"guide tronqué : code de sortie {r.returncode} (attendu 2)")
            after = {f: open(os.path.join(dp, f), "rb").read() for dp, _, fs in os.walk(out) for f in fs}
            check(after == snap, "guide tronqué : aucun fichier modifié")
        finally:
            shutil.rmtree(bad, ignore_errors=True)
        # base TCGdex absente : l'hebdomadaire échoue mais le quotidien passe avec les tables existantes
        part = tempfile.mkdtemp(prefix="mk-cache-")
        try:
            os.makedirs(os.path.join(part, "cm"))
            for f in ("price_guide_6.json", "products_nonsingles_6.json", "products_singles_6.json"):
                shutil.copyfile(os.path.join(cache, "cm", f), os.path.join(part, "cm", f))
            r = run(["--weekly", "--offline", "--cache", part, "--out", out])
            check(r.returncode == 0 and "tables de la semaine dernière gardées" in r.stdout,
                  "hebdomadaire en panne : quotidien quand même, tables gardées")
        finally:
            shutil.rmtree(part, ignore_errors=True)
        check(m1.get("hist", {}).get("last"), "meta.json : dernier createdAt enregistré")
    finally:
        shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    test_prices()
    test_cmap()
    test_sealed()
    test_names()
    test_hist()
    test_boosters()
    test_index()
    test_histx()
    test_readers_js()
    test_end_to_end()
    print(f"\n{len(FAILS)} échec(s)" if FAILS else "\nTous les tests passent.")
    sys.exit(1 if FAILS else 0)
