// Démarrage de Cardex : thème, routeur, vues (chargées à la demande et gardées en cache), barre d'onglets,
// liens internes, tâches de fond (succès, valeur du jour, envies), service worker et annonce des mises à jour.
import * as router from './core/router.js';
import { setBar, getBar, focusTitle, barSignal, barOf } from './core/appbar.js';
import * as sheet from './core/sheet.js';
import { toast } from './core/toast.js';
import { whenIdle, nextPaint } from './core/idle.js';
import { html, enhance } from './core/dom.js';
import { icon, injectSprite } from './core/icons.js';
import * as collection from './state/collection.js';
import * as prefs from './state/prefs.js';
import * as images from './data/images.js';

// ---------- Thème (le script en tête de index.html l'a déjà posé avant le premier affichage) ----------
const THEME_COLOR = { light: '#f6f6f7', dark: '#0e0e11' };
export function applyTheme(t = prefs.get('theme', 'auto')) {
  const forced = t === 'light' || t === 'dark' ? t : null;
  const root = document.documentElement;
  if (forced) root.dataset.theme = forced; else delete root.dataset.theme;
  for (const m of document.querySelectorAll('meta[name="theme-color"]')) {
    m.content = THEME_COLOR[forced || (/dark/.test(m.media) ? 'dark' : 'light')];
  }
}

// ---------- Vues : un module par route, une <section> par vue, gardée en cache ----------
// Contrat (SPEC §3.1) : mount(el) une fois ; show(r, el) à chaque nouvelle route (appelle setBar, résout quand le
// premier écran est dans le DOM) ; hide() quand une autre vue s'affiche ; onChange(events) pour la collection.
// r.signal (AbortSignal) est annulé dès que la route change : la vue le passe à setBar({ …, signal: r.signal })
// (une barre posée après coup par une vue quittée est ignorée), à ses fetch, et s'arrête après chaque await
// si r.signal.aborted. Filet de sécurité : quand un show() périmé se termine, la barre de la vue courante est remise.
// Retour sur une vue qui montre encore les mêmes paramètres (et dont le show() était allé au bout) : show() n'est
// PAS rappelée (DOM et défilement intacts), la barre d'app est remise telle quelle et resume?(r, el) est appelée.
// Collection modifiée : onChange(events) de chaque vue montée ; une vue SANS onChange est seulement marquée périmée
// (refaite à son prochain affichage) : une vue qui montre la collection doit donc définir onChange.
const FILES = {
  collection: 'collection', poke: 'pokemon', settings: 'reglages', sets: 'series', set: 'serie', card: 'carte',
  scan: 'scanner', buy: 'acheter', release: 'sortie', product: 'produit', invest: 'investir', tool: 'outil',
  decks: 'decks', deck: 'deck',
};
// Decks est une section de Collection (même rangée d'onglets) : même titre que les autres sections
const TITLES = {
  collection: 'Collection', poke: 'Pokémon', settings: 'Réglages', sets: 'Séries', set: 'Série', card: 'Carte',
  scan: 'Scanner', buy: 'Acheter', release: 'Sortie', product: 'Produit', invest: 'Investir', tool: 'Outil',
  decks: 'Collection', deck: 'Deck',
};
// vues qui affichent des images de cartes : leur premier affichage attend un peu la table des images
const IMG_VIEWS = new Set(['collection', 'poke', 'set', 'card', 'buy', 'invest', 'decks', 'deck']);
const views = new Map();            // nom -> { el, mod, loading, hash, bar, ok, stale, shows }
const log = [];                     // « hash|onglet » de chaque rendu (tests)
let outlet = null, current = null, token = 0, rendering = 0, ctl = null;
const safe = fn => { try { return fn(); } catch (e) { console.error(e); } };

// table des images (data/cardimg.json) : jamais plus de 600 ms d'attente ; arrivée en retard → vignettes corrigées
let imgReady = false;
const imgSoon = () => (imgReady ? null : Promise.race([images.ready, new Promise(r => setTimeout(r, 600))]));

// squelette affiché du démarrage jusqu'au premier show() (grille ou lignes selon la première route)
const GRID_VIEWS = new Set(['collection', 'poke', 'set']);
function bootSkeleton(view) {
  if (view === 'scan') return '';                 // le viseur a son propre fond
  const n = GRID_VIEWS.has(view) ? 9 : 7;
  const item = GRID_VIEWS.has(view)
    ? '<span class="sk-tile"><span class="sk-img"></span><span class="sk-l1"></span><span class="sk-l2"></span></span>'
    : '<span class="row sk-row"><span class="sk-a"></span><span class="body"><span class="sk-t"></span><span class="sk-s"></span></span></span>';
  const body = item.repeat(n);
  return `<div class="boot-sk" aria-busy="true" aria-label="Chargement">${TYPE_WARM}${GRID_VIEWS.has(view) ? `<div class="grid">${body}</div>` : `<div class="group">${body}</div>`}</div>`;
}
// Styles de texte des composants les plus courants, invisibles, mis en page avec le squelette : la première mise en
// page d'un style (taille, graisse, largeur de la police variable) coûte 2 à 5 ms à CPU ×4, et le premier écran d'une
// vue en demande une dizaine d'un coup. Préparés dans l'image du squelette (légère), ils ne pèsent plus sur la
// première image du contenu (SPEC §12 : aucune tâche de plus de 50 ms au démarrage).
const TYPE_WARM = '<div class="type-warm" aria-hidden="true">'
  + '<div class="summary"><span class="hero num">1 234,56 €</span><span class="meta">12 cartes · 3 séries</span></div>'
  + '<span class="cap"><b>Pikachu</b><span><i>025 · 151</i><em>1,23 €</em></span></span>'
  + '<div class="row"><span class="body"><span class="t">Écarlate et Violet</span><span class="s"><span>12 / 165 · 7 %</span></span></span><span class="end"><b class="price">12,34 €</b></span></div>'
  + '<div class="sect">Séries</div><span class="chip">Toutes <span class="n">12</span></span>'
  + '<nav class="ptabs"><a aria-current="page">Cartes</a><a>Pokédex</a></nav><span class="seg"><a aria-current="page">Toutes</a><a>Possédées</a></span>'
  + '<span class="fin">Holo</span><span class="caption">Mise à jour 25 nov.</span></div>';
const dropSkeleton = () => outlet?.querySelector(':scope > .boot-sk')?.remove();

function section(name) {
  let v = views.get(name);
  if (!v) {
    const el = document.createElement('section');
    el.className = 'view';
    el.id = `v-${name}`;
    el.hidden = true;
    el.setAttribute('aria-labelledby', 'bar-title');
    outlet.appendChild(el);
    v = { el, mod: null, loading: null, hash: null, bar: null, ok: false, stale: false, shows: 0 };
    views.set(name, v);
  }
  return v;
}

// Feuilles de style d'une vue (css/views/<fichier>.css) : ajoutées à sa première visite, pas au démarrage (les
// feuilles font ~16 Ko gzip avant le premier écran, SPEC §12 : 180 Ko). Chargées en même temps que le module de la vue ;
// show() attend le tout (jamais d'écran sans style). Les vues d'un même onglet partagent leurs feuilles.
// marche.css reste la feuille commune du scellé, des envies et des cotes (classes mk-*, sections .mk-view/.mk-sec) :
// Acheter, Investir, Sortie, Outil et Produit la chargent, puis leur feuille propre (SPEC-ETAPE1 §2).
const CSS_OF = {
  collection: 'collection', poke: 'collection', settings: 'collection', sets: 'series', set: 'series', card: 'carte',
  scan: 'scanner', buy: ['marche', 'acheter', 'sorties'], release: ['marche', 'sorties'], product: ['marche', 'acheter'],
  invest: ['marche', 'investir'], tool: ['marche', 'outil'], decks: 'decks', deck: 'decks',
};
const sheets = new Map();           // fichier -> promesse (rejetée si la feuille n'a pas pu être chargée)
function viewCss(name) {
  const f = CSS_OF[name];
  if (!f) return null;
  return Array.isArray(f) ? Promise.all(f.map(cssFile)) : cssFile(f);
}
function cssFile(f) {
  if (!sheets.has(f)) {
    const href = `css/views/${f}.css`;
    sheets.set(f, new Promise((res, rej) => {
      const old = document.querySelector(`link[rel="stylesheet"][href="${href}"]`);
      if (old?.sheet) { res(); return; }
      const link = old || Object.assign(document.createElement('link'), { rel: 'stylesheet', href });
      link.addEventListener('load', () => res(), { once: true });
      link.addEventListener('error', () => {      // hors ligne sans copie : on réessaiera (bouton « Réessayer »)
        sheets.delete(f);
        link.remove();
        rej(new Error(`Feuille de style introuvable : ${href}`));
      }, { once: true });
      if (!old) document.head.appendChild(link);
    }));
  }
  return sheets.get(f);
}

function loadView(name) {
  const v = section(name);
  if (v.mod) return Promise.resolve(v.mod);
  v.loading ??= import(`./views/${FILES[name]}.js`).then(m => {
    v.mod = m.default || m;
    safe(() => v.mod.mount?.(v.el));
    return v.mod;
  }).catch(e => { v.loading = null; throw e; });
  return v.loading;
}

// kind : 'load' (le module de la vue n'a pas pu être chargé) | 'show' (erreur dans la vue elle-même)
function failView(v, r, e, kind) {
  console.error(e);
  dropSkeleton();
  v.stale = true;
  v.ok = false;
  setBar({ title: TITLES[r.view] || 'Cardex', back: !r.root }, { signal: r.signal, shell: true });
  const msg = kind === 'load'
    ? (navigator.onLine === false ? 'Tu es hors ligne et cet écran n’est pas encore enregistré sur l’appareil.' : 'Un fichier de l’appli n’a pas pu être chargé.')
    : 'Cet écran n’a pas pu s’afficher.';
  const box = html`<div class="empty view-err" data-content><span class="ic">${icon('alert')}</span><b>Écran indisponible</b><p>${msg}</p><button type="button" class="btn" data-retry>Réessayer</button></div>`;
  // module absent : la section est vide ; erreur de la vue : sa structure (posée par mount) reste, masquée
  v.el.querySelector(':scope > .view-err')?.remove();
  if (kind === 'load' && !v.mod) v.el.innerHTML = String(box);
  else { v.el.insertAdjacentHTML('afterbegin', String(box)); v.el.classList.add('failed'); }
  v.el.querySelector('[data-retry]')?.addEventListener('click', () => {
    v.el.querySelector(':scope > .view-err')?.remove();
    v.el.classList.remove('failed');
    renderRoute(router.parse() || r, router.currentTab(), { kind: 'refresh' });
  }, { once: true });
}

// un show() périmé s'est terminé : si la dernière barre posée ne vient pas du rendu courant, on remet la sienne
function reassert() {
  const v = views.get(current);
  const sig = ctl?.signal;
  if (!v?.ok || !sig || sig.aborted || barSignal() === sig) return;
  const c = barOf(sig) || v.bar;
  if (c) setBar(c, { signal: sig, shell: true });
}

async function renderRoute(r, tab, info = {}) {
  const my = ++token;
  ctl?.abort();                                   // la vue précédente (encore en chargement) ne touche plus à rien
  const ac = ctl = new AbortController();
  r.signal = ac.signal;
  rendering++;
  // onglet principal touché au clavier qui mène à une autre vue (Collection › Decks) : le focus va sur le même onglet
  // de la nouvelle vue plutôt que sur le titre
  const fromTabs = info.kind === 'replace' && !!document.activeElement?.closest?.('main .ptabs');
  try {
    log.push(`${r.hash}|${tab}`);
    if (log.length > 400) log.splice(0, 200);
    highlightTab(tab);
    const root = document.documentElement;
    root.dataset.view = r.view;
    root.dataset.tab = tab;
    const prev = current;
    const v = section(r.view);
    if (prev && prev !== r.view) {
      const p = views.get(prev);
      if (p) {
        p.bar = getBar();
        p.el.hidden = true;
        if (p.mod?.hide) safe(() => p.mod.hide());
      }
    }
    current = r.view;
    v.el.hidden = false;
    const hit = v.ok && v.hash === r.hash && !v.stale && v.mod && (prev === r.view || v.bar);
    if (hit) {
      if (prev !== r.view) { setBar(v.bar, { signal: ac.signal, shell: true }); safe(() => v.mod.resume?.(r, v.el)); }
    } else {
      // barre par défaut (la vue la remplace)
      if (prev !== r.view || !v.mod) setBar({ title: TITLES[r.view] || 'Cardex', back: !r.root }, { signal: ac.signal, shell: true });
      v.ok = false;
      let mod;
      try {
        [mod] = await Promise.all([loadView(r.view), IMG_VIEWS.has(r.view) ? imgSoon() : null, viewCss(r.view)]);
      } catch (e) { if (my === token) failView(v, r, e, 'load'); return; }
      if (my !== token) return;
      dropSkeleton();
      if (v.el.classList.contains('failed')) { v.el.classList.remove('failed'); v.el.querySelector(':scope > .view-err')?.remove(); }
      v.hash = r.hash;
      v.stale = false;
      v.shows++;
      try { await mod.show(r, v.el); } catch (e) { if (my === token) failView(v, r, e, 'show'); else reassert(); return; }
      if (my !== token) { reassert(); return; }
      v.ok = true;
      v.bar = getBar();
    }
    if (my !== token) return;
    const tabFocus = fromTabs && prev !== r.view ? views.get(r.view)?.el.querySelector('.ptabs [aria-current="page"]') : null;
    if (tabFocus) tabFocus.focus({ preventScroll: true });
    else if (info.kind && info.kind !== 'start' && info.kind !== 'refresh' && (info.kind !== 'replace' || prev !== r.view)) focusTitle();
  } finally {
    rendering--;
  }
}

function highlightTab(tab) {
  for (const a of document.querySelectorAll('.tabbar [data-tab]')) {
    if (a.dataset.tab === tab) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
}

// ---------- Liens internes : tout passe par le routeur ----------
function onClick(e) {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const a = e.target instanceof Element ? e.target.closest('a[href]') : null;
  if (!a || (a.target && a.target !== '_self') || a.hasAttribute('download')) return;
  if (a.dataset.tab) { e.preventDefault(); router.switchTab(a.dataset.tab); return; }
  const href = router.redirect(a.getAttribute('href'));        // ancienne adresse (Marché, Decks) : la nouvelle
  if (!href.startsWith('#/')) return;
  e.preventDefault();
  if (href === location.hash) return;
  if (a.hasAttribute('data-replace')) { router.go(href, { replace: true }); return; }
  const r = router.parse(href);
  if (r?.root && r.tab !== router.currentTab() && !a.hasAttribute('data-push')) { router.openRoot(href); return; }
  router.go(href);
}

// ---------- Pastilles des onglets du bas (SPEC-ETAPE1 §3) ----------
// setTabBadge(tab, key, on, srText) : plusieurs sources (clés) par onglet ; le point est affiché si une clé au moins
// est active, et le nom accessible de l'onglet reçoit les textes des clés actives (« Acheter, une envie est dans ta
// fourchette, nouvelle sortie annoncée »). Chaque changement publie 'cardex:badge' (detail { tab, key, on }) : les
// conteneurs (Acheter, Investir) mettent le point de la sous-section de même clé. tabBadge(tab, key?) le lit.
// Un module qui n'est pas une vue (données, page de test) publie plutôt 'cardex:tab-badge' (même detail, avec srText)
// au lieu d'importer main.js.
const badges = new Map();           // onglet -> Map(clé -> texte pour les lecteurs d'écran)
export function setTabBadge(tab, key, on, srText = '') {
  if (!router.ROOT[tab] || !key) return;
  let m = badges.get(tab);
  if (!m) badges.set(tab, m = new Map());
  const text = String(srText || '');
  if (on ? m.get(key) === text : !m.has(key)) return;            // rien ne change
  if (on) m.set(key, text); else m.delete(key);
  paintBadge(tab);
  document.dispatchEvent(new CustomEvent('cardex:badge', { detail: { tab, key, on: !!on } }));
}
export const tabBadge = (tab, key) => (key == null ? !!badges.get(tab)?.size : !!badges.get(tab)?.has(key));
function paintBadge(tab) {
  const a = document.querySelector(`.tabbar [data-tab="${tab}"]`);
  if (!a) return;
  const m = badges.get(tab);
  const on = !!m?.size;
  if (!a.querySelector('.bdg')) a.insertAdjacentHTML('beforeend', '<i class="bdg" aria-hidden="true" hidden></i><span class="sr bdg-sr" hidden></span>');
  const sr = a.querySelector('.bdg-sr');
  a.querySelector('.bdg').hidden = !on;
  sr.hidden = !on;
  sr.textContent = on ? [...m.values()].filter(Boolean).map(t => `, ${t}`).join('') : '';
}
document.addEventListener('cardex:tab-badge', e => { const d = e.detail || {}; setTabBadge(d.tab, d.key, d.on, d.srText); });

// pastille « une envie est dans sa fourchette » : onglet Acheter et sous-section Envies
const WISH_SR = 'une envie est dans ta fourchette';
export async function refreshWishBadge() {
  let on = false;
  try { on = (await window.WishDB?.all?.() || []).some(w => w?.inRange); } catch {}
  setTabBadge('buy', 'envies', on, WISH_SR);
  return on;
}

// vérification des prix des envies : au plus toutes les 6 h, quand le navigateur est libre
const WISH_KEY = 'cardex.wishCheck.v1';
async function maybeCheckWishes() {
  const W = window.WishDB;
  if (!W?.check) return;
  let last = 0;
  try { last = +localStorage.getItem(WISH_KEY) || 0; } catch {}
  if (Date.now() - last < 6 * 3600e3) return;
  let list = [];
  try { list = await W.all(); } catch { return; }
  if (!list?.length) return;
  try { localStorage.setItem(WISH_KEY, String(Date.now())); } catch {}
  let hits = [];
  try { hits = (await W.check()) || []; } catch { return; }
  await refreshWishBadge();
  document.dispatchEvent(new CustomEvent('cardex:wishes', { detail: { hits } }));
  if (!hits.length) return;
  if ('Notification' in window && Notification.permission === 'granted') {
    try { const reg = await navigator.serviceWorker?.getRegistration?.(); if (reg) await W.notify(reg, hits); } catch {}
  }
  toast(hits.length === 1 ? `${hits[0].name} est dans ta fourchette` : `${hits.length} cartes sont dans ta fourchette`,
    { action: 'Voir', onAction: () => router.go('#/acheter/envies') });
}

// ---------- Enregistrement de la collection en échec : toast persistant (« Exporter ») ----------
// js/state/collection.js publie 'cardex:storage' (detail { error, message, repeat, recovered }) ; un problème vu au
// démarrage est aussi lisible dans storageState().message (l'événement a pu partir avant cet écouteur).
let storeToast = null, storeMsg = '';
function onStorage(d = {}) {
  if (d.recovered || !d.error) {                       // l'enregistrement remarche : le toast part
    if (d.recovered) { storeToast?.close(); storeToast = null; storeMsg = ''; }
    return;
  }
  const msg = d.message || collection.STORAGE_MESSAGES?.[d.error] || '';
  if (!msg || (storeToast && (d.repeat || msg === storeMsg))) return;
  storeToast?.close();
  storeMsg = msg;
  if (d.error === 'corrupt') {                         // information : une copie a été gardée (Réglages la propose)
    storeToast = toast(msg, { action: 'Réglages', ms: 10000, onAction: () => router.go('#/reglages') });
    return;
  }
  const act = d.error === 'readonly'
    ? { action: 'Réglages', onAction: () => { storeToast = null; storeMsg = ''; router.go('#/reglages'); } }
    : { action: 'Exporter', onAction: () => { storeToast = null; storeMsg = ''; safe(() => collection.exportFile()); } };
  storeToast = toast(msg, { ...act, ms: 0 });
}
function watchStorage() {
  addEventListener('cardex:storage', e => onStorage(e.detail));
  const st = safe(() => collection.storageState?.());
  if (st?.message) onStorage({ error: st.readOnly ? 'readonly' : st.error || st.notice, message: st.message });
}

// ---------- Service worker : hors ligne, et « Nouvelle version disponible · Recharger » ----------
function registerSW() {
  if (!('serviceWorker' in navigator) || !/^https?:$/.test(location.protocol)) return;
  const sw = navigator.serviceWorker;
  // clic sur une notification d'envie quand la fenêtre n'est pas contrôlée par le worker : il nous écrit
  sw.addEventListener('message', e => {
    if (e.data?.type !== 'navigate' || typeof e.data.url !== 'string') return;
    let h = '';
    try { h = router.redirect(new URL(e.data.url, location.href).hash); } catch { return; }
    const r = router.parse(h);
    if (!r || h === location.hash) return;
    if (r.root && r.tab !== router.currentTab()) router.openRoot(h); else router.go(h);
  });
  let controlled = !!sw.controller, reloading = false;
  sw.addEventListener('controllerchange', () => {
    if (!controlled) { controlled = true; return; }      // première installation : rien à recharger
    if (reloading) return;
    reloading = true;
    location.reload();
  });
  sw.register('sw.js').then(reg => {
    // « Recharger » : la version en place arrête son travail de fond (la nouvelle n'est activée qu'après), puis la
    // nouvelle prend la main (controllerchange -> rechargement)
    const offer = w => toast('Nouvelle version disponible', { action: 'Recharger', ms: 0, onAction: () => {
      try { sw.controller?.postMessage({ type: 'yield' }); } catch { /* rien */ }
      w.postMessage('activate-now');
    } });
    if (reg.waiting && sw.controller) offer(reg.waiting);
    reg.addEventListener('updatefound', () => {
      const w = reg.installing;
      w?.addEventListener('statechange', () => { if (w.state === 'installed' && sw.controller) offer(w); });
    });
    let checked = Date.now();
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && Date.now() - checked > 3600e3) { checked = Date.now(); reg.update().catch(() => {}); }
    });
  }).catch(() => {});
}

// ---------- Changements de la collection : chaque vue montée corrige son DOM ----------
// une vue sans onChange n'est jamais redessinée sous les yeux (caméra, saisie en cours) : refaite à son prochain affichage
function onCollection(events) {
  for (const v of views.values()) {
    if (!v.mod) continue;
    if (v.mod.onChange) safe(() => v.mod.onChange(events));
    else v.stale = true;
  }
  // sauvegarde de la v1 importée (ou collection v1 venue d'un autre onglet) : finitions revues tout de suite,
  // pas seulement au prochain démarrage
  if (idleStarted && events.some(e => e.type === 'reload')) checkFinishesSoon();
}

const hasCards = () => {
  const a = safe(() => collection.all());
  return (Array.isArray(a) ? a.length : a && typeof a === 'object' ? Object.keys(a).length : 0) > 0;
};

// Collection venue de la v1 : finitions revues d'après les fichiers des séries possédées (collection.repairFinishes)
async function checkFinishes() {
  if (!collection.needsFinishCheck?.()) return;
  const catalog = await import('./data/catalog.js');
  const ids = [...collection.ownedBySet().keys()];
  await catalog.loadSets(ids);
  let complete = true;
  for (const id of ids) {
    const s = catalog.setSync(id);
    if (!s || (s.live && !s.finishesKnown)) { complete = false; continue; }   // hors ligne, ou finitions inconnues
    collection.repairFinishes(s.cards);
  }
  if (complete) collection.finishCheckDone();
}
// une seule vérification à la fois (repairFinishes émet lui-même un 'reload') ; hors ligne : reprise au retour du réseau
let finishRun = null, idleStarted = false;
function checkFinishesSoon() {
  if (finishRun || !safe(() => collection.needsFinishCheck?.())) return;
  finishRun = checkFinishes().catch(e => console.error(e)).finally(() => { finishRun = null; });
}

function idleTasks() {
  idleStarted = true;
  checkFinishesSoon();
  addEventListener('online', checkFinishesSoon);
  import('./features/achievements.js').then(m => safe(() => m.init())).catch(e => console.error(e));
  import('./features/valuehistory.js').then(m => safe(() => m.init())).catch(e => console.error(e));
  // stockage persistant : seulement pour l'appli installée (Firefox afficherait une demande à chaque visite)
  if (matchMedia('(display-mode: standalone)').matches || navigator.standalone) {
    safe(() => navigator.storage?.persisted?.().then(p => p || navigator.storage.persist()).catch(() => {}));
  }
  safe(() => window.WishDB?.on?.(() => { refreshWishBadge(); }));   // envie ajoutée, retirée ou vérifiée
  refreshWishBadge().then(() => maybeCheckWishes());
  import('./data/calendar.js').then(m => m.refreshBadge()).catch(() => {});   // point « nouvelle sortie annoncée »
  registerSW();
  // les racines des onglets (et Decks, section de Collection) se chargent d'avance : changer d'onglet est immédiat
  whenIdle(() => {
    for (const n of ['collection', 'sets', 'scan', 'buy', 'invest', 'decks']) {
      import(`./views/${FILES[n]}.js`).catch(() => {});
      viewCss(n)?.catch(() => {});
    }
  });
}

// ---------- Tests (Playwright) ----------
let routing = false;                       // router.start() appelé (le démarrage a passé ses premières tâches)
const settled = async () => {
  for (let i = 0; i < 200; i++) {
    await new Promise(r => setTimeout(r, 25));
    if (routing && !router.isBusy() && !rendering) break;
  }
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
};
async function open(hash) {                // navigue comme une personne (onglet, puis lien)
  hash = router.redirect(hash);
  const r = router.parse(hash);
  if (!r) { location.hash = hash; return settled(); }
  if (r.root) {
    if (r.tab !== router.currentTab()) { router.switchTab(r.tab); await settled(); }
    if (router.depth() > 0) { router.switchTab(r.tab); await settled(); }
    if (location.hash !== hash) { router.go(hash, { replace: true }); await settled(); }
  } else { router.go(hash); await settled(); }
}

// ---------- Démarrage ----------
async function boot() {
  outlet = document.getElementById('outlet');
  injectSprite();
  enhance(document);
  applyTheme();
  safe(() => prefs.on?.((k, v) => { if (k === 'theme') applyTheme(v); }));
  sheet.useHistory(true);
  safe(() => images.installFallback?.(document));
  document.addEventListener('click', onClick);
  safe(() => collection.on(onCollection));
  safe(watchStorage);
  window.__cardex = { router, sheet, toast, views, log, settled, open, applyTheme, refreshWishBadge, setTabBadge, tabBadge, version: 2 };
  // squelette tout de suite ; le module de la première vue se charge pendant que la table des images arrive
  const first = router.parse(router.redirect(location.hash));
  outlet.insertAdjacentHTML('afterbegin', bootSkeleton(first?.view || (safe(() => collection.peekHasCards()) ? 'collection' : 'scan')));
  if (first) { import(`./views/${FILES[first.view]}.js`).catch(() => {}); viewCss(first.view)?.catch(() => {}); }
  images.ready.then(() => {
    imgReady = true;
    if (outlet.querySelector('.tile .card-ph')) import('./components/tile.js').then(m => m.refreshImages(outlet)).catch(e => console.error(e));
  });
  // SPEC §12 (aucune tâche de plus de 50 ms au démarrage) : la suite dans d'autres tâches. Le squelette est peint
  // d'abord (la coque est mise en page une fois pour toutes), puis la collection est lue (~20 ms avec 2 000 cartes à
  // CPU ×4), puis la première route est rendue.
  await nextPaint();
  safe(() => collection.warm?.());
  routing = true;
  await router.start(renderRoute, {
    hasCards,
    isSheetOpen: sheet.isOpen,
    hideSheet: sheet.hide,
    onParams: h => { const v = views.get(current); if (v) v.hash = h; },
  });
  document.documentElement.classList.add('ready');
  whenIdle(idleTasks, { timeout: 4000 });
}

boot();
