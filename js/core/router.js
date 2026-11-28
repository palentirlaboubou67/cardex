// Routeur : routes en hash, vrai historique (le Retour d'Android marche), une pile par onglet, destination de départ fixe.
// Version corrigée de FINAL-design §4.3 bis (23 scénarios), adaptée aux routes de SPEC-ETAPE1 §3, avec en plus :
//  - les feuilles (entrée d'historique au même hash : Retour les ferme ; naviguer depuis une feuille la ferme d'abord) ;
//  - un lien profond pose ses parents en dessous (carte → série → Séries), puis la destination de départ ;
//  - la position de défilement est gardée dans chaque entrée (Retour, Avancer, rechargement, retour sur un onglet) ;
//  - un hash posé de l'extérieur vers une racine d'onglet (notification) change d'onglet ; un hash inconnu est annulé ;
//  - les anciennes adresses (Marché, Decks, #wishlist) sont redirigées partout : liens, hash tapé, notification,
//    entrées d'historique et piles gardées de la version précédente (redirect()).
const START = 'collection';
export const ROOT = {
  collection: '#/collection/cartes', series: '#/series', scan: '#/scanner',
  buy: '#/acheter/sorties', invest: '#/investir/portefeuille',
};
export const TABS = Object.keys(ROOT);
const ROOT_VIEWS = new Set(['collection', 'decks', 'sets', 'scan', 'buy', 'invest']);
const setOf = id => (id.includes('-') ? id.slice(0, id.lastIndexOf('-')) : '');
const dec = s => { try { return decodeURIComponent(s); } catch { return s; } };
const ID = /^[\w.%!-]+$/;
// id de carte d'un segment d'URL : décodé une fois (exu-%253F → exu-%3F) ; un ancien lien non encodé
// (#/carte/exu-%3F, que le décodage changerait en « exu-? », impossible) est gardé tel quel
const idOf = s => { const d = dec(s); return ID.test(d) || !ID.test(s) ? d : s; };

// Liens internes : l'id est encodé une fois dans l'URL, param() / cardId() le décodent une fois.
export const cardHref = (id, finish) => `#/carte/${encodeURIComponent(id)}${finish ? `?finition=${encodeURIComponent(finish)}` : ''}`;
export const setHref = id => `#/serie/${encodeURIComponent(id)}`;
export const param = (r, i = 1) => dec(r?.m?.[i] ?? '');            // segment i de la route, décodé (jamais d'exception)
export const cardId = r => idOf(r?.m?.[1] ?? '');                    // #/carte/:id → id du catalogue
const ROUTES = [ // [regex, vue, onglet (null = reste dans la pile d'où on l'ouvre), parent pour un lien profond]
  [/^#\/collection\/(cartes|pokedex|doubles|succes)$/, 'collection', 'collection'],
  [/^#\/collection\/(decks)$/, 'decks', 'collection'],
  [/^#\/pokemon\/(\d+)$/, 'poke', 'collection', () => '#/collection/pokedex'],
  [/^#\/reglages$/, 'settings', 'collection', () => '#/collection/cartes'],
  [/^#\/deck\/([^/?]+)$/, 'deck', 'collection', () => '#/collection/decks'],
  [/^#\/series$/, 'sets', 'series'],
  [/^#\/serie\/([^/?]+)$/, 'set', 'series', () => '#/series'],
  [/^#\/carte\/([^/?]+)$/, 'card', null, m => (setOf(idOf(m[1])) ? setHref(setOf(idOf(m[1]))) : '#/series')],
  [/^#\/scanner$/, 'scan', 'scan'],
  [/^#\/acheter\/(sorties|scelle|envies)$/, 'buy', 'buy'],
  [/^#\/sortie\/([^/?]+)$/, 'release', 'buy', () => '#/acheter/sorties'],
  [/^#\/produit\/(\d+)$/, 'product', null, () => '#/acheter/scelle'],
  [/^#\/investir\/(portefeuille|indices|cotes|outils)$/, 'invest', 'invest'],
  [/^#\/outil\/([\w-]+)$/, 'tool', 'invest', () => '#/investir/outils'],
];

// Anciennes adresses (liens, favoris, piles gardées, notifications) -> nouvelles. Le chemin est comparé à la regex ;
// to(q) renvoie le nouveau chemin et peut modifier q (paramètres gardés sauf mention contraire).
const REDIRECTS = [
  [/^#wishlist$/, () => '#/acheter/envies'],
  [/^#\/marche\/cotes$/, () => '#/investir/cotes'],
  [/^#\/marche\/mon-scelle$/, () => '#/investir/portefeuille'],
  [/^#\/marche\/envies$/, () => '#/acheter/envies'],
  // Pistes : vers les indices (aucun de leurs paramètres n'y a de sens) ; sinon le catalogue, sans « vue »
  [/^#\/marche\/scelle$/, q => {
    if (q.get('vue') === 'pistes') { for (const k of [...q.keys()]) q.delete(k); return '#/investir/indices'; }
    q.delete('vue');
    return '#/acheter/scelle';
  }],
  [/^#\/decks\/actuelle$/, () => '#/collection/decks'],
  [/^#\/decks\/passees$/, q => {
    const rest = [...q.entries()].filter(([k]) => k !== 'periode');
    for (const k of [...q.keys()]) q.delete(k);
    q.set('periode', 'passees');
    for (const [k, v] of rest) q.append(k, v);
    return '#/collection/decks';
  }],
];
// onglets de la version précédente (entrées d'historique, piles gardées) : Decks est dans Collection ; le Marché va
// dans l'onglet de la racine de sa pile (Acheter ou Investir), décidé au rechargement (alias), Investir sinon
const OLD_TABS = { decks: 'collection', market: 'invest' };
let alias = {};
const tabOf = t => (ROOT[t] ? t : alias[t] || OLD_TABS[t] || START);

// hash d'une ancienne adresse -> hash de la nouvelle (le même hash s'il n'y a rien à faire)
export function redirect(hash) {
  if (typeof hash !== 'string' || !hash.startsWith('#')) return hash;
  const i = hash.indexOf('?');
  const path = i < 0 ? hash : hash.slice(0, i);
  for (const [re, to] of REDIRECTS) {
    if (!re.test(path)) continue;
    const q = new URLSearchParams(i < 0 ? '' : hash.slice(i + 1));
    const p = to(q);
    const s = q.toString();
    return p + (s ? `?${s}` : '');
  }
  return hash;
}

// r = { hash, path, view, tab, parent, m, q (URLSearchParams), root (racine d'onglet) } ou null
export function parse(hash = location.hash) {
  const i = hash.indexOf('?');
  const path = i < 0 ? hash : hash.slice(0, i);
  for (const [re, view, tab, parent] of ROUTES) {
    const m = path.match(re);
    if (m) return { hash, path, view, tab, parent, m, q: new URLSearchParams(i < 0 ? '' : hash.slice(i + 1)), root: ROOT_VIEWS.has(view) };
  }
  return null;
}
export const isRoot = r => !!r && ROOT_VIEWS.has(r.view);

let stack = [], ys = [], memory = {}, tab = START;
let pendingTab = null, pendingGo = null, pendingParams = null;
let curD = 0;                                       // profondeur de l'entrée de la page affichée (hors feuille)
let renderView = async () => {}, deps = {}, started = false;
let busy = false, busyT = 0, seq = 0, quietUntil = 0, scrollT = 0;
const lock = () => { busy = true; clearTimeout(busyT); busyT = setTimeout(() => { busy = false; }, 800); };
const unlock = () => { busy = false; clearTimeout(busyT); };
const yNow = () => Math.round(scrollY);
const save = () => { try { sessionStorage.setItem('cardex.nav', JSON.stringify({ stack, ys, memory, tab, alias })); } catch {} };
const ownerTab = r => r.tab || parse(r.parent?.(r.m) || '')?.tab || START;
const sheetEntry = () => !!history.state?.sheet;
export const currentTab = () => tab;
export const depth = () => history.state?.d || 0;
export const isBusy = () => busy;
if (typeof history !== 'undefined') history.scrollRestoration = 'manual';

// chaîne des parents d'une route jusqu'à la racine de son onglet : [racine, …, route]
function chainOf(r) {
  const out = [r.hash];
  for (let p = r, n = 0; p?.parent && n < 6; n++) { const h = p.parent(p.m); out.unshift(h); p = parse(h); }
  return out;
}

// deps = { hasCards(), isSheetOpen(), hideSheet(), onParams(hash) }
export async function start(render, d = {}) {
  renderView = render; deps = d;
  if (sheetEntry()) await dropSheetEntry();            // rechargé sur une feuille : on retire son entrée
  if (!started) {
    started = true;
    addEventListener('popstate', onPop);
    addEventListener('scroll', onScroll, { passive: true });
  }
  let saved = null; try { saved = JSON.parse(sessionStorage.getItem('cardex.nav')); } catch {}
  const st = history.state;
  const r = parse(redirect(location.hash)) || parse(defaultRoute());
  if (st?.t && Array.isArray(saved?.stack)) {         // rechargement : piles, onglet et défilement gardés
    const dd = Math.max(0, Number(st.d) || 0);
    // piles de la version précédente : adresses redirigées, onglets disparus rattachés à leur nouvel onglet
    alias = saved.alias && typeof saved.alias === 'object' ? { ...saved.alias } : {};
    const old = saved.stack.slice(0, dd + 1);
    if (!ROOT[st.t] && !alias[st.t]) {
      const root = parse(redirect(String(old[0] || '')));
      alias[st.t] = root?.root ? root.tab : ownerTab(r);
    }
    tab = tabOf(st.t);
    stack = fixStack(old, dd); ys = (Array.isArray(saved.ys) ? saved.ys : []).slice(0, dd + 1).map(y => Number(y) || 0);
    memory = fixMemory(saved.memory);
    stack[dd] = r.hash;
    history.replaceState({ ...st, t: tab }, '', r.hash);
    curD = dd;
    save();
    return show(st.y || 0, { kind: 'start' });
  }
  // ouverture (lien profond compris) : destination de départ en bas, puis la racine de l'onglet et les parents
  tab = ownerTab(r);
  memory = {};
  const chain = chainOf(r);
  if (tab !== START) {
    history.replaceState({ d: 0, y: 0, t: START, base: 1 }, '', ROOT[START]);
    history.pushState({ d: 0, y: 0, t: tab }, '', chain[0]);
  } else history.replaceState({ d: 0, y: 0, t: tab }, '', chain[0]);
  chain.slice(1).forEach((h, i) => history.pushState({ d: i + 1, y: 0, from: chain[i], t: tab }, '', h));
  stack = chain.slice(); ys = chain.map(() => 0); curD = chain.length - 1; save();
  return show(0, { kind: 'start' });
}

// pile de l'onglet courant gardée par la version précédente : chaque adresse redirigée ; une adresse illisible
// prend celle d'en dessous (la profondeur doit rester celle de l'historique)
function fixStack(list, dd) {
  const out = [];
  for (let i = 0; i <= dd; i++) {
    const to = typeof list[i] === 'string' ? redirect(list[i]) : '';
    out.push(parse(to) ? to : out[i - 1] || ROOT[tab]);
  }
  return out;
}
// piles des autres onglets : adresses redirigées (illisibles : retirées), rangées sous leur onglet actuel ;
// une pile sans racine d'onglet, ou dont l'onglet a déjà la sienne (Decks dans Collection), est oubliée
function fixMemory(mem) {
  const out = {};
  if (!mem || typeof mem !== 'object') return out;
  const keys = Object.keys(mem).sort((a, b) => (ROOT[a] ? 0 : 1) - (ROOT[b] ? 0 : 1));   // onglets actuels d'abord
  for (const k of keys) {
    const m = mem[k];
    if (!m || !Array.isArray(m.s)) continue;
    const s = [], y = [];
    m.s.forEach((h, i) => {
      const to = typeof h === 'string' ? redirect(h) : '';
      if (parse(to)) { s.push(to); y.push(Number(m.y?.[i]) || 0); }
    });
    const root = s.length ? parse(s[0]) : null;
    if (!root?.root) continue;
    if (!ROOT[k] && !alias[k]) alias[k] = root.tab;
    const t = tabOf(k);
    if (out[t] || root.tab !== t) continue;
    out[t] = { s, y };
  }
  return out;
}

// une feuille ouverte se ferme d'abord : par l'historique si elle y a son entrée (fn est relancée au popstate)
function afterSheet(fn) {
  if (!deps.isSheetOpen?.()) return false;
  if (sheetEntry()) { pendingGo = fn; lock(); history.back(); return true; }
  deps.hideSheet?.();
  return false;
}

// empile dans la pile de l'onglet courant (l'onglet ne change pas : une carte ouverte depuis Séries reste dans Séries)
export function go(hash, { replace = false } = {}) {
  if (busy) return;
  hash = redirect(hash);
  if (afterSheet(() => go(hash, { replace }))) return;
  const st = history.state || { d: 0, t: tab };
  const d0 = st.d || 0;
  try { history.replaceState({ ...st, y: yNow() }, ''); } catch {}
  ys[d0] = yNow();
  const d = replace ? d0 : d0 + 1;
  (replace ? history.replaceState : history.pushState).call(history,
    { d, y: 0, from: replace ? st.from : location.hash, t: tab }, '', hash);
  stack = stack.slice(0, d); stack[d] = hash;
  ys = ys.slice(0, d); ys[d] = 0;
  curD = d;
  save();
  return show(0, { kind: replace ? 'replace' : 'push' });
}

// le ← de la barre d'app
export function back() {
  if (busy) return;
  if (deps.isSheetOpen?.() && sheetEntry()) { lock(); history.back(); return; }
  if (depth() > 0) { lock(); history.back(); return; }
  const r = parse();
  if (r?.parent) return go(r.parent(r.m), { replace: true });   // ouvert sans historique : on monte au parent
}

// onglet du bas : bascule (pile mémorisée) ; sur l'onglet actif : remonte à la racine, puis en haut de page
export function switchTab(t) {
  if (busy || !ROOT[t]) return;
  if (afterSheet(() => switchTab(t))) return;               // lien ou toast dans une feuille : elle se ferme d'abord
  const d = depth();
  if (t === tab) {
    if (d > 0) { lock(); history.go(-d); }
    else scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    return;
  }
  ys[d] = yNow();
  memory[tab] = { s: stack.slice(), y: ys.slice() };
  pendingTab = t;
  const toBottom = d + (tab !== START ? 1 : 0);            // l'entrée du bas = racine de la destination de départ
  if (toBottom > 0) { lock(); history.go(-toBottom); } else applyTab();
}

// lien vers la racine d'un autre onglet (ex. « Scanner une carte ») : change d'onglet, pile remise à cette racine
export function openRoot(hash) {
  if (busy) return;
  hash = redirect(hash);
  const r = parse(hash);
  if (!r?.root || r.tab === tab) return go(hash);
  if (afterSheet(() => openRoot(hash))) return;
  memory[r.tab] = { s: [r.hash], y: [0] };
  switchTab(r.tab);
}

function applyTab() {
  const t = pendingTab; pendingTab = null;
  tab = t;                                                  // l'onglet possède sa pile, même quand elle finit sur une carte
  const m = memory[t]?.s?.length ? memory[t] : { s: [ROOT[t]], y: [0] };
  const chain = m.s, yy = Array.isArray(m.y) ? m.y : [];
  if (t === START) history.replaceState({ d: 0, y: yy[0] || 0, t }, '', chain[0]);
  else {
    history.replaceState({ d: 0, y: 0, t: START, base: 1 }, '', ROOT[START]);
    history.pushState({ d: 0, y: yy[0] || 0, t }, '', chain[0]);
  }
  chain.slice(1).forEach((h, i) => history.pushState({ d: i + 1, y: yy[i + 1] || 0, from: chain[i], t }, '', h));
  stack = chain.slice(); ys = chain.map((_, i) => yy[i] || 0); curD = chain.length - 1; save();
  return show(ys[ys.length - 1] || 0, { kind: 'tab' });
}

const real = s => !!s && typeof s === 'object' && s.d != null;

function onPop() {
  unlock();
  if (pendingTab) return applyTab();
  let s = history.state, over = 0;
  if (deps.isSheetOpen?.()) {
    deps.hideSheet?.();
    if (real(s) && !s.sheet) {                              // Retour a fermé une feuille (même hash) : pas de nouveau rendu
      if (pendingParams) { const h = pendingParams; pendingParams = null; replaceHash(h); }
      if (pendingGo) { const f = pendingGo; pendingGo = null; f(); }
      return;
    }
    over = 1;                                               // un hash est arrivé par-dessus la feuille : son entrée reste dessous
  }
  pendingGo = null; pendingParams = null;
  if (real(s) && s.sheet) {                                 // entrée d'une feuille déjà fermée (Retour/Avancer) : sautée
    if (s.d < curD) { lock(); history.back(); }
    return;
  }
  if (real(s)) {                                            // entrée de la version précédente : adresse et onglet repris
    const to = redirect(location.hash);
    if (to !== location.hash || !ROOT[s.t]) {
      if (!ROOT[s.t] && !alias[s.t] && parse(to)?.root) alias[s.t] = parse(to).tab;   // sans pile gardée : sa racine
      s = { ...s, t: tabOf(s.t) };
      history.replaceState(s, '', parse(to) ? to : ROOT[s.t]);
    }
  }
  if (!real(s)) {                                           // simple fragment : <a href>, hash tapé, notification
    const to = redirect(location.hash);
    if (to !== location.hash) history.replaceState(null, '', to);
    const r = parse();
    if (!r) { lock(); history.go(-(1 + over)); return; }    // hash inconnu : annulé (l'écran ne change pas)
    if (r.root) return crossTab(r, over);                   // racine d'onglet (même l'onglet courant) : pile refaite
    const prev = Math.max(0, stack.length - 1);
    if (over) stack[prev + 1] = stack[prev];                // l'entrée morte de la feuille compte dans la profondeur
    history.replaceState({ d: prev + 1 + over, y: 0, from: stack[prev], t: tab }, '');
    s = history.state;
  }
  if (s.t && s.t !== tab) { memory[tab] = { s: stack.slice(), y: ys.slice() }; tab = s.t; stack = []; ys = []; }
  stack = stack.slice(0, s.d + 1); stack[s.d] = location.hash;
  ys = ys.slice(0, s.d + 1); ys[s.d] = s.y || 0;
  curD = s.d;
  save();
  show(s.y || 0, { kind: 'pop' });
}

// hash venu de l'extérieur vers une racine d'onglet : on redescend en bas puis on reconstruit cet onglet
// (over = 1 quand l'entrée d'une feuille fermée entre-temps est encore dans l'historique)
function crossTab(r, over = 0) {
  const prevDepth = Math.max(0, stack.length - 1);
  memory[tab] = { s: stack.slice(), y: ys.slice() };
  memory[r.tab] = { s: [r.hash], y: [0] };
  pendingTab = r.tab;
  lock();
  history.go(-(prevDepth + 1 + over + (tab !== START ? 1 : 0)));
}

// filtres, tri, mode d'affichage : dans l'URL sans nouvelle entrée (rechargement et Retour les retrouvent)
export function setParams(obj) {
  const r = parse();
  if (!r) return;
  for (const [k, v] of Object.entries(obj)) {
    if (v == null || v === '' || v === false) r.q.delete(k);
    else r.q.set(k, v === true ? '1' : String(v));
  }
  const s = r.q.toString();
  const h = r.path + (s ? `?${s}` : '');
  if (h === location.hash) return;
  if (deps.isSheetOpen?.() && sheetEntry()) pendingParams = h;   // reporté sur la page sous la feuille à sa fermeture
  replaceHash(h);
}
function replaceHash(h) {
  try { history.replaceState(history.state, '', h); } catch {}
  if (!sheetEntry()) { stack[depth()] = location.hash; save(); }
  deps.onParams?.(location.hash);
}

async function show(y, info = {}) {
  const r = parse();
  if (!r) { const to = redirect(location.hash); return go(parse(to) ? to : ROOT[tab] || ROOT[START], { replace: true }); }
  const my = ++seq;
  try { await renderView(r, tab, info); } catch (e) { console.error(e); }
  if (my !== seq) return;
  quietUntil = performance.now() + 700;
  await new Promise(res => requestAnimationFrame(() => { if (my === seq) scrollTo(0, y); res(); }));
}

// défilement mémorisé dans l'entrée courante (après une pause), pour Retour, Avancer et le rechargement
function onScroll() {
  clearTimeout(scrollT);
  scrollT = setTimeout(() => {
    if (busy || pendingTab || performance.now() < quietUntil || deps.isSheetOpen?.()) return;
    const st = history.state;
    if (!st || st.sheet || st.d == null || st.y === yNow()) return;
    try { history.replaceState({ ...st, y: yNow() }, ''); } catch { return; }
    ys[st.d] = yNow();
  }, 250);
}

function dropSheetEntry() {
  return new Promise(res => {
    const done = () => { clearTimeout(t); removeEventListener('popstate', done); res(); };
    const t = setTimeout(done, 500);
    addEventListener('popstate', done);
    history.back();
  });
}

function defaultRoute() {
  return deps.hasCards?.() === false ? ROOT.scan : ROOT[START];
}
