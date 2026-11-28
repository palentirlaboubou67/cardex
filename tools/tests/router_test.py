"""Scénarios de navigation contre la vraie appli (index.html + vues), dans Chromium (Playwright).

    python -P tools/tests/router_test.py            (port 8771 par défaut)
    python -P tools/tests/router_test.py --port 8780 --headed

Reprend les 23 scénarios de FINAL-design §4.3 bis (scripts-designcheck/router_fixed_test.py), adaptés à l'appli :
page.go_back() = le Retour d'Android ou du navigateur, les onglets et la flèche ← sont de vrais clics, les liens
internes sont de vrais <a href="#/…"> interceptés par main.js. Différence voulue avec le prototype : un lien profond
pose aussi ses parents (carte → série → Séries), donc le Retour système depuis la série ouverte par lien profond
revient d'abord à Séries, puis à Collection (scénario 19 en deux temps).
Ajoute : feuilles (Retour, Échap, ✕, fond, navigation depuis une feuille, rechargement), setParams, cache des vues,
focus et titre, onglet actif, collection vide (Scanner au départ), liens vers la racine d'un autre onglet ; puis la
coquille : thème (forcé avant le premier affichage, Réglages), pastille d'Acheter (WishDB), tuile corrigée en place
et « Annuler », mise à jour de l'appli (« Nouvelle version disponible · Recharger », service worker servi avec une
autre VERSION par le serveur du test), message si main.js ne se charge pas.
v3 (SPEC-ETAPE1 §3, scénarios 100 et plus) : onglets Acheter et Investir, Decks dans Collection (contrôle segmenté des
périodes), appui sur l'onglet actif, liens profonds #/sortie, #/outil et #/produit ouverts depuis les deux onglets,
chaque redirection des anciennes adresses (lien profond, hash tapé, router.go, lien cliqué), piles de la version
précédente gardées dans sessionStorage (adaptées ou oubliées, jamais d'erreur), pastilles setTabBadge.
Les images et l'API TCGdex sont coupées (tests rapides et sans réseau). Code de sortie 1 si un scénario échoue.
"""
import argparse
import functools
import http.server
import json
import os
import re
import sys
import threading
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, "tools", "sample_collection.json")
BLOCK = re.compile(r"^https://(assets\.tcgdex\.net|images\.scrydex\.com|api\.tcgdex\.net|cdn\.jsdelivr\.net|tcgplayer-cdn\.tcgplayer\.com|raw\.githubusercontent\.com)/")

results = []


SW_VERSION = {"v": None}   # test de mise à jour : sw.js servi avec une autre VERSION (le fichier n'est pas modifié)
DELAY = {"re": None, "ms": 0}   # réponse ralentie côté serveur (courses : vue quittée pendant son chargement)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if DELAY["re"] and re.search(DELAY["re"], self.path):
            time.sleep(DELAY["ms"] / 1000)
        if SW_VERSION["v"] and self.path.split("?")[0] == "/sw.js":
            src = open(os.path.join(ROOT, "sw.js"), encoding="utf8").read()
            body = re.sub(r"^const VERSION = '[^']*';", f"const VERSION = '{SW_VERSION['v']}';", src, count=1, flags=re.M).encode("utf8")
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


def serve(port):
    http.server.ThreadingHTTPServer.request_queue_size = 128   # file d'attente : 5 par défaut, Windows refuse les rafales
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def settle(p, ms=0):
    try:
        p.evaluate("() => window.__cardex && window.__cardex.settled()")
    except Exception:
        pass
    if ms:
        p.wait_for_timeout(ms)


def st(p):
    if not p.url.startswith("http://127.0.0.1"):
        return {"hash": "LEFT_APP:" + p.url, "state": None, "y": 0, "last": None, "n": 0}
    return p.evaluate("""() => ({ hash: location.hash, state: history.state, y: Math.round(scrollY),
        last: (window.__cardex?.log || []).slice(-1)[0] || null, n: (window.__cardex?.log || []).length,
        len: history.length, sheet: !!window.__cardex?.sheet.isOpen(),
        tab: [...document.querySelectorAll('.tabbar [aria-current="page"]')].map(a => a.dataset.tab).join(),
        back: !document.querySelector('.appbar .back').hidden, title: document.title,
        focus: document.activeElement?.id || document.activeElement?.tagName })""")


def check(label, p, ok_extra=True, **want):
    s = st(p)
    ok = bool(ok_extra)
    for k, v in want.items():
        if s.get(k) != v:
            ok = False
    results.append((label, ok))
    shown = {k: s.get(k) for k in ("hash", "last", "y", "tab", "sheet", "back") if k in s}
    print(f"{'PASS' if ok else 'FAIL'}  {label:<64} {json.dumps(shown, ensure_ascii=False)}")
    if not ok:
        print(f"      attendu : {json.dumps(want, ensure_ascii=False)}  (état complet : {json.dumps(s, ensure_ascii=False)[:400]})")
    return s


def tab(p, name):
    p.click(f'.tabbar [data-tab="{name}"]')
    settle(p, 60)


def back_arrow(p):
    p.click(".appbar .back")
    settle(p, 60)


def sys_back(p):
    p.go_back()
    settle(p, 60)


def js_click(p, sel):
    """Clic sur un lien sans faire défiler la page (Playwright ferait défiler l'élément à l'écran)."""
    p.wait_for_selector(sel, state="attached", timeout=15000)
    p.evaluate("s => document.querySelector(s).click()", sel)
    settle(p, 60)


def go(p, h):
    p.evaluate("h => window.__cardex.router.go(h)", h)
    settle(p, 60)


def scroll(p, y):
    p.evaluate("y => scrollTo(0, y)", y)
    p.wait_for_timeout(350)   # le routeur mémorise la position après une pause


SET_LINK = 'main a.row[href="#/serie/sv03.5"]'
CARD_LINK = 'main a.tile[href="#/carte/sv03.5-025"]'


def run(base, headed):
    sample = json.load(open(SAMPLE, encoding="utf8"))
    errs = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=not headed)

        def context(seed=True):
            c = b.new_context(viewport={"width": 390, "height": 844}, locale="fr-FR", service_workers="block")
            c.route(BLOCK, lambda r: r.abort())
            if seed:
                c.add_init_script("try { if (!localStorage.getItem('cardex.collection.v1')) localStorage.setItem('cardex.collection.v1', %s); } catch (e) {}" % json.dumps(json.dumps(sample)))
            return c

        c = context()

        def page(hash_=""):
            p = c.new_page()
            p.on("pageerror", lambda e: errs.append(str(e)))
            p.goto(base + hash_)
            p.wait_for_function("() => window.__cardex && document.documentElement.classList.contains('ready')", timeout=20000)
            settle(p, 100)
            return p

        # 1–6 parcours principal, défilement retrouvé, destination de départ, sortie
        p = page()
        check("1 lancement -> Collection", p, hash="#/collection/cartes", last="#/collection/cartes|collection", tab="collection", back=False)
        tab(p, "series"); p.wait_for_selector(SET_LINK, state="attached"); scroll(p, 1500)
        js_click(p, SET_LINK); p.wait_for_selector(CARD_LINK, state="attached"); scroll(p, 800)
        js_click(p, CARD_LINK)
        check("2 Séries > série > carte", p, hash="#/carte/sv03.5-025", last="#/carte/sv03.5-025|series", tab="series", back=True)
        sys_back(p); check("3 Retour -> série, défilement 800 retrouvé", p, hash="#/serie/sv03.5", y=800)
        sys_back(p); check("4 Retour -> Séries, défilement 1500 retrouvé", p, hash="#/series", y=1500, back=False)
        sys_back(p); check("5 Retour sur la racine Séries -> Collection", p, hash="#/collection/cartes", last="#/collection/cartes|collection", tab="collection")
        sys_back(p); check("6 Retour sur Collection -> quitte l'appli", p, hash="LEFT_APP:about:blank")
        p.close()

        # 7–9 l'onglet possède sa pile, même quand elle finit sur une carte
        p = page()
        tab(p, "series"); js_click(p, SET_LINK); js_click(p, CARD_LINK); tab(p, "buy")
        check("7 Séries>série>carte, puis Acheter", p, hash="#/acheter/sorties", last="#/acheter/sorties|buy", tab="buy")
        tab(p, "series"); check("8 retour sur Séries : la carte est retrouvée", p, hash="#/carte/sv03.5-025", last="#/carte/sv03.5-025|series", tab="series")
        tab(p, "collection"); tab(p, "buy")
        check("9 Collection puis Acheter : racine d'Acheter", p, hash="#/acheter/sorties", last="#/acheter/sorties|buy")
        p.close()

        # 10–11 deux appuis dans la même image
        p = page(); tab(p, "series"); js_click(p, SET_LINK)
        p.evaluate("""() => { document.querySelector('.tabbar [data-tab="buy"]').click(); document.querySelector('.tabbar [data-tab="collection"]').click(); }""")
        settle(p, 300)
        check("10 Acheter + Collection dans la même image : reste dans l'appli", p, hash="#/acheter/sorties", tab="buy")
        p.close()
        p = page(); tab(p, "series"); js_click(p, SET_LINK)
        p.evaluate("() => { const b = document.querySelector('.appbar .back'); b.click(); b.click(); }")
        settle(p, 300)
        check("11 double appui sur ← : un seul pas", p, hash="#/series")
        p.close()

        # 12–13 fragment simple (hash tapé, lien hors routeur) adopté comme enfant
        p = page(); tab(p, "series"); js_click(p, SET_LINK)
        p.evaluate("() => { location.hash = '#/carte/sv03.5-001'; }"); settle(p, 200)
        s = check("12 hash tapé vers une carte : profondeur 2", p, hash="#/carte/sv03.5-001")
        ok = (s.get("state") or {}).get("d") == 2
        results.append(("12b état d = 2", ok)); print(f"{'PASS' if ok else 'FAIL'}  12b état d = 2 ({s.get('state')})")
        back_arrow(p); check("13 ← revient à la série", p, hash="#/serie/sv03.5")
        p.close()

        # 14–16 le rechargement garde les piles
        p = page(); tab(p, "series"); js_click(p, SET_LINK); js_click(p, CARD_LINK)
        p.reload(); p.wait_for_function("() => window.__cardex && document.documentElement.classList.contains('ready')"); settle(p, 100)
        check("14 rechargement à la profondeur 2 : onglet gardé", p, hash="#/carte/sv03.5-025", last="#/carte/sv03.5-025|series", tab="series")
        tab(p, "invest"); tab(p, "series")
        check("15 après rechargement, mémoire de l'onglet retrouvée", p, hash="#/carte/sv03.5-025", last="#/carte/sv03.5-025|series")
        sys_back(p); check("16 Retour -> série", p, hash="#/serie/sv03.5")
        p.close()

        # 17–19 liens profonds
        p = page("#/carte/sv03.5-025")
        check("17 lien profond vers une carte : onglet Séries", p, hash="#/carte/sv03.5-025", last="#/carte/sv03.5-025|series", tab="series", back=True)
        back_arrow(p); check("18 ← sur le lien profond -> la série", p, hash="#/serie/sv03.5")
        sys_back(p); check("19a Retour système -> Séries (parent posé dessous)", p, hash="#/series", tab="series")
        sys_back(p); check("19b Retour système -> Collection", p, hash="#/collection/cartes", tab="collection")
        p.close()
        p = page("#wishlist")
        check("20 ancien lien #wishlist -> Envies (Acheter)", p, hash="#/acheter/envies", last="#/acheter/envies|buy", tab="buy")
        p.close()

        # 21–23 feuille + Retour, carte -> Pokémon dans la pile de Séries
        p = page(); tab(p, "series"); js_click(p, SET_LINK)
        n0 = st(p)["n"]
        p.click(".appbar .more"); p.wait_for_selector("dialog.sheet[open]"); settle(p, 50)
        s = st(p)
        ok = s["sheet"] and (s.get("state") or {}).get("sheet") == 1 and s["hash"] == "#/serie/sv03.5"
        results.append(("21a ⋯ ouvre une feuille avec son entrée d'historique", ok)); print(f"{'PASS' if ok else 'FAIL'}  21a ⋯ ouvre une feuille avec son entrée d'historique")
        sys_back(p); p.wait_for_timeout(300)
        s = check("21 feuille + Retour : fermée, pas de nouveau rendu", p, hash="#/serie/sv03.5", sheet=False)
        ok = s["n"] == n0 and not p.evaluate("document.getElementById('sheet').open")
        results.append(("21b aucun rendu ajouté", ok)); print(f"{'PASS' if ok else 'FAIL'}  21b aucun rendu ajouté ({s['n'] - n0})")
        js_click(p, CARD_LINK); go(p, "#/pokemon/6")
        check("22 carte -> page Pokémon : reste dans la pile de Séries", p, hash="#/pokemon/6", last="#/pokemon/6|series", tab="series")
        sys_back(p); check("23 Retour -> la carte", p, hash="#/carte/sv03.5-025")
        p.close()

        # ---------- ajouts : feuilles ----------
        p = page(); tab(p, "series"); js_click(p, SET_LINK)
        len0 = st(p)["len"]
        for how in ("Échap", "✕", "fond"):
            n0 = st(p)["n"]
            p.click(".appbar .more"); p.wait_for_selector("dialog.sheet[open]"); settle(p, 50)
            if how == "Échap":
                p.keyboard.press("Escape")
            elif how == "✕":
                p.click("dialog.sheet .sheet-x")
            else:
                p.mouse.click(195, 40)   # au-dessus de la feuille : le fond
            p.wait_for_function("() => !document.getElementById('sheet').open", timeout=3000)
            settle(p, 50)
            s = st(p)
            ok = (not s["sheet"]) and s["hash"] == "#/serie/sv03.5" and not (s.get("state") or {}).get("sheet") and s["n"] == n0
            results.append((f"24 feuille fermée par {how}", ok))
            print(f"{'PASS' if ok else 'FAIL'}  24 feuille fermée par {how} (entrée retirée, pas de rendu) {json.dumps(s.get('state'))}")
        sys_back(p); check("25 après 3 feuilles, Retour -> Séries (aucune entrée fantôme)", p, hash="#/series")
        p.close()

        p = page(); tab(p, "series"); js_click(p, SET_LINK)
        p.click(".appbar .more"); p.wait_for_selector("dialog.sheet[open]")
        p.click("dialog.sheet .menu .row:last-child"); settle(p, 250)
        check("26 menu ⋯ -> « Réglages et sauvegarde » : page Réglages", p, hash="#/reglages", sheet=False, back=True)
        sys_back(p); check("27 Retour -> la série (pas la feuille)", p, hash="#/serie/sv03.5", sheet=False)
        p.close()

        p = page(); tab(p, "series"); js_click(p, SET_LINK)
        p.click(".appbar .more"); p.wait_for_selector("dialog.sheet[open]")
        p.reload(); p.wait_for_function("() => window.__cardex && document.documentElement.classList.contains('ready')"); settle(p, 100)
        s = check("28 rechargement sur une feuille : entrée retirée", p, hash="#/serie/sv03.5", sheet=False)
        ok = not (s.get("state") or {}).get("sheet")
        results.append(("28b état sans feuille", ok)); print(f"{'PASS' if ok else 'FAIL'}  28b état sans feuille {json.dumps(s.get('state'))}")
        sys_back(p); check("28c Retour -> Séries", p, hash="#/series")
        p.close()

        # ---------- ajouts : setParams (filtres dans l'URL, sans nouvelle entrée) ----------
        p = page(); tab(p, "series")
        len0 = st(p)["len"]
        p.fill('main input[name="q"]', "flammes"); p.wait_for_timeout(400); settle(p)
        s = check("29 recherche -> ?q= dans l'URL, sans nouvelle entrée", p, hash="#/series?q=flammes")
        ok = s["len"] == len0
        results.append(("29b history.length inchangé", ok)); print(f"{'PASS' if ok else 'FAIL'}  29b history.length inchangé ({len0} -> {s['len']})")
        n_rows = p.evaluate("document.querySelectorAll('#v-sets a.row').length")
        p.click('main .chip[data-f="miennes"]'); settle(p)
        check("30 puce -> ?q=…&filtre=miennes", p, hash="#/series?q=flammes&filtre=miennes")
        p.click('main .chip[data-f=""]'); settle(p)
        shows = p.evaluate("__cardex.views.get('sets').shows")
        js_click(p, 'main a.row[href^="#/serie/"]'); sys_back(p)
        check("31 série puis Retour : filtres retrouvés", p, hash="#/series?q=flammes")
        ok = p.evaluate("__cardex.views.get('sets').shows") == shows and p.evaluate("document.querySelectorAll('#v-sets a.row').length") == n_rows
        results.append(("31b vue gardée en cache (pas de nouveau rendu)", ok)); print(f"{'PASS' if ok else 'FAIL'}  31b vue gardée en cache (pas de nouveau rendu)")
        p.reload(); p.wait_for_function("() => window.__cardex && document.documentElement.classList.contains('ready')"); settle(p, 100)
        ok = p.input_value('main input[name="q"]') == "flammes"
        check("32 rechargement : route et filtres retrouvés", p, ok_extra=ok, hash="#/series?q=flammes")
        p.click(".appbar .more"); p.wait_for_selector("dialog.sheet[open]")
        p.evaluate("() => window.__cardex.router.setParams({ filtre: 'en-cours' })")
        p.keyboard.press("Escape"); p.wait_for_function("() => !document.getElementById('sheet').open"); settle(p, 50)
        s = check("33 setParams pendant une feuille : appliqué à la page dessous", p, hash="#/series?q=flammes&filtre=en-cours", sheet=False)
        sys_back(p); check("33b Retour -> Collection (aucune entrée en trop)", p, hash="#/collection/cartes")
        p.close()

        # ---------- ajouts : onglets, focus, titre, cache ----------
        p = page(); tab(p, "series"); js_click(p, SET_LINK)
        s = check("34 sous-page : ←, titre du document, focus sur le titre", p, back=True, focus="bar-title")
        ok = s["title"].endswith(" · Cardex") and s["title"] != "Série · Cardex"
        results.append(("34b document.title = « <titre> · Cardex »", ok)); print(f"{'PASS' if ok else 'FAIL'}  34b document.title = {s['title']!r}")
        js_click(p, CARD_LINK)
        shows = p.evaluate("__cardex.views.get('set').shows")
        sys_back(p)
        ok = p.evaluate("__cardex.views.get('set').shows") == shows
        check("35 Retour sur la même série : pas de nouveau rendu", p, ok_extra=ok, hash="#/serie/sv03.5")
        tab(p, "series"); check("36 appui sur l'onglet actif -> sa racine", p, hash="#/series", back=False, tab="series")
        scroll(p, 900); tab(p, "series"); p.wait_for_timeout(700)
        check("37 appui sur l'onglet actif à la racine -> haut de page", p, hash="#/series", y=0)
        tab(p, "collection"); js_click(p, 'main .ptabs a[href="#/collection/pokedex"]')
        len1 = st(p)["len"]
        js_click(p, 'main .ptabs a[href="#/collection/doubles"]')
        s = check("38 onglets principaux : remplacement (pas de nouvelle entrée)", p, hash="#/collection/doubles", tab="collection")
        ok = s["len"] == len1 and p.evaluate("document.querySelector('#v-collection .ptabs [aria-current=\"page\"]')?.getAttribute('href')") == "#/collection/doubles"
        results.append(("38b aria-current sur la section", ok)); print(f"{'PASS' if ok else 'FAIL'}  38b aria-current sur la section, history.length {len1} -> {s['len']}")
        p.close()

        # hash venu de l'extérieur vers la racine d'un autre onglet (notification), lien vers la racine d'un autre onglet
        p = page(); tab(p, "series"); js_click(p, SET_LINK)
        p.evaluate("() => { location.hash = '#/investir/cotes'; }"); settle(p, 300)
        check("39 hash externe vers la racine d'un autre onglet : change d'onglet", p, hash="#/investir/cotes", tab="invest", last="#/investir/cotes|invest")
        sys_back(p); check("39b Retour -> Collection", p, hash="#/collection/cartes")
        p.close()
        p = page("#/scanner")
        js_click(p, 'main a[href="#/series"]')
        check("40 lien vers la racine d'un autre onglet : change d'onglet", p, hash="#/series", tab="series", last="#/series|series")
        sys_back(p); check("40b Retour -> Collection", p, hash="#/collection/cartes", tab="collection")
        p.close()
        c.close()

        # collection vide : départ sur Scanner, Collection dessous
        c = context(seed=False)
        p = c.new_page(); p.on("pageerror", lambda e: errs.append(str(e)))
        p.goto(base); p.wait_for_function("() => window.__cardex && document.documentElement.classList.contains('ready')"); settle(p, 100)
        check("41 collection vide : départ sur Scanner", p, hash="#/scanner", tab="scan", back=False)
        sys_back(p); check("41b Retour -> Collection", p, hash="#/collection/cartes", tab="collection")
        sys_back(p); check("41c Retour -> quitte l'appli", p, hash="LEFT_APP:about:blank")
        c.close()
        shell(b, base, sample, errs)
        fixes(b, base, sample, errs)
        v3(b, base, sample, errs)
        b.close()

    print("erreurs JavaScript :", errs or "aucune")
    ok = sum(1 for _, r in results if r)
    print(f"{ok}/{len(results)} réussis")
    return 0 if ok == len(results) and not errs else 1


def rec(label, ok, info=""):
    results.append((label, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'}  {label}{f'  ({info})' if info != '' else ''}")


def shell(b, base, sample, errs):
    """Le reste de la coquille : thème, pastille du Marché, mise à jour des tuiles, mise à jour de l'appli, démarrage raté."""
    seed = "try { if (!localStorage.getItem('cardex.collection.v1')) localStorage.setItem('cardex.collection.v1', %s); localStorage.setItem('cardex.wishCheck.v1', String(Date.now())); } catch (e) {}" % json.dumps(json.dumps(sample))

    def ctx(**kw):
        c = b.new_context(viewport={"width": 390, "height": 844}, locale="fr-FR", **kw)
        c.route(BLOCK, lambda r: r.abort())
        c.add_init_script(seed)
        return c

    def ready(p):
        p.wait_for_function("() => window.__cardex && document.documentElement.classList.contains('ready')", timeout=20000)
        settle(p, 100)

    # thème : forcé avant le premier affichage, puis changé dans Réglages
    c = ctx(color_scheme="light")
    c.add_init_script("try { localStorage.setItem('cardex.prefs.v1', JSON.stringify({ theme: 'dark' })); } catch (e) {}")
    p = c.new_page(); p.on("pageerror", lambda e: errs.append(str(e)))
    first = {}
    p.on("domcontentloaded", lambda: first.update(p.evaluate("() => ({ t: document.documentElement.dataset.theme, m: [...document.querySelectorAll('meta[name=theme-color]')].map(m => m.content).join() })")))
    p.goto(base + "#/reglages"); ready(p)
    look = "() => ({ t: document.documentElement.dataset.theme || 'auto', m: [...document.querySelectorAll('meta[name=theme-color]')].map(m => m.content).join(), bg: getComputedStyle(document.body).backgroundColor })"
    s = p.evaluate(look)
    rec("50 thème sombre forcé avant le premier affichage", first.get("t") == "dark" and s["t"] == "dark" and s["m"] == "#0e0e11,#0e0e11" and s["bg"] == "rgb(14, 14, 17)", f"{first} {s}")
    p.click('[data-theme-set="light"]'); p.wait_for_timeout(100); s = p.evaluate(look)
    rec("51 Réglages › Clair", s["t"] == "light" and s["m"] == "#f6f6f7,#f6f6f7" and s["bg"] == "rgb(246, 246, 247)", s)
    p.click('[data-theme-set="auto"]'); p.wait_for_timeout(100); s = p.evaluate(look)
    rec("52 Réglages › Auto (suit le système)", s["t"] == "auto" and s["m"] == "#f6f6f7,#0e0e11" and s["bg"] == "rgb(246, 246, 247)", s)
    c.close()

    # pastille d'Acheter : une envie dans sa fourchette (WishDB), puis retirée
    c = ctx()
    p = c.new_page(); p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(base); ready(p)
    p.wait_for_timeout(1500)   # tâches de fond (abonnement à WishDB)
    p.evaluate("""() => window.WishDB.put({ key: 'sv03.5-025|normal', id: 'sv03.5-025', v: 2, name: 'Pikachu', setName: '151', setId: 'sv03.5',
        localId: '025', image: '', variant: 'normal', min: 0, max: 1, low: 0.2, trend: 0.25, checkedAt: Date.now(), inRange: true, createdAt: Date.now() })""")
    p.wait_for_timeout(400)
    s = p.evaluate("() => { const t = document.querySelector('.tabbar [data-tab=buy]'); return { bdg: !t.querySelector('.bdg').hidden, name: t.textContent.replace(/\\s+/g, ' ').trim() }; }")
    rec("53 envie dans sa fourchette -> pastille sur Acheter", s["bdg"] and "fourchette" in s["name"], s)
    tab(p, "buy"); js_click(p, 'main .ptabs a[href="#/acheter/envies"]')
    rec("54 point sur l'onglet Envies", p.evaluate("!!document.querySelector('#v-buy .ptabs a[href=\"#/acheter/envies\"] .dot')"))
    p.evaluate("() => window.WishDB.del('sv03.5-025|normal')"); p.wait_for_timeout(400)
    s = p.evaluate("() => ({ bdg: !document.querySelector('.tabbar [data-tab=buy] .bdg').hidden, dot: !!document.querySelector('#v-buy .ptabs .dot') })")
    rec("55 envie retirée -> plus de pastille", not s["bdg"] and not s["dot"], s)
    c.close()

    # changement de la collection : la tuile de la série est corrigée en place (sans nouveau rendu), « Annuler » marche
    c = ctx()
    p = c.new_page(); p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(base + "#/serie/sv03.5"); ready(p)
    tile = 'main a.tile[href="#/carte/sv03.5-002"]'
    p.wait_for_selector(tile, state="attached")
    miss0 = p.evaluate("s => document.querySelector(s).classList.contains('missing')", tile)
    shows = p.evaluate("__cardex.views.get('set').shows")
    js_click(p, tile); p.wait_for_selector('#v-card [data-f="normal"] [data-step="1"]')
    p.click('#v-card [data-f="normal"] [data-step="1"]'); p.wait_for_timeout(150)
    t = p.evaluate("() => ({ msg: document.querySelector('.toast .msg')?.textContent, act: document.querySelector('.toast .act')?.textContent })")
    rec("56 + sur la fiche -> toast avec « Annuler »", t["act"] == "Annuler" and "Ajoutée en Normale" in (t["msg"] or ""), t)
    sys_back(p)
    s = p.evaluate("s => { const t = document.querySelector(s); return { missing: t.classList.contains('missing'), label: t.getAttribute('aria-label') }; }", tile)
    rec("57 Retour : la tuile n'est plus « manquante », sans nouveau rendu", miss0 and not s["missing"] and p.evaluate("__cardex.views.get('set').shows") == shows and "possédée" in s["label"], s)
    js_click(p, tile); p.click('#v-card [data-f="normal"] [data-step="1"]'); p.wait_for_timeout(150)
    p.click(".toast .act"); p.wait_for_timeout(150)
    rec("58 « Annuler » rend la quantité d'avant", p.evaluate("__cardex && document.querySelector('#v-card [data-f=normal] .v').textContent") == "1")
    c.close()

    # mise à jour de l'appli : « Nouvelle version disponible · Recharger », puis rechargement sur la nouvelle version
    SW_VERSION["v"] = "test-1"
    c = b.new_context(viewport={"width": 390, "height": 844}, locale="fr-FR", service_workers="allow")
    c.add_init_script(seed)
    c.route(BLOCK, lambda r: r.abort())
    p = c.new_page(); p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(base); ready(p)
    try:
        p.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=15000)
        ctrl = True
    except Exception:
        ctrl = False
    rec("59 service worker installé et aux commandes", ctrl)
    SW_VERSION["v"] = "test-2"
    p.evaluate("() => navigator.serviceWorker.getRegistration().then(r => r && r.update())")
    try:
        p.wait_for_selector(".toast .act", timeout=15000)
        t = p.evaluate("() => ({ msg: document.querySelector('.toast .msg').textContent, act: document.querySelector('.toast .act').textContent })")
    except Exception:
        t = {}
    rec("60 nouvelle version -> toast « Nouvelle version disponible · Recharger »", t.get("msg") == "Nouvelle version disponible" and t.get("act") == "Recharger", t)
    if t:
        with p.expect_navigation(timeout=15000):
            p.click(".toast .act")
        ready(p)
        v = p.evaluate("""() => new Promise(res => { const ch = new MessageChannel(); navigator.serviceWorker.addEventListener('message', e => { if (e.data?.type === 'version') res(e.data.version); }, { once: true });
            navigator.serviceWorker.controller.postMessage({ type: 'version' }); setTimeout(() => res(null), 3000); })""")
        rec("61 « Recharger » : page rechargée sur la nouvelle version", v == "test-2", v)
    c.close()
    SW_VERSION["v"] = None

    # démarrage raté (fichier manquant) : un message plutôt qu'une page vide
    c = ctx()
    c.route(re.compile(r".*/js/main\.js$"), lambda r: r.fulfill(status=404, body="absent"))
    p = c.new_page()
    p.goto(base)
    try:
        p.wait_for_selector("#boot-fail", timeout=5000)
        ok = "pas pu démarrer" in p.inner_text("#boot-fail")
    except Exception:
        ok = False
    rec("62 main.js introuvable -> « Cardex n’a pas pu démarrer » + Recharger", ok)
    c.close()


def fixes(b, base, sample, errs):
    """Scénarios de la relecture du 25/11 : courses de la barre, feuille + autre onglet, hash ancien ou inconnu,
    ids avec « % », onglets principaux collants, focus d'une action, toast persistant, messages d'erreur, démarrage."""
    seed = "try { if (!localStorage.getItem('cardex.collection.v1')) localStorage.setItem('cardex.collection.v1', %s); localStorage.setItem('cardex.wishCheck.v1', String(Date.now())); } catch (e) {}" % json.dumps(json.dumps(sample))

    def ctx(**kw):
        c = b.new_context(viewport={"width": 390, "height": 844}, locale="fr-FR", service_workers="block", **kw)
        c.route(BLOCK, lambda r: r.abort())
        c.add_init_script(seed)
        return c

    def page(c, h=""):
        p = c.new_page()
        p.on("pageerror", lambda e: errs.append(str(e)))
        p.goto(base + h)
        p.wait_for_function("() => window.__cardex && document.documentElement.classList.contains('ready')", timeout=20000)
        settle(p, 100)
        return p

    bar = """() => ({ hash: location.hash, title: document.getElementById('bar-title').textContent, back: !document.querySelector('.appbar .back').hidden,
        doc: document.title, view: document.documentElement.dataset.view, sheet: !!window.__cardex.sheet.isOpen(),
        dlg: document.getElementById('sheet').open, d: history.state && history.state.d, vis: document.querySelector('main .view:not([hidden])')?.id })"""

    # 70–73 une vue quittée pendant son chargement ne touche plus à la barre (ni maintenant, ni au retour du cache)
    c = ctx(); p = page(c, "#/series")
    DELAY.update(re=r"/data/sets/sv02\.json", ms=1500)
    p.evaluate("() => { window.__cardex.router.go('#/serie/sv02'); setTimeout(() => history.back(), 250); }")
    p.wait_for_timeout(2600); settle(p)
    s = p.evaluate(bar)
    rec("70 série lente, Retour avant la fin : barre de Séries intacte", s["hash"] == "#/series" and s["title"] == "Séries" and not s["back"], s)
    DELAY.update(re=None, ms=0)
    go(p, "#/serie/sv03.5"); sys_back(p)
    s = p.evaluate(bar)
    rec("71 puis une autre série et Retour : Séries sans ← (cache sain)", s["hash"] == "#/series" and s["title"] == "Séries" and not s["back"], s)
    DELAY.update(re=r"/data/sets/sv02\.json", ms=1500)
    p.evaluate("() => { window.__cardex.router.go('#/carte/sv02-001'); setTimeout(() => document.querySelector('.tabbar [data-tab=\"buy\"]').click(), 250); }")
    p.wait_for_timeout(2600); settle(p)
    s = p.evaluate(bar)
    rec("72 fiche lente, onglet Acheter avant la fin : barre d'Acheter intacte", s["hash"] == "#/acheter/sorties" and s["title"] == "Acheter" and not s["back"], s)
    DELAY.update(re=None, ms=0)
    tab(p, "series"); p.wait_for_timeout(300); settle(p)
    s = p.evaluate(bar)
    rec("73 retour sur Séries : la fiche abandonnée est refaite (titre de la carte, ←)", s["hash"] == "#/carte/sv02-001" and s["back"] and s["title"] not in ("Carte", "Acheter", ""), s)
    c.close()

    # 74–77 feuille ouverte + lien vers la racine d'un autre onglet, puis Retour ; « Voir » d'un toast ; onglet actif
    c = ctx(); p = page(c, "#/collection/cartes")
    p.evaluate("""async () => { const s = await import('./js/core/sheet.js'); const d = await import('./js/core/dom.js');
        s.openSheet({ title: 'Pas la bonne ?', body: d.html`<a id="lnk" href="#/series?q=pikachu">Chercher par nom</a>` }); }""")
    settle(p, 300); p.click("#lnk"); settle(p, 400)
    s = p.evaluate(bar)
    rec("74 lien d'une feuille vers Séries : feuille fermée, Séries affichée", s["hash"] == "#/series?q=pikachu" and s["vis"] == "v-sets" and not s["sheet"] and not s["dlg"] and s["d"] == 0, s)
    sys_back(p); s = p.evaluate(bar)
    rec("75 puis Retour -> Collection (écran et adresse d'accord)", s["hash"] == "#/collection/cartes" and s["vis"] == "v-collection" and s["title"] == "Collection", s)
    p.evaluate("""() => { window.__cardex.sheet.infoSheet('Info', 'texte');
        window.__cardex.toast('Pikachu est dans ta fourchette', { action: 'Voir', onAction: () => window.__cardex.router.openRoot('#/acheter/envies') }); }""")
    settle(p, 300); p.click(".toast .act"); settle(p, 400)
    s = p.evaluate(bar)
    rec("76 « Voir » d'un toast pendant une feuille : Envies, feuille fermée", s["hash"] == "#/acheter/envies" and s["vis"] == "v-buy" and not s["dlg"], s)
    sys_back(p); s = p.evaluate(bar)
    rec("76b puis Retour -> Collection", s["hash"] == "#/collection/cartes" and s["vis"] == "v-collection", s)
    tab(p, "series"); go(p, "#/serie/sv03.5")
    p.click(".appbar .more"); p.wait_for_selector("dialog.sheet[open]")
    p.evaluate("() => window.__cardex.router.switchTab('series')"); settle(p, 300)
    s = p.evaluate(bar)
    rec("77 onglet actif touché pendant une feuille (sous-page) : racine affichée", s["hash"] == "#/series?q=pikachu" and s["vis"] == "v-sets" and not s["back"] and not s["dlg"] and s["d"] == 0, s)
    c.close()

    # 78–80 hash ancien ou inconnu tapé
    c = ctx(); p = page(c)
    tab(p, "buy")
    p.evaluate("() => { location.hash = '#wishlist'; }"); settle(p, 300)
    s = p.evaluate(bar)
    rec("78 #wishlist tapé pendant Acheter -> Envies, pas d'entrée en plus", s["hash"] == "#/acheter/envies" and s["d"] == 0, s)
    sys_back(p); s = p.evaluate(bar)
    rec("78b puis Retour -> Collection", s["hash"] == "#/collection/cartes", s)
    tab(p, "series")
    p.evaluate("() => { location.hash = '#/nimporte/quoi'; }"); settle(p, 300)
    s = p.evaluate(bar)
    rec("79 hash inconnu tapé : annulé, Séries reste (profondeur 0)", s["hash"] == "#/series" and s["d"] == 0 and s["vis"] == "v-sets", s)
    sys_back(p); s = p.evaluate(bar)
    rec("80 puis Retour -> Collection (pas de doublon de Séries)", s["hash"] == "#/collection/cartes", s)
    c.close()

    # 81–84 ids avec « % » (exu-%3F) : lien encodé une fois, décodé une fois ; ancien lien non encodé ; « % » isolé
    c = ctx(); p = page(c, "#/serie/exu")
    t = "main a.tile[data-card=\"exu-%3F\"]"
    p.wait_for_selector(t, state="attached")
    s = p.evaluate("s => { const a = document.querySelector(s); return { href: a.getAttribute('href'), label: a.getAttribute('aria-label'), cap: a.querySelector('.cap').textContent }; }", t)
    rec("81 tuile exu-%3F : lien encodé, « ? » dans le nom accessible et la légende", s["href"] == "#/carte/exu-%253F" and ", ?," in s["label"] and "%" not in s["label"] and "%" not in s["cap"], s)
    js_click(p, t); p.wait_for_timeout(300)
    s = p.evaluate(bar)
    rec("82 clic -> fiche Zarbi (pas « introuvable »)", s["title"] == "Zarbi" and s["back"], s)
    c.close()
    c = ctx(); p = page(c, "#/carte/exu-%3F")
    s = p.evaluate(bar)
    rec("83 ancien lien profond #/carte/exu-%3F -> fiche Zarbi", s["title"] == "Zarbi", s)
    n_err = len(errs)
    p.evaluate("() => { location.hash = '#/carte/abc%'; }"); settle(p, 600)
    s = p.evaluate(bar)
    txt = p.evaluate("() => document.querySelector('main .view:not([hidden])').innerText")
    rec("84 #/carte/abc% : pas d'exception, message de la fiche", len(errs) == n_err and "Écran indisponible" not in txt and s["vis"] == "v-card", s)
    c.close()

    # 85–86 onglets principaux collés sous la barre, cibles de 44 px
    c = ctx(); p = page(c, "#/collection/cartes")
    p.evaluate("() => scrollTo(0, 400)"); p.wait_for_timeout(300)
    s = p.evaluate("""() => { const t = document.querySelector('#v-collection .ptabs'); return { top: Math.round(t.getBoundingClientRect().top),
        bar: Math.round(document.querySelector('.appbar').getBoundingClientRect().bottom), y: Math.round(scrollY),
        h: [...t.querySelectorAll('a')].map(a => Math.round(a.getBoundingClientRect().height)),
        shadow: getComputedStyle(document.querySelector('.appbar')).boxShadow }; }""")
    rec("85 onglets principaux collés sous la barre après défilement", s["y"] >= 300 and s["top"] == s["bar"] and s["shadow"] == "none", s)
    rec("86 onglets principaux : 44 px de haut", all(h >= 44 for h in s["h"]), s["h"])
    c.close()

    # 87 updateAction garde le focus clavier ; 88 le toast persistant revient après un toast passager
    c = ctx(); p = page(c, "#/produit/719691")
    p.focus(".appbar .acts [data-act='0']")
    p.evaluate("async () => { const a = await import('./js/core/appbar.js'); a.updateAction(0, { pressed: true, icon: 'star-fill', label: 'Ne plus suivre' }); }")
    s = p.evaluate("() => { const e = document.activeElement; return { act: e?.dataset?.act ?? null, pressed: e?.getAttribute('aria-pressed'), label: e?.getAttribute('aria-label'), use: e?.querySelector('use')?.getAttribute('href') }; }")
    rec("87 updateAction : bouton mis à jour en place, focus gardé", s == {"act": "0", "pressed": "true", "label": "Ne plus suivre", "use": "#i-star-fill"}, s)
    p.evaluate("() => { window.__cardex.toast('Nouvelle version disponible', { action: 'Recharger', ms: 0 }); window.__cardex.toast('Ajoutée', { ms: 600 }); }")
    first = p.evaluate("() => document.querySelector('.toast .msg')?.textContent")
    p.wait_for_timeout(3200)
    again = p.evaluate("() => [...document.querySelectorAll('.toast:not(.out) .msg')].map(m => m.textContent)")
    rec("88 toast persistant mis de côté puis revenu", first == "Ajoutée" and again == ["Nouvelle version disponible"], [first, again])
    c.close()

    # 89–90 messages d'erreur : module absent / erreur dans la vue ; 91 une vue sans onChange n'est pas redessinée
    c = ctx()
    c.route(re.compile(r".*/js/views/deck\.js$"), lambda r: r.fulfill(status=404, body="absent"))
    p = page(c, "#/collection/decks")
    go(p, "#/deck/1")
    txt = p.evaluate("() => document.querySelector('#v-deck').innerText")
    rec("89 module de vue absent : « Un fichier de l’appli n’a pas pu être chargé »", "pas pu être chargé" in txt and "Réessayer" in txt, " ".join(txt.split())[:80])
    c.close()
    c = ctx(); p = page(c, "#/series")
    go(p, "#/serie/sv03.5")
    p.evaluate("() => { const v = window.__cardex.views.get('set'); v.mod._show = v.mod.show; v.mod.show = async () => { throw new Error('essai'); }; }")
    go(p, "#/serie/sv02")
    txt = p.evaluate("() => document.querySelector('#v-set').innerText")
    rec("90 erreur dans la vue : « Cet écran n’a pas pu s’afficher » + Réessayer", "pas pu s’afficher" in txt and "pas pu être chargé" not in txt, " ".join(txt.split())[:80])
    p.evaluate("() => { const v = window.__cardex.views.get('set'); v.mod.show = v.mod._show; }")
    p.click("#v-set [data-retry]"); settle(p, 600)
    s = p.evaluate("() => ({ err: !!document.querySelector('#v-set .view-err'), failed: document.querySelector('#v-set').classList.contains('failed'), tiles: document.querySelectorAll('#v-set a.tile').length })")
    rec("90b Réessayer : la série s'affiche (structure de la vue gardée)", not s["err"] and not s["failed"] and s["tiles"] > 0, s)
    tab(p, "scan")
    shows = p.evaluate("__cardex.views.get('scan').shows")
    # vague 2 : toutes les vues ont un onChange ; on le retire au Scanner le temps du test (comportement de main.js)
    p.evaluate("() => { const m = window.__cardex.views.get('scan').mod; m._onChange = m.onChange; delete m.onChange; }")
    p.evaluate("async () => { const col = await import('./js/state/collection.js'); col.add({ id: 'sv03.5-004', localId: '004', name: 'Bulbizarre', setId: 'sv03.5', image: '' }, 'normal', 1); }")
    p.wait_for_timeout(300); settle(p)
    rec("91 vue sans onChange (Scanner) : pas redessinée sous les yeux", p.evaluate("__cardex.views.get('scan').shows") == shows and p.evaluate("__cardex.views.get('scan').stale"))
    p.evaluate("() => { const m = window.__cardex.views.get('scan').mod; m.onChange = m._onChange; delete m._onChange; }")
    c.close()

    # 92 démarrage : data/cardimg.json lent -> Séries et Collection s'affichent sans l'attendre (au plus 600 ms)
    DELAY.update(re=r"/data/cardimg\.json", ms=5000)
    for h, sel, limit in (("#/series", "#v-sets a.row", 1500), ("#/collection/cartes", "#v-collection a.tile", 2000)):
        c = ctx(); p = c.new_page(); p.on("pageerror", lambda e: errs.append(str(e)))
        p.goto(base + h)
        try:
            p.wait_for_selector(sel, timeout=4000)
            ms = p.evaluate("() => Math.round(performance.now())")
        except Exception:
            ms = None
        rec(f"92 {h} : premier contenu sans attendre la table des images", ms is not None and ms < limit, f"{ms} ms")
        c.close()
    DELAY.update(re=None, ms=0)


def v3(b, base, sample, errs):
    """SPEC-ETAPE1 §3 : onglets Acheter et Investir, Decks dans Collection, liens profonds, redirections des anciennes
    adresses, piles gardées par la version précédente, pastilles des onglets (setTabBadge)."""
    seed = "try { if (!localStorage.getItem('cardex.collection.v1')) localStorage.setItem('cardex.collection.v1', %s); localStorage.setItem('cardex.wishCheck.v1', String(Date.now())); } catch (e) {}" % json.dumps(json.dumps(sample))

    def ctx(**kw):
        c = b.new_context(viewport={"width": 390, "height": 844}, locale="fr-FR", service_workers="block", **kw)
        c.route(BLOCK, lambda r: r.abort())
        c.add_init_script(seed)
        return c

    def page(c, h=""):
        p = c.new_page()
        p.on("pageerror", lambda e: errs.append(str(e)))
        p.goto(base + h)
        p.wait_for_function("() => window.__cardex && document.documentElement.classList.contains('ready')", timeout=20000)
        settle(p, 100)
        return p

    def ready(p):
        p.wait_for_function("() => window.__cardex && document.documentElement.classList.contains('ready')", timeout=20000)
        settle(p, 150)

    def ck(label, p, **want):
        return check(label, p, **want)

    # 100 la barre d'onglets : cinq onglets, dans l'ordre, avec leurs racines ; ni Marché ni Decks
    c = ctx(); p = page(c)
    s = p.evaluate("""() => [...document.querySelectorAll('.tabbar .tab')].map(a => [a.dataset.tab, a.getAttribute('href'), a.querySelector('.lb').textContent, !!a.querySelector('svg.i > *')])""")
    rec("100 onglets : Collection · Séries · Scanner · Acheter · Investir", s == [
        ["collection", "#/collection/cartes", "Collection", True], ["series", "#/series", "Séries", True], ["scan", "#/scanner", "Scanner", True],
        ["buy", "#/acheter/sorties", "Acheter", True], ["invest", "#/investir/portefeuille", "Investir", True]], s)
    tab(p, "buy"); ck("100b Acheter : racine Sorties, sans ←", p, hash="#/acheter/sorties", tab="buy", back=False, last="#/acheter/sorties|buy", title="Acheter · Cardex")
    tab(p, "invest"); ck("100c Investir : racine Portefeuille, sans ←", p, hash="#/investir/portefeuille", tab="invest", back=False, last="#/investir/portefeuille|invest", title="Investir · Cardex")
    s = p.evaluate("() => [...document.querySelectorAll('#v-invest .ptabs a')].map(a => [a.textContent, a.getAttribute('href'), a.getAttribute('aria-current')])")
    rec("100d sous-onglets d'Investir : Portefeuille · Indices · Cotes · Outils", [x[0] for x in s] == ["Portefeuille", "Indices", "Cotes", "Outils"] and s[0][2] == "page", s)
    tab(p, "buy")
    s = p.evaluate("() => [...document.querySelectorAll('#v-buy .ptabs a')].map(a => [a.textContent, a.getAttribute('href')])")
    rec("100e sous-onglets d'Acheter : Sorties · Scellé · Envies", [x[0] for x in s] == ["Sorties", "Scellé", "Envies"], s)
    len0 = st(p)["len"]
    js_click(p, '#v-buy .ptabs a[href="#/acheter/envies"]')
    s = ck("100f sous-onglet Envies : remplacement (pas de nouvelle entrée)", p, hash="#/acheter/envies", tab="buy", back=False)
    rec("100g history.length inchangé", s["len"] == len0, f"{len0} -> {s['len']}")
    tab(p, "collection")
    s = p.evaluate("() => [...document.querySelectorAll('#v-collection .ptabs a')].map(a => a.textContent)")
    rec("100h Collection : Cartes · Pokédex · Doubles · Succès · Decks", s == ["Cartes", "Pokédex", "Doubles", "Succès", "Decks"], s)
    c.close()

    # 101 Decks dans Collection : même rangée d'onglets, contrôle segmenté des périodes, période retrouvée
    c = ctx(); p = page(c)
    len0 = st(p)["len"]
    js_click(p, '#v-collection .ptabs a[href="#/collection/decks"]')
    s = ck("101 Collection › Decks : racine (sans ←), onglet Collection", p, hash="#/collection/decks", tab="collection", back=False, last="#/collection/decks|collection")
    rec("101b remplacement (pas de nouvelle entrée)", s["len"] == len0, f"{len0} -> {s['len']}")
    s = p.evaluate("""() => ({ tabs: [...document.querySelectorAll('#v-decks .ptabs a')].map(a => [a.textContent, a.getAttribute('aria-current')]),
        seg: [...document.querySelectorAll('#v-decks .seg a')].map(a => [a.textContent, a.getAttribute('href'), a.getAttribute('aria-current')]) })""")
    rec("101c rangée de Collection (Decks courant) puis Méta actuelle · Saisons passées",
        [t[0] for t in s["tabs"]] == ["Cartes", "Pokédex", "Doubles", "Succès", "Decks"] and s["tabs"][4][1] == "page"
        and [x[0] for x in s["seg"]] == ["Méta actuelle", "Saisons passées"] and s["seg"][0][2] == "page" and s["seg"][1][1] == "#/collection/decks?periode=passees", s)
    js_click(p, '#v-decks .seg a[href="#/collection/decks?periode=passees"]')
    s = ck("101d Saisons passées : ?periode=passees, sans nouvelle entrée", p, hash="#/collection/decks?periode=passees", back=False, tab="collection")
    rec("101e history.length inchangé", s["len"] == len0, f"{len0} -> {s['len']}")
    js_click(p, '#v-decks .ptabs a[href="#/collection/cartes"]')
    ck("101f Decks -> Cartes par la rangée", p, hash="#/collection/cartes", last="#/collection/cartes|collection")
    href = p.evaluate("() => document.querySelector('#v-collection .ptabs a[data-sec=\"decks\"]').getAttribute('href')")
    rec("101g l'onglet Decks rouvre la période choisie", href == "#/collection/decks?periode=passees", href)
    js_click(p, '#v-collection .ptabs a[data-sec="decks"]')
    ck("101h retour sur Decks : Saisons passées", p, hash="#/collection/decks?periode=passees", last="#/collection/decks?periode=passees|collection")
    go(p, "#/deck/1")
    ck("101i page d'un deck : ← , onglet Collection", p, hash="#/deck/1", tab="collection", back=True)
    back_arrow(p); ck("101j ← -> Decks (Saisons passées)", p, hash="#/collection/decks?periode=passees", back=False)
    p.reload(); ready(p)
    ck("101k rechargement : Decks, période gardée", p, hash="#/collection/decks?periode=passees", tab="collection", back=False)
    ok = p.evaluate("() => document.querySelector('#v-decks .seg a[aria-current=\"page\"]')?.textContent") == "Saisons passées"
    rec("101l rechargement : Saisons passées sélectionnée", ok)
    c.close()
    c = ctx(); p = page(c, "#/deck/1")
    ck("101m lien profond vers un deck : Collection, ←", p, hash="#/deck/1", tab="collection", back=True)
    back_arrow(p); ck("101n ← -> #/collection/decks", p, hash="#/collection/decks", back=False)
    c.close()

    # 102 appui sur l'onglet actif : retour à sa racine (pile vidée), puis haut de page
    c = ctx(); p = page(c)
    tab(p, "buy"); js_click(p, '#v-buy .ptabs a[href="#/acheter/scelle"]')
    go(p, "#/produit/719691")
    ck("102 Acheter › Scellé > produit", p, hash="#/produit/719691", tab="buy", back=True, last="#/produit/719691|buy")
    tab(p, "buy"); ck("102b appui sur Acheter -> Scellé (racine de la pile), sans ←", p, hash="#/acheter/scelle", tab="buy", back=False)
    rec("102c profondeur 0", (st(p).get("state") or {}).get("d") == 0, st(p).get("state"))
    tab(p, "invest"); go(p, "#/outil/frais")
    ck("102d Investir > outil Frais de vente", p, hash="#/outil/frais", tab="invest", back=True, title="Frais de vente · Cardex")
    go(p, "#/carte/sv03.5-025")
    ck("102e puis une carte : reste dans Investir", p, hash="#/carte/sv03.5-025", tab="invest", back=True)
    tab(p, "invest"); ck("102f appui sur Investir -> Portefeuille", p, hash="#/investir/portefeuille", tab="invest", back=False)
    tab(p, "collection"); js_click(p, '#v-collection .ptabs a[href="#/collection/decks"]'); go(p, "#/deck/1")
    tab(p, "collection"); ck("102g appui sur Collection depuis un deck -> Decks", p, hash="#/collection/decks", tab="collection", back=False)
    scroll(p, 600); tab(p, "collection"); p.wait_for_timeout(700)
    ck("102h appui sur l'onglet actif à la racine -> haut de page", p, hash="#/collection/decks", y=0)
    c.close()

    # 103 liens profonds : parent dessous, puis la destination de départ
    for h, tb, parent, title in (("#/sortie/me07", "buy", "#/acheter/sorties", "Sortie · Cardex"),
                                 ("#/outil/frais", "invest", "#/investir/outils", "Frais de vente · Cardex"),
                                 ("#/outil/booster", "invest", "#/investir/outils", "Prix par booster · Cardex"),
                                 ("#/outil/fiscalite", "invest", "#/investir/outils", "Fiscalité · Cardex"),
                                 ("#/produit/719691", "buy", "#/acheter/scelle", None)):
        c = ctx(); p = page(c, h)
        want = {"hash": h, "tab": tb, "back": True, "last": f"{h}|{tb}"}
        if title:
            want["title"] = title
        ck(f"103 lien profond {h} : onglet {tb}, ←", p, **want)
        back_arrow(p); ck(f"103b ← -> {parent}", p, hash=parent, tab=tb, back=False)
        sys_back(p); ck("103c Retour -> Collection", p, hash="#/collection/cartes", tab="collection")
        c.close()

    # 104 #/sortie, #/outil, #/produit ouverts depuis les deux onglets : la page reste dans l'onglet d'où on l'ouvre
    c = ctx(); p = page(c)
    for tb, root in (("buy", "#/acheter/sorties"), ("invest", "#/investir/portefeuille")):
        for h in ("#/sortie/me07", "#/outil/frais", "#/produit/719691"):
            tab(p, tb)
            if st(p)["hash"] != root:
                tab(p, tb)
            go(p, h)
            ck(f"104 {h} depuis {tb} : reste dans {tb}", p, hash=h, tab=tb, back=True, last=f"{h}|{tb}")
            sys_back(p); ck(f"104b Retour -> {root}", p, hash=root, tab=tb, back=False)
    tab(p, "invest"); js_click(p, '#v-invest .ptabs a[href="#/investir/cotes"]')
    p.wait_for_selector('#v-invest a.row[href^="#/carte/"]', state="attached")
    js_click(p, '#v-invest a.row[href^="#/carte/"]')
    s = ck("104c Investir › Cotes > carte : reste dans Investir", p, tab="invest", back=True)
    rec("104d (une fiche carte)", s["hash"].startswith("#/carte/"), s["hash"])
    sys_back(p); ck("104e Retour -> Cotes", p, hash="#/investir/cotes", tab="invest")
    c.close()

    # 105 redirections : la fonction, puis chaque ancienne adresse ouverte par lien profond
    c = ctx(); p = page(c)
    cases = [("#/marche/cotes", "#/investir/cotes"), ("#/marche/cotes?filtre=baisse", "#/investir/cotes?filtre=baisse"),
             ("#/marche/mon-scelle", "#/investir/portefeuille"), ("#/marche/envies", "#/acheter/envies"), ("#wishlist", "#/acheter/envies"),
             ("#/marche/scelle?vue=pistes", "#/investir/indices"), ("#/marche/scelle?vue=pistes&langue=ja", "#/investir/indices"),
             ("#/marche/scelle", "#/acheter/scelle"), ("#/marche/scelle?vue=catalogue&type=etb&tri=prix", "#/acheter/scelle?type=etb&tri=prix"),
             ("#/marche/scelle?q=151&vue=catalogue", "#/acheter/scelle?q=151"),
             ("#/decks/actuelle", "#/collection/decks"), ("#/decks/actuelle?q=lugia&tri=prix", "#/collection/decks?q=lugia&tri=prix"),
             ("#/decks/passees", "#/collection/decks?periode=passees"),
             ("#/decks/passees?saison=1415&tri=prix", "#/collection/decks?periode=passees&saison=1415&tri=prix"),
             ("#/series?q=x", "#/series?q=x"), ("#/carte/sv03.5-025", "#/carte/sv03.5-025"), ("#/nimporte", "#/nimporte")]
    got = p.evaluate("cs => cs.map(([a]) => window.__cardex.router.redirect(a))", cases)
    bad = [(a, w, g) for (a, w), g in zip(cases, got) if g != w]
    rec("105 redirect() : 14 anciennes adresses, paramètres gardés (vue retirée), le reste inchangé", not bad, bad)
    c.close()
    tabs_of = {"#/investir/cotes": "invest", "#/investir/portefeuille": "invest", "#/acheter/envies": "buy", "#/investir/indices": "invest",
               "#/acheter/scelle?type=etb&tri=prix": "buy", "#/collection/decks": "collection", "#/collection/decks?periode=passees&saison=1415&tri=prix": "collection"}
    for old, new in (("#/marche/cotes", "#/investir/cotes"), ("#/marche/mon-scelle", "#/investir/portefeuille"), ("#/marche/envies", "#/acheter/envies"),
                     ("#wishlist", "#/acheter/envies"), ("#/marche/scelle?vue=pistes", "#/investir/indices"),
                     ("#/marche/scelle?vue=catalogue&type=etb&tri=prix", "#/acheter/scelle?type=etb&tri=prix"),
                     ("#/decks/actuelle", "#/collection/decks"), ("#/decks/passees?saison=1415&tri=prix", "#/collection/decks?periode=passees&saison=1415&tri=prix")):
        c = ctx(); p = page(c, old)
        ck(f"105b lien profond {old}", p, hash=new, tab=tabs_of[new], back=False, last=f"{new}|{tabs_of[new]}")
        if tabs_of[new] != "collection":
            sys_back(p); ck("105c Retour -> Collection", p, hash="#/collection/cartes", tab="collection")
        c.close()
    # hash tapé (hors routeur), router.go, lien cliqué, message 'navigate' du service worker
    c = ctx(); p = page(c)
    tab(p, "series")
    p.evaluate("() => { location.hash = '#/marche/mon-scelle'; }"); settle(p, 300)
    ck("105d #/marche/mon-scelle tapé depuis Séries -> Investir › Portefeuille", p, hash="#/investir/portefeuille", tab="invest", back=False)
    rec("105e profondeur 0", (st(p).get("state") or {}).get("d") == 0, st(p).get("state"))
    sys_back(p); ck("105f Retour -> Collection", p, hash="#/collection/cartes", tab="collection")
    tab(p, "series"); js_click(p, SET_LINK)
    p.evaluate("() => { location.hash = '#/decks/passees'; }"); settle(p, 300)
    ck("105g #/decks/passees tapé depuis une série -> Collection › Decks", p, hash="#/collection/decks?periode=passees", tab="collection", back=False)
    tab(p, "series"); go(p, "#/marche/envies")
    ck("105h router.go(#/marche/envies) depuis Séries : Envies empilée", p, hash="#/acheter/envies", tab="series", back=True)
    sys_back(p)
    p.evaluate("""() => { const a = document.createElement('a'); a.href = '#/marche/scelle?vue=catalogue&type=etb'; a.id = 'oldlnk'; a.textContent = 'x'; document.querySelector('main .view:not([hidden])').appendChild(a); }""")
    js_click(p, "#oldlnk")
    ck("105i lien <a href=#/marche/scelle…> -> Acheter › Scellé (onglet changé)", p, hash="#/acheter/scelle?type=etb", tab="buy", back=False)
    rec("105j catalogue affiché, puce du type choisie", p.evaluate("() => !document.querySelector('#v-buy .mk-cat').hidden && document.querySelector('#v-buy .mk-cchips [aria-pressed=\"true\"]')?.dataset.type") == "etb")
    c.close()

    # 106 piles gardées par la version précédente (sessionStorage 'cardex.nav' + entrées d'historique) : rechargement
    def old_session(p, entries, nav):
        p.evaluate("""([entries, nav]) => {
            history.replaceState(entries[0][0], '', entries[0][1]);
            for (const [s, h] of entries.slice(1)) history.pushState(s, '', h);
            sessionStorage.setItem('cardex.nav', typeof nav === 'string' ? nav : JSON.stringify(nav)); }""", [entries, nav])
        p.reload(); ready(p)

    c = ctx(); p = page(c)
    n_err = len(errs)
    old_session(p, [[{"d": 0, "y": 0, "t": "collection", "base": 1}, "#/collection/cartes"],
                    [{"d": 0, "y": 0, "t": "market"}, "#/marche/cotes?filtre=baisse"],
                    [{"d": 1, "y": 0, "from": "#/marche/cotes?filtre=baisse", "t": "market"}, "#/carte/sv03.5-025"]],
                {"stack": ["#/marche/cotes?filtre=baisse", "#/carte/sv03.5-025"], "ys": [0, 0], "tab": "market",
                 "memory": {"decks": {"s": ["#/decks/passees?saison=1415", "#/deck/1"], "y": [0, 0]},
                            "series": {"s": ["#/series", "#/serie/sv03.5"], "y": [0, 0]}, "collection": {"s": ["#/collection/cartes"], "y": [0]}}})
    ck("106 ancienne pile du Marché (Cotes > carte) rechargée : la carte, onglet Investir", p, hash="#/carte/sv03.5-025", tab="invest", back=True)
    sys_back(p); ck("106b Retour -> Investir › Cotes (adresse de l'entrée corrigée)", p, hash="#/investir/cotes?filtre=baisse", tab="invest", back=False, last="#/investir/cotes?filtre=baisse|invest")
    sys_back(p); ck("106c Retour -> Collection", p, hash="#/collection/cartes", tab="collection")
    tab(p, "series"); ck("106d Séries : pile gardée retrouvée", p, hash="#/serie/sv03.5", tab="series")
    tab(p, "invest"); ck("106e Investir : sa pile", p, hash="#/investir/cotes?filtre=baisse", tab="invest")
    nav = p.evaluate("() => JSON.parse(sessionStorage.getItem('cardex.nav'))")
    rec("106f pile enregistrée : plus d'onglet ni d'adresse anciens", not any(k in ("market", "decks") for k in nav.get("memory", {}))
        and nav.get("tab") in ("collection", "series", "scan", "buy", "invest")
        and not any("/marche/" in h or "/decks/" in h for m in nav.get("memory", {}).values() for h in m["s"]) and not any("/marche/" in h for h in nav["stack"]), nav)
    rec("106g aucune erreur JavaScript", len(errs) == n_err, errs[n_err:])
    c.close()

    c = ctx(); p = page(c)
    n_err = len(errs)
    old_session(p, [[{"d": 0, "y": 0, "t": "collection", "base": 1}, "#/collection/cartes"],
                    [{"d": 0, "y": 0, "t": "decks"}, "#/decks/passees?saison=1415"],
                    [{"d": 1, "y": 0, "from": "#/decks/passees?saison=1415", "t": "decks"}, "#/deck/1"]],
                {"stack": ["#/decks/passees?saison=1415", "#/deck/1"], "ys": [0, 0], "tab": "decks",
                 "memory": {"market": {"s": ["#/marche/envies", "#/carte/sv03.5-025"], "y": [0, 0]}}})
    ck("106h ancienne pile de Decks rechargée : le deck, onglet Collection", p, hash="#/deck/1", tab="collection", back=True)
    back_arrow(p); ck("106i ← -> Collection › Decks (Saisons passées)", p, hash="#/collection/decks?periode=passees&saison=1415", tab="collection", back=False)
    tab(p, "buy"); ck("106j Acheter : l'ancienne pile du Marché (Envies > carte) retrouvée", p, hash="#/carte/sv03.5-025", tab="buy", back=True)
    sys_back(p); ck("106k Retour -> Envies", p, hash="#/acheter/envies", tab="buy")
    rec("106l aucune erreur JavaScript", len(errs) == n_err, errs[n_err:])
    c.close()

    c = ctx(); p = page(c)
    n_err = len(errs)
    old_session(p, [[{"d": 0, "y": 0, "t": "collection", "base": 1}, "#/collection/cartes"],
                    [{"d": 0, "y": 0, "t": "market"}, "#/marche/zzz"],
                    [{"d": 2, "y": "x", "t": "market"}, "#/marche/mon-scelle"]],
                '{"stack": [5, null, "#/zzz"], "ys": "non", "tab": 7, "memory": {"market": 3, "x": {"s": "abc"}, "series": {"s": [null, "#/serie/sv03.5"]}}}')
    s = ck("106m pile illisible : rechargement sans erreur (Portefeuille)", p, hash="#/investir/portefeuille", tab="invest")
    sys_back(p); s = st(p)
    rec("106n puis Retour : un écran de l'appli, jamais d'erreur", s["hash"].startswith("#/") and s["last"] and len(errs) == n_err, [s["hash"], s["last"], errs[n_err:]])
    tab(p, "series"); ck("106o Séries : pile illisible oubliée, racine", p, hash="#/series", tab="series")
    rec("106p aucune erreur JavaScript", len(errs) == n_err, errs[n_err:])
    c.close()

    # 107 pastilles : plusieurs clés par onglet, point du sous-onglet de même clé, nom accessible, événement
    c = ctx(); p = page(c)
    p.wait_for_timeout(1200)            # tâches de fond (pastille des envies)
    tab(p, "buy")
    p.evaluate("() => window.__cardex.setTabBadge('buy', 'sorties', true, 'nouvelle sortie annoncée')")
    s = p.evaluate("""() => { const t = document.querySelector('.tabbar [data-tab=buy]');
        return { bdg: !t.querySelector('.bdg').hidden, name: t.textContent.replace(/\\s+/g, ' ').trim(),
                 dot: !!document.querySelector('#v-buy .ptabs a[href="#/acheter/sorties"] .dot'), dotName: document.querySelector('#v-buy .ptabs a[href="#/acheter/sorties"]').textContent,
                 env: !!document.querySelector('#v-buy .ptabs a[href="#/acheter/envies"] .dot'), has: window.__cardex.tabBadge('buy', 'sorties') }; }""")
    rec("107 setTabBadge('buy','sorties') : point sur Acheter et sur Sorties", s["bdg"] and s["dot"] and not s["env"] and s["has"]
        and s["name"] == "Acheter, nouvelle sortie annoncée" and "nouvelle sortie annoncée" in s["dotName"], s)
    p.evaluate("() => document.dispatchEvent(new CustomEvent('cardex:tab-badge', { detail: { tab: 'buy', key: 'envies', on: true, srText: 'une envie est dans ta fourchette' } }))")
    s = p.evaluate("""() => ({ name: document.querySelector('.tabbar [data-tab=buy]').textContent.replace(/\\s+/g, ' ').trim(),
        env: !!document.querySelector('#v-buy .ptabs a[href="#/acheter/envies"] .dot') })""")
    rec("107b deuxième clé par l'événement cardex:tab-badge : deux textes, point sur Envies", s["env"] and s["name"] == "Acheter, nouvelle sortie annoncée, une envie est dans ta fourchette", s)
    p.evaluate("() => window.__cardex.setTabBadge('buy', 'sorties', false)")
    s = p.evaluate("""() => ({ bdg: !document.querySelector('.tabbar [data-tab=buy] .bdg').hidden, name: document.querySelector('.tabbar [data-tab=buy]').textContent.replace(/\\s+/g, ' ').trim(),
        dot: !!document.querySelector('#v-buy .ptabs a[href="#/acheter/sorties"] .dot') })""")
    rec("107c une clé retirée : le point reste pour l'autre", s["bdg"] and not s["dot"] and s["name"] == "Acheter, une envie est dans ta fourchette", s)
    p.evaluate("() => window.__cardex.setTabBadge('buy', 'envies', false)")
    p.evaluate("() => window.__cardex.setTabBadge('invest', 'outils', true, 'nouvel outil')")
    s = p.evaluate("""() => ({ buy: !document.querySelector('.tabbar [data-tab=buy] .bdg').hidden, inv: !document.querySelector('.tabbar [data-tab=invest] .bdg').hidden,
        name: document.querySelector('.tabbar [data-tab=invest]').textContent.replace(/\\s+/g, ' ').trim(),
        bad: (window.__cardex.setTabBadge('market', 'x', true), document.querySelectorAll('.tabbar .bdg:not([hidden])').length) })""")
    rec("107d plus aucune clé : point retiré ; Investir a le sien ; onglet inconnu ignoré", not s["buy"] and s["inv"] and s["name"] == "Investir, nouvel outil" and s["bad"] == 1, s)
    tab(p, "invest")
    rec("107e point du sous-onglet Outils", p.evaluate("() => !!document.querySelector('#v-invest .ptabs a[href=\"#/investir/outils\"] .dot')"))
    c.close()

    # 108 feuilles ⓘ des nouveaux écrans et des conteneurs ; avertissement d'Investir ; plus aucun écran provisoire
    c = ctx(); p = page(c)
    DISC = ("Les cotes et évolutions affichées sont indicatives : elles viennent de ventes passées sur Cardmarket et ne préjugent pas des prix futurs. "
            "Les cartes et produits scellés ne sont pas des produits financiers : leur valeur peut baisser fortement et leur revente n’est jamais garantie. "
            "Cardex ne donne aucun conseil en investissement ni recommandation d’achat ou de vente ; les règles fiscales présentées sont générales, "
            "vérifie sur impots.gouv.fr ou auprès d’un professionnel.")
    for h, sel, title, disc in (("#/acheter/sorties", ".appbar .acts [data-act]:last-child", "Sorties", False),
                                ("#/investir/portefeuille", ".appbar .acts [data-act]:last-child", "Portefeuille", True),
                                ("#/investir/indices", ".appbar .acts [data-act]:last-child", "Indices", True),
                                ("#/investir/outils", ".appbar .acts [data-act]:last-child", "Outils", True),
                                ("#/sortie/me07", ".appbar .acts [data-act]:last-child", "Sortie", False),
                                ("#/outil/fiscalite", ".appbar .acts [data-act]:last-child", "Fiscalité", True)):
        p.evaluate("h => window.__cardex.open(h)", h); settle(p, 200)
        empty = p.evaluate("() => document.querySelector('main .view:not([hidden]) .mk-sec:not([hidden]) .empty b, main .view:not([hidden]) > .empty b')?.textContent || ''")
        p.click(sel); p.wait_for_selector("dialog.sheet[open]"); settle(p, 100)
        s = p.evaluate("() => ({ t: document.querySelector('dialog.sheet[open] h2, dialog.sheet[open] .sheet-title')?.textContent, body: document.querySelector('dialog.sheet[open]').innerText })")
        p.keyboard.press("Escape"); p.wait_for_function("() => !document.getElementById('sheet').open"); settle(p, 50)
        ok = (s["t"] or "").strip() == title and (DISC in s["body"]) == disc and empty != "Bientôt disponible"
        rec(f"108 {h} : feuille ⓘ « {title} »{' + avertissement' if disc else ''}, plus d'écran provisoire", ok, [s["t"], empty, DISC in s["body"]])
    js_click(p, 'main .view:not([hidden]) .tl-disc')
    rec("108b avertissement en bas de l'outil (texte exact)", p.evaluate("() => document.querySelector('#v-tool .tl-disc').textContent") == DISC)
    # les pistes ont quitté Acheter › Scellé pour Investir › Indices (INV) : l'ancien lien y mène
    p.evaluate("h => window.__cardex.open(h)", "#/marche/scelle?vue=pistes"); settle(p, 400)
    ck("108c ancien lien des pistes -> Investir › Indices", p, hash="#/investir/indices", tab="invest", back=False)
    p.wait_for_selector('#v-invest .iv-pistes .mk-idea', state='attached', timeout=15000)
    rec("108d pistes affichées dans Indices", p.evaluate("() => !!document.querySelector('#v-invest .mk-sec[data-sec=\"indices\"] .iv-pistes .mk-idea')"))
    c.close()
    # 108e outil inconnu (« constructor » compris : pas une clé d'objet) : « Outil introuvable » et un chemin vers la liste
    c = ctx(); p = page(c, "#/outil/constructor")
    ck("108e lien profond #/outil/constructor : « Outil introuvable », ←", p, hash="#/outil/constructor", tab="invest", back=True, title="Outil introuvable · Cardex")
    s = p.evaluate("() => [document.querySelector('#v-tool .empty b')?.textContent, document.querySelector('#v-tool .empty [data-back]')?.textContent, !!document.querySelector('#v-tool .tl-disc')]")
    rec("108f état vide « Outil introuvable » (pas « Bientôt disponible »), bouton « Voir les outils », avertissement", s == ["Outil introuvable", "Voir les outils", True], s)
    js_click(p, "#v-tool .empty [data-back]")
    ck("108g « Voir les outils » -> Investir › Outils", p, hash="#/investir/outils", tab="invest", back=False)
    c.close()

    # 109 message 'navigate' du service worker (clic sur une ancienne notification d'envie) : redirigé vers Acheter
    c = ctx(); p = page(c, "#/series")
    p.wait_for_timeout(4500)            # registerSW() est lancé au repos
    p.evaluate("() => navigator.serviceWorker.dispatchEvent(new MessageEvent('message', { data: { type: 'navigate', url: location.origin + '/index.html#/marche/envies' } }))")
    settle(p, 300)
    ck("109 message navigate #/marche/envies -> Acheter › Envies", p, hash="#/acheter/envies", tab="buy", back=False, last="#/acheter/envies|buy")
    sys_back(p); ck("109b Retour -> Collection", p, hash="#/collection/cartes", tab="collection")
    c.close()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # console Windows (cp1252)
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    httpd = serve(a.port)
    try:
        code = run(f"http://127.0.0.1:{a.port}/index.html", a.headed)
    finally:
        httpd.shutdown()
    sys.exit(code)


if __name__ == "__main__":
    main()
