// Collection v3 (localStorage 'cardex.collection.v1').
// Schéma { v: 3, cards, sealed, watch, watchMeta, sales, savedAt, exportedAt?, tcg?, fixFin? } :
//   cards     { id: { id, qty: { finition: n }, addedAt, name, localId, setId, setName, setTotal, image, rarity, category, dexId } }
//   sealed    { idProduit: { id, qty, cost /* prix d'achat À L'UNITÉ, € | null */, at /* acheté le, 'YYYY-MM-DD' | '' */ } }
//   watch     [idProduit…] (ordre des suivis, lisible par la v2) ; watchMeta { 'idProduit': { since, target, note } } (un par suivi)
//   sales     [vente…] (journal des ventes, voir salesAll) ; tcg : scellé de l'ancienne version (ids TCGplayer) pas encore relié
// Migration v1 -> v3 et v2 -> v3 pure (migrate), au chargement et à l'import ; import validé (listes blanches, nombres
// bornés, textes ≤ 200 caractères, dates 'YYYY-MM-DD', plateformes connues) ; événements groupés par microtâche ;
// données dérivées mémorisées par révision ; sauvegarde protégée ; copie de secours d'un JSON illisible ; onglets synchronisés.
//
// API
//   FINISHES, PLATFORMS, STORAGE_KEY, STORAGE_MESSAGES
//   lecture   all() · get(id) · has(id) · qtyOf(id, finish?) · total(rec) · inSet(setId) · ownedBySet() · ownedByDex()
//             ownedByName() · normName(s) · value(rec) · stats() · ensurePrices() · rev() · lastSave() · lastExport()
//   écriture  setQty(card, finish, n) · add(card, finish, n = 1) · updateMeta(card)
//   scellé    sealedAll() · sealedGet(id) · sealedSet(id, { qty, cost, at } | null)
//   suivis    watching(id) · toggleWatch(id) → bool · watchList() → [id…]
//             watchGet(id) → { since: 'YYYY-MM-DD' | null, target: € | null, note: string } | null
//             watchSet(id, { target?, note? }) → { since, target, note }     (crée le suivi s'il manque ; clé absente = inchangée)
//   ventes    salesAll() → [vente…] (la plus récente d'abord) · saleGet(id) → vente | undefined
//             saleAdd(entry) → id · saleUpdate(id, patch) → bool · saleDel(id) → bool
//             sellSealed(idProduit, { qty, price, fees?, ship?, platform?, at?, name? }) → id de la vente
//             vente = { id, at, kind: 'sealed' | 'card', ref, finish?, name, qty, price /* € reçus, total */, fees, ship,
//                       platform, cost /* € payés pour les exemplaires vendus | null */, bought? /* acheté le */ }
//   ancien    legacySealed() · linkLegacySealed(map?) · needsFinishCheck() · repairFinishes(cards) · finishCheckDone()
//   fichier   exportText() · exportFile() · importText(text) → { cards, updated, sealed, watch, sales, skipped, salesSkipped, saved }
//             clearAll() → bool · migrate(doc, { strict })
//   stockage  warm() · peekHasCards() · storageState() · corruptText(key?) · deleteBackup(key) · discardCorrupt()
//             cleanLegacyCaches() ; événement window 'cardex:storage'
//   on(fn)    fn(events) une fois par microtâche ; events :
//             { type: 'qty', id, finish, before, after, added, removed } · { type: 'sealed', id } · { type: 'watch', id }
//             { type: 'sales', id } · { type: 'reload' } (import, effacement, autre onglet, finitions de la v1)
// Entrées invalides des fonctions nouvelles de la v3 (watchSet, sale*, sellSealed) : TypeError / RangeError, rien ne change.
import { FINISHES as FIN } from '../data/finishes.js';
import * as prices from '../data/prices.js';
import { metaSync, setIdOf, cardSync } from '../data/catalog.js';
import { dexNums, loaded as dexLoaded } from '../data/dex.js';
import { data as dataFile } from '../core/net.js';
import { norm } from '../core/format.js';

export const FINISHES = FIN;
const KEY = 'cardex.collection.v1';
export const STORAGE_KEY = KEY;
const ID_RE = /^[\w.%-]+-[\w.%!]+$/;          // « exu-! » (Zarbi « ! ») et « exu-%3F » existent
const PROD_RE = /^(?!(?:__proto__|constructor|prototype)$)[\w.-]{1,60}$/;   // produits scellés
const MAX_STR = 200;

// ---------- validation (chargement et import) ----------
const str = v => (typeof v === 'string' ? v.slice(0, MAX_STR) : '');
const strOk = v => typeof v === 'string' && v.length <= MAX_STR;
const toInt = (v, min, max) => {
  const n = typeof v === 'string' && /^\s*\d+\s*$/.test(v) ? Number(v) : v;
  return Number.isInteger(n) && n >= min && n <= max ? n : null;
};
const toQty = v => toInt(v, 1, 999) || 0;
const hasOwn = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
const plain = v => !!v && typeof v === 'object' && !Array.isArray(v);
// montant en euros : nombre fini, 0 ≤ v < 10 000 000, arrondi au centime ; sinon null
const MAX_EUR = 1e7;
const money = v => (typeof v === 'number' && Number.isFinite(v) && v >= 0 && v < MAX_EUR ? Math.round(v * 100) / 100 : null);
// date 'YYYY-MM-DD' qui existe au calendrier (1990–2099) ; sinon ''
const day = v => {
  if (typeof v !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return '';
  const y = +v.slice(0, 4);
  if (y < 1990 || y > 2099) return '';
  return new Date(Date.UTC(y, +v.slice(5, 7) - 1, +v.slice(8, 10))).toISOString().slice(0, 10) === v ? v : '';
};
const pad = n => String(n).padStart(2, '0');
const dayOf = ms => { const t = new Date(ms); return `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`; };   // jour local
const today = () => dayOf(Date.now());
// texte libre (note, nom d'une vente) : caractères de contrôle et d'inversion de sens retirés (retour à la ligne et
// tabulation gardés), bords nettoyés ; strict (import) : un texte de plus de 200 caractères est refusé (vide)
const CTRL = /[\u0000-\u0008\u000b-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g;
// coupé à 200 sans garder une moitié d'emoji (paire de substitution), bords nettoyés encore après la coupe :
// sinon le texte enregistré changerait à la relecture (migrate ne serait plus idempotente)
const cut = s => { const t = s.slice(0, MAX_STR), c = t.charCodeAt(t.length - 1); return c >= 0xd800 && c <= 0xdbff ? t.slice(0, -1) : t; };
const cleanText = (v, strict) => (typeof v !== 'string' || (strict && v.length > MAX_STR) ? '' : cut(v.replace(CTRL, '').trim()).trim());
// seule base d'image gardée : TCGdex FR (le résolveur déduit l'anglais et Scrydex de l'id) ; une sauvegarde piégée
// ne peut donc pas faire charger un autre hôte à chaque tuile
const IMG_BASE = 'https://assets.tcgdex.net/fr/';
const cleanUrl = v => (typeof v === 'string' && v.length <= MAX_STR && v.startsWith(IMG_BASE) && /^[\w:/.%!-]+$/.test(v) ? v : '');
const cleanDex = v => (Array.isArray(v) ? [...new Set(v.map(x => toInt(x, 1, 2000)).filter(Boolean))].slice(0, 6) : []);
const timeOk = v => Number.isFinite(v) && v > 0 && v < 4102444800000;
// date d'ajout absente ou invalide : celle du document (savedAt), sinon maintenant (document sans date)
const cleanTime = (v, dflt) => (timeOk(v) ? Math.floor(v) : dflt ?? Date.now());

function cleanRecord(rec, key, strict, t0) {
  if (!rec || typeof rec !== 'object' || Array.isArray(rec)) return null;
  const id = typeof rec.id === 'string' ? rec.id : key;
  if (typeof id !== 'string' || id.length > MAX_STR || !ID_RE.test(id)) return null;
  const qty = {};
  if (rec.qty && typeof rec.qty === 'object') for (const f of FINISHES) { const n = toQty(rec.qty[f]); if (n) qty[f] = n; }
  if (!Object.keys(qty).length) return null;
  const setId = setIdOf(id);
  const out = { id, qty, addedAt: cleanTime(rec.addedAt, t0) };
  for (const k of ['name', 'localId', 'setName', 'rarity', 'category']) {
    // à l'import : un texte trop long est refusé (vide), au chargement il est tronqué
    out[k] = strict ? (strOk(rec[k]) ? rec[k] : '') : str(rec[k]);
  }
  out.setId = setId;
  if (!out.localId) out.localId = id.slice(setId.length + 1);
  out.setTotal = toInt(rec.setTotal, 0, 9999);
  out.image = cleanUrl(rec.image);
  out.dexId = cleanDex(rec.dexId);
  return out;
}

function cleanSealed(key, e) {
  if (!e || typeof e !== 'object') return null;
  const raw = e.id ?? key;
  const id = typeof raw === 'number' && Number.isInteger(raw) && raw >= 0 && raw <= Number.MAX_SAFE_INTEGER ? raw
    : typeof raw === 'string' && PROD_RE.test(raw) ? raw : null;
  if (id === null) return null;
  const qty = toQty(e.qty);
  if (!qty) return null;
  return { id, qty, cost: money(e.cost), at: day(e.at) };   // cost : prix d'achat à l'unité
}

const cleanWatchId = w => (typeof w === 'number' && Number.isInteger(w) && w >= 0 && w <= Number.MAX_SAFE_INTEGER ? w
  : typeof w === 'string' && PROD_RE.test(w) ? w : null);

// détails d'un suivi (v3) ; since0 : date par défaut (suivi venu d'une v2 : jour de son dernier enregistrement)
function cleanMeta(m, since0, strict) {
  const o = plain(m) ? m : {};
  const t = money(o.target);
  return { since: day(o.since) || since0 || null, target: t ? t : null, note: cleanText(o.note, strict) };
}
const newMeta = () => ({ since: today(), target: null, note: '' });

// ---------- journal des ventes (v3) ----------
export const PLATFORMS = ['cardmarket', 'ebay', 'vinted', 'leboncoin', 'main-propre', 'autre'];
const SALE_ID_RE = /^[A-Za-z0-9_-]{1,40}$/;
const MAX_SALES = 5000;               // ~1,2 Mo : le stockage (~5 Mo) est partagé par tout le domaine
const saleIdOnce = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8).padEnd(6, '0')}`;
// montant facultatif : absent = valeur par défaut ; présent mais invalide = undefined (la vente est refusée)
const optMoney = (v, dflt) => (v === undefined || v === null ? dflt : money(v) ?? undefined);

// -> [vente, ''] ou [null, champ refusé]
function checkSale(e, strict) {
  if (!plain(e)) return [null, 'entrée'];
  const id = typeof e.id === 'string' && SALE_ID_RE.test(e.id) ? e.id : null;
  if (!id) return [null, 'id'];
  const at = day(e.at);
  if (!at) return [null, 'at'];
  const kind = e.kind === 'sealed' || e.kind === 'card' ? e.kind : null;
  if (!kind) return [null, 'kind'];
  const ref = kind === 'sealed' ? cleanWatchId(e.ref)
    : typeof e.ref === 'string' && e.ref.length <= MAX_STR && ID_RE.test(e.ref) ? e.ref : null;
  if (ref === null) return [null, 'ref'];
  const qty = toQty(e.qty);
  if (!qty) return [null, 'qty'];
  const price = money(e.price);
  if (price === null) return [null, 'price'];
  const fees = optMoney(e.fees, 0), ship = optMoney(e.ship, 0), cost = optMoney(e.cost, null);
  if (fees === undefined) return [null, 'fees'];
  if (ship === undefined) return [null, 'ship'];
  if (cost === undefined) return [null, 'cost'];
  const out = { id, at, kind, ref };
  if (kind === 'card' && FINISHES.includes(e.finish)) out.finish = e.finish;
  out.name = cleanText(e.name, strict);
  Object.assign(out, { qty, price, fees, ship, platform: PLATFORMS.includes(e.platform) ? e.platform : 'autre', cost });
  const bought = day(e.bought);
  if (bought) out.bought = bought;
  return [out, ''];
}
const cleanSale = (e, strict) => checkSale(e, strict)[0];

const empty = () => ({ v: 3, cards: {}, sealed: {}, watch: [], watchMeta: {}, sales: [], savedAt: 0 });

function cleanSealedMap(src, into) {
  let skipped = 0;
  if (src && typeof src === 'object') {
    for (const [k, e] of Object.entries(src)) { const s = cleanSealed(k, e); if (s) into[String(s.id)] = s; else skipped++; }
  }
  return skipped;
}
function cleanWatchList(src, into) {
  if (!Array.isArray(src)) return;
  const seen = new Set(into.map(String));
  for (const w of src) { const id = cleanWatchId(w); if (id !== null && !seen.has(String(id))) { seen.add(String(id)); into.push(id); } }
}

// v1, v2 ou v3 -> v3 : fonction pure (même entrée, même sortie ; l'entrée n'est pas modifiée), idempotente. Seule
// exception : une carte sans date d'ajout dans un document sans savedAt reçoit l'heure actuelle.
// Les prix enregistrés (v1) disparaissent : ils viennent des fichiers de cotes.
// Le scellé de la v1 utilisait les identifiants TCGplayer, la v2 et la v3 ceux de Cardmarket : les produits de la v1 sont
// gardés à part (tcg) jusqu'à leur correspondance (linkLegacySealed), jamais perdus ni mélangés.
// v2 -> v3 : chaque suivi reçoit ses détails { since, target: null, note: '' }, « depuis » = jour du dernier
// enregistrement de la v2 (savedAt ; null s'il manque) ; le journal des ventes commence vide.
export function migrate(d, { strict = false } = {}) {
  const out = empty();
  if (!d || typeof d !== 'object') return out;
  const modern = Number.isInteger(d.v) && d.v >= 2;      // v2, v3 (ou plus récent : champs inconnus ignorés)
  let skipped = 0;
  out.savedAt = Number.isFinite(d.savedAt) && d.savedAt >= 0 ? d.savedAt : 0;
  const t0 = timeOk(out.savedAt) ? Math.floor(out.savedAt) : null;
  if (d.cards && typeof d.cards === 'object') {
    for (const [k, rec] of Object.entries(d.cards)) {
      const r = cleanRecord(rec, k, strict, t0);
      if (!r) { skipped++; continue; }
      const cur = out.cards[r.id];
      if (cur) for (const [f, n] of Object.entries(r.qty)) cur.qty[f] = Math.max(cur.qty[f] || 0, n);
      else out.cards[r.id] = r;
    }
  }
  const tcg = { sealed: {}, watch: [] };
  if (modern) {
    skipped += cleanSealedMap(d.sealed, out.sealed);
    cleanWatchList(d.watch, out.watch);
    if (d.tcg && typeof d.tcg === 'object') { skipped += cleanSealedMap(d.tcg.sealed, tcg.sealed); cleanWatchList(d.tcg.watch, tcg.watch); }
  } else {
    skipped += cleanSealedMap(d.sealed, tcg.sealed);
    cleanWatchList(d.watch, tcg.watch);
  }
  if (Object.keys(tcg.sealed).length || tcg.watch.length) out.tcg = tcg;
  if (Number.isFinite(d.exportedAt)) out.exportedAt = d.exportedAt;
  // détails des suivis : un par produit suivi, rien pour un produit qui n'est plus suivi
  const meta = plain(d.watchMeta) ? d.watchMeta : {};
  const since0 = t0 ? dayOf(t0) : null;
  for (const w of out.watch) out.watchMeta[String(w)] = cleanMeta(hasOwn(meta, String(w)) ? meta[String(w)] : null, since0, strict);
  // journal des ventes : ventes valides seulement, une par identifiant, dans l'ordre du fichier
  let salesSkipped = 0;
  if (Array.isArray(d.sales)) {
    const ids = new Set();
    for (const s of d.sales) {
      const e = out.sales.length < MAX_SALES ? cleanSale(s, strict) : null;
      if (e && !ids.has(e.id)) { ids.add(e.id); out.sales.push(e); } else salesSkipped++;
    }
  }
  // données de la v1 : finitions à revoir d'après le catalogue (repairFinishes), une fois les séries chargées
  if ((!modern || d.fixFin === 1) && Object.keys(out.cards).length) out.fixFin = 1;
  // rejetés (non énumérables) : skipped = cartes et produits scellés, salesSkipped = ventes
  Object.defineProperty(out, 'skipped', { value: skipped, enumerable: false });
  Object.defineProperty(out, 'salesSkipped', { value: salesSkipped, enumerable: false });
  return out;
}

// ---------- état ----------
const state = { readOnly: false, corrupt: null, corruptRaw: null, error: null, notice: null, failures: 0, alert: false, lastKind: null };
const BACKUP = `${KEY}.corrupt.`;
// La collection est lue et validée au premier usage, pas pendant l'évaluation des modules : avec 2 000 cartes, lire
// et migrer ~500 Ko de JSON coûte ~20 ms à CPU ×4, et main.js le fait dans une tâche à part (SPEC §12, pas de longue
// tâche au démarrage). Un problème de lecture est signalé juste après (main.js écoute déjà 'cardex:storage').
let DATA = null;
let REV = 0, queue = null, dirty = false;
const subs = new Set(), memo = new Map();
function D() {
  if (DATA) return DATA;
  DATA = load();
  if (typeof window !== 'undefined') setTimeout(startupSignal, 0);
  return DATA;
}
// lecture faite maintenant (main.js : dans sa propre tâche, avant le premier écran) -> nombre de cartes
export const warm = () => Object.keys(D().cards).length;
// la sauvegarde contient-elle au moins une carte ? Sans la lire (squelette du démarrage, avant warm())
export function peekHasCards() {
  if (DATA) return Object.keys(DATA.cards).length > 0;
  try { return /"cards"\s*:\s*\{\s*"/.test(localStorage.getItem(KEY) || ''); } catch { return false; }
}

function readRaw() {
  try { return { raw: localStorage.getItem(KEY) }; } catch (e) { return { raw: null, blocked: e }; }
}

// clés des copies de secours (les plus anciennes d'abord)
function backupKeys() {
  const out = [];
  try { for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (k && k.startsWith(BACKUP)) out.push(k); } }
  catch { /* stockage bloqué */ }
  return out.sort((a, b) => (+a.slice(BACKUP.length) || 0) - (+b.slice(BACKUP.length) || 0));
}

function load() {
  const { raw, blocked } = readRaw();
  if (blocked) { state.error = 'blocked'; return empty(); }
  if (raw == null) return empty();
  let d;
  try { d = JSON.parse(raw); } catch { d = undefined; }
  if (d && typeof d === 'object' && d.cards && typeof d.cards === 'object') return migrate(d);
  if (d === null) return empty();
  // JSON illisible ou inattendu : copie de secours (une seule par texte), puis on repart de zéro tout de suite,
  // sinon chaque démarrage referait une copie et remplirait le stockage (partagé par tout le domaine github.io)
  let k = null;
  try { k = backupKeys().find(x => localStorage.getItem(x) === raw) || null; } catch { /* rien */ }
  if (!k) {
    k = `${BACKUP}${Date.now()}`;
    try { localStorage.setItem(k, raw); }
    catch { state.readOnly = true; state.corruptRaw = raw; return empty(); }   // pas de place : on ne touche à rien
  }
  state.corrupt = k;
  state.notice = 'corrupt';
  try { localStorage.removeItem(KEY); } catch { /* rien : la copie existe, le prochain enregistrement remplacera */ }
  return empty();
}

const isQuota = e => e && (e.name === 'QuotaExceededError' || e.name === 'NS_ERROR_DOM_QUOTA_REACHED' || e.code === 22 || e.code === 1014);

// caches de l'ancienne appli (jamais relus par la nouvelle) : retirés au démarrage, sans attendre un quota plein
const LEGACY_CACHE = ['cardex.sets.cache', 'cardex.series.cache', 'cardex.fin.', 'cardex.dexfin.', 'cardex.cotes.'];
// caches qui peuvent partir quand le stockage est plein (l'ancienne appli, et les nôtres)
const CACHE_PREFIX = [...LEGACY_CACHE, 'cardex.cache.', 'cardex.live.'];
function evictCaches(prefixes = CACHE_PREFIX) {
  let n = 0;
  try {
    const keys = [];
    for (let i = 0; i < localStorage.length; i++) keys.push(localStorage.key(i));
    for (const k of keys) if (k && prefixes.some(p => k.startsWith(p))) { localStorage.removeItem(k); n++; }
  } catch { /* rien */ }
  return n;
}
export const cleanLegacyCaches = () => evictCaches(LEGACY_CACHE);

// Messages prêts à afficher (toast persistant avec l'action « Exporter », et Réglages)
export const STORAGE_MESSAGES = {
  quota: 'Stockage plein : tes derniers changements ne sont pas enregistrés. Exporte ta collection.',
  unknown: 'Enregistrement impossible : tes derniers changements ne sont pas enregistrés. Exporte ta collection.',
  readonly: 'Ta collection n’a pas pu être lue et il n’y a plus de place pour en garder une copie : rien n’est enregistré.',
  blocked: 'Le stockage du navigateur est bloqué : rien n’est enregistré sur cet appareil.',
  corrupt: 'Ta collection enregistrée était illisible : une copie a été gardée et une collection vide a été créée.',
};

// Événement window 'cardex:storage' : detail { error, readOnly, message, repeat, recovered, corrupt }.
// error = 'quota' | 'unknown' | 'readonly' | 'blocked' | 'corrupt' (info) | null (enregistrement revenu à la normale).
// repeat = même erreur que la précédente (le toast est sans doute déjà affiché).
function signal(kind, extra = {}) {
  if (kind && kind !== 'corrupt') { state.alert = true; state.lastKind = kind; }   // problème d'enregistrement affiché
  try {
    globalThis.dispatchEvent?.(new CustomEvent('cardex:storage', { detail: {
      error: kind, readOnly: state.readOnly, message: kind ? STORAGE_MESSAGES[kind] || '' : '', corrupt: state.corrupt, ...extra } }));
  } catch { /* rien */ }
}

function failed(kind) {
  state.failures++;
  const repeat = state.alert && state.lastKind === kind;   // déjà signalé (au démarrage ou au dernier échec)
  state.error = kind;
  signal(kind, { repeat });
  return false;
}
function saved() {
  state.error = null; state.failures = 0;
  if (state.alert) { state.alert = false; state.lastKind = null; signal(null, { recovered: true }); }   // le toast peut partir
  return true;
}

function persist() {
  if (state.readOnly) return failed('readonly');
  if (state.error === 'blocked') return failed('blocked');
  D().savedAt = Date.now();
  const s = JSON.stringify(D());
  try { localStorage.setItem(KEY, s); return saved(); }
  catch (e) {
    if (isQuota(e) && evictCaches()) {
      try { localStorage.setItem(KEY, s); return saved(); } catch { /* toujours plein */ }
    }
    return failed(isQuota(e) ? 'quota' : 'unknown');
  }
}

// Démarrage : problème de lecture signalé juste après la première lecture (D()), puis ménage des caches de l'ancienne
// appli quand la page est au repos.
function startupSignal() {
  if (state.readOnly) signal('readonly');
  else if (state.error === 'blocked') signal('blocked');
  else if (state.notice) signal(state.notice);
}
if (typeof window !== 'undefined') {
  const idle = window.requestIdleCallback || (fn => setTimeout(fn, 2000));
  idle(() => cleanLegacyCaches(), { timeout: 10000 });
}

function flush() {
  const evs = queue;
  queue = null;
  if (dirty) { dirty = false; persist(); }
  for (const fn of [...subs]) { try { fn(evs); } catch (e) { console.error(e); } }
}

function emit(ev, save = true) {
  REV++;
  memo.clear();
  if (save) dirty = true;
  (queue ??= []).push(ev);
  if (queue.length === 1) queueMicrotask(flush);
}
// même chose, enregistré sans attendre la microtâche -> true si l'enregistrement a réussi
function emitNow(ev) {
  emit(ev, false);
  dirty = false;
  return persist();
}

// fn(events) une fois par microtâche ; renvoie la fonction de désabonnement
export const on = fn => (subs.add(fn), () => subs.delete(fn));
export const rev = () => REV;
export const lastSave = () => D().savedAt || 0;
export const lastExport = () => D().exportedAt || 0;
// Pour Réglages et le toast de main.js : { readOnly, error ('quota'|'unknown'|'readonly'|'blocked'|null),
// notice ('corrupt' : copie faite à ce démarrage | null), message (texte à afficher, '' si tout va bien),
// corrupt (clé de cette copie), backups: [{ key, at (ms), size (caractères) }], hasCorruptText, bytes }
export function storageState() {
  D();                                   // la lecture dit s'il y a un problème
  const backups = [];
  let bytes = 0;
  try {
    for (const key of backupKeys()) backups.push({ key, at: +key.slice(BACKUP.length) || 0, size: (localStorage.getItem(key) || '').length });
    bytes = (localStorage.getItem(KEY) || '').length;
  } catch { /* bloqué */ }
  const kind = state.readOnly ? 'readonly' : state.error || state.notice;
  return { readOnly: state.readOnly, error: state.error, notice: state.notice, message: kind ? STORAGE_MESSAGES[kind] || '' : '',
    corrupt: state.corrupt, backups, hasCorruptText: !!state.corruptRaw, bytes };
}
// texte d'une copie de secours (à proposer au téléchargement) ; sans clé : le texte illisible gardé en mémoire
export function corruptText(key) {
  D();
  if (key == null) return state.corruptRaw;
  if (typeof key !== 'string' || !key.startsWith(BACKUP)) return null;
  try { return localStorage.getItem(key); } catch { return null; }
}
// supprime une copie de secours (Réglages, après l'avoir téléchargée) -> true si elle existait
export function deleteBackup(key) {
  if (typeof key !== 'string' || !key.startsWith(BACKUP)) return false;
  try {
    if (localStorage.getItem(key) == null) return false;
    localStorage.removeItem(key);
  } catch { return false; }
  if (state.corrupt === key) { state.corrupt = null; state.notice = null; }
  return true;
}
// repartir de zéro sans copie (lecture seule faute de place, après téléchargement du texte) -> enregistré ?
export function discardCorrupt() { state.readOnly = false; state.corruptRaw = null; return persist(); }

// autre onglet (appli installée + onglet du navigateur) : on relit au lieu de s'écraser mutuellement
if (typeof addEventListener === 'function') {
  addEventListener('storage', e => {
    if (e.key !== KEY && e.key !== null) return;
    let raw = e.key === null ? readRaw().raw : e.newValue;
    let d = null;
    try { d = raw ? JSON.parse(raw) : null; } catch { return; }   // écriture illisible : on garde la nôtre
    const before = DATA;
    DATA = d && d.cards ? migrate(d) : empty();
    if (before && d && d.cards && d.v === 2) keepFromOlderTab(DATA, before);
    state.readOnly = false; state.corruptRaw = null;
    emit({ type: 'reload' }, false);
  });
}

// Une version de Cardex d'avant la v3 encore ouverte dans un autre onglet (le temps d'un « Recharger ») lit nos données
// comme une v1 : elle met le scellé Cardmarket de côté (tcg) et ne connaît ni les ventes ni les détails des suivis.
// On les garde en mémoire (enregistrés à la prochaine modification, sans réécrire tout de suite : les deux onglets
// se renverraient sinon la collection sans fin). Une collection vidée là-bas reste vide.
function keepFromOlderTab(inc, cur) {
  if (!Object.keys(inc.cards).length && !Object.keys(inc.sealed).length && !inc.watch.length && !inc.tcg) return;
  const curTcg = cur.tcg || { sealed: {}, watch: [] };
  const has = (list, w) => list.some(x => String(x) === String(w));
  if (inc.tcg) {
    for (const [k, s] of Object.entries(inc.tcg.sealed)) {
      if (!cur.sealed[k] || curTcg.sealed[k]) continue;
      if (!inc.sealed[k]) inc.sealed[k] = s;
      delete inc.tcg.sealed[k];
    }
    inc.tcg.watch = inc.tcg.watch.filter(w => {
      if (!has(cur.watch, w) || has(curTcg.watch, w)) return true;
      if (!has(inc.watch, w)) inc.watch.push(w);
      return false;
    });
    if (!Object.keys(inc.tcg.sealed).length && !inc.tcg.watch.length) delete inc.tcg;
  }
  // vrai reste de l'ancienne version (ids TCGplayer) : en relisant la v3 comme une v1, l'onglet d'avant la v3 jette
  // `tcg` ; on le remet (ce qu'il aurait relié entre-temps est déjà dans le scellé : linkLegacySealed le retire de la liste)
  const lostSealed = Object.entries(curTcg.sealed).filter(([k]) => !(inc.tcg && hasOwn(inc.tcg.sealed, k)));
  const lostWatch = curTcg.watch.filter(w => !(inc.tcg && has(inc.tcg.watch, w)));
  if (lostSealed.length || lostWatch.length) {
    const t = (inc.tcg ??= { sealed: {}, watch: [] });
    for (const [k, s] of lostSealed) t.sealed[k] = { ...s };
    t.watch.push(...lostWatch);
  }
  const meta = {};
  for (const w of inc.watch) meta[String(w)] = { ...(cur.watchMeta[String(w)] || inc.watchMeta[String(w)] || newMeta()) };
  inc.watchMeta = meta;
  const ids = new Set(inc.sales.map(s => s.id));
  for (const s of cur.sales) if (!ids.has(s.id)) inc.sales.push({ ...s });
}

// ---------- lecture ----------
const memoize = (name, fn) => { if (!memo.has(name)) memo.set(name, fn()); return memo.get(name); };
export const total = rec => (rec ? Object.values(rec.qty).reduce((a, b) => a + b, 0) : 0);
export const all = () => memoize('all', () => Object.values(D().cards));   // enregistrements (lecture seule)
export const get = id => D().cards[id];
export const has = id => !!D().cards[id];
export const qtyOf = (id, finish) => {
  const r = D().cards[id];
  if (!r) return 0;
  return finish ? r.qty[finish] || 0 : total(r);
};
// cartes possédées d'une série
export const inSet = setId => memoize('inSet', () => {
  const m = new Map();
  for (const r of all()) { if (!m.has(r.setId)) m.set(r.setId, []); m.get(r.setId).push(r); }
  return m;
}).get(setId) || [];

// clé des noms (decks, comptes par nom) : norm() de js/core/format.js (sans accents ni casse), à utiliser aussi côté decks
export const normName = s => norm(s);

export const ownedBySet = () => memoize('bySet', () => {
  const m = new Map();
  for (const r of all()) m.set(r.setId, (m.get(r.setId) || 0) + 1);
  return m;
});
// les numéros devinés (séries sans dexId) demandent le Pokédex chargé : la clé de mémo en tient compte
export const ownedByDex = () => memoize(dexLoaded() ? 'byDex1' : 'byDex0', () => {
  const m = new Map();
  for (const r of all()) for (const n of dexNums(r)) m.set(n, (m.get(n) || 0) + 1);
  return m;
});
export const ownedByName = () => memoize('byName', () => {
  const m = new Map();
  for (const r of all()) { const k = normName(r.name); m.set(k, (m.get(k) || 0) + total(r)); }
  return m;
});

// valeur d'une carte (somme des finitions cotées), null si aucune n'est cotée
export function value(rec) {
  if (!rec) return null;
  let v = 0, any = false;
  for (const [f, n] of Object.entries(rec.qty)) {
    const e = prices.eur(rec.id, f);
    if (e != null) { v += e * n; any = true; }
  }
  return any ? Math.round(v * 100) / 100 : null;
}

// { total, unique, sets, value, priced, unpriced, pending } (exemplaires ; pending = séries dont les cotes ne sont pas chargées)
export function stats() {
  const key = `stats:${prices.version()}`;
  return memoize(key, () => {
    let tot = 0, val = 0, priced = 0, unpriced = 0, pending = 0;
    const list = all();
    for (const r of list) {
      const loaded = prices.has(r.setId);
      for (const [f, n] of Object.entries(r.qty)) {
        tot += n;
        if (!loaded) { pending += n; continue; }
        const e = prices.eur(r.id, f);
        if (e == null) unpriced += n; else { val += e * n; priced += n; }
      }
    }
    return { total: tot, unique: list.length, sets: ownedBySet().size, value: Math.round(val * 100) / 100, priced, unpriced, pending };
  });
}

// charge les cotes de toutes les séries possédées (puis stats() est complet)
export const ensurePrices = () => prices.ensure([...ownedBySet().keys()]);

// ---------- écriture ----------
const pick = (...vals) => { for (const v of vals) if (v !== undefined && v !== null && v !== '' && !(Array.isArray(v) && !v.length)) return v; return undefined; };

function metaFrom(c, rec) {
  const setId = setIdOf(c.id);
  if (c.partial) c = { ...c, ...(cardSync(c.id) || {}) };   // ligne de l'index : la fiche de la série si elle est chargée
  const m = metaSync(setId);
  const so = c.set && typeof c.set === 'object' ? c.set : null;
  return {
    name: str(pick(c.name, rec?.name) ?? ''),
    localId: str(pick(c.localId, rec?.localId) ?? c.id.slice(setId.length + 1)),
    setId,
    setName: str(pick(c.setName, so?.name, m?.name, rec?.setName) ?? ''),
    setTotal: toInt(pick(c.setTotal, so?.cardCount?.official, m?.total, rec?.setTotal), 0, 9999),
    image: typeof c.image === 'string' ? cleanUrl(c.image) : (rec?.image ?? ''),
    rarity: str(pick(c.rarity, rec?.rarity) ?? ''),
    category: str(pick(c.category, rec?.category) ?? ''),
    dexId: cleanDex(pick(c.dexId, rec?.dexId) ?? []),
  };
}

// quantité d'une finition ; card = brève, fiche TCGdex complète ou enregistrement (ses infos sont gardées)
export function setQty(card, finish, n) {
  if (!FINISHES.includes(finish)) throw new TypeError(`Finition inconnue : ${finish}`);
  const id = card?.id;
  if (typeof id !== 'string' || !ID_RE.test(id)) throw new TypeError('Carte invalide');
  n = Math.max(0, Math.min(999, Math.floor(Number(n) || 0)));
  let rec = D().cards[id];
  const before = rec?.qty[finish] || 0;
  if (n === before) { if (rec) updateMeta(card); return; }      // rien à compter : seulement les infos, sans événement
  let added = false;
  if (!rec) {
    rec = D().cards[id] = { id, qty: {}, addedAt: Date.now(), ...metaFrom(card, null) };
    added = true;
  } else Object.assign(rec, metaFrom(card, rec));
  if (n) rec.qty[finish] = n; else delete rec.qty[finish];
  const removed = !Object.keys(rec.qty).length;
  if (removed) delete D().cards[id];
  emit({ type: 'qty', id, finish, before, after: n, added, removed });
}

export function add(card, finish, n = 1) {
  setQty(card, finish, qtyOf(card?.id, finish) + n);
}

// complète les infos d'une carte possédée (ex. dexId des anciennes sauvegardes), sans événement
export function updateMeta(card) {
  const rec = D().cards[card?.id];
  if (!rec) return false;
  const before = JSON.stringify(rec);
  Object.assign(rec, metaFrom(card, rec));
  if (JSON.stringify(rec) === before) return false;
  memo.clear();
  persist();
  return true;
}

// ---------- finitions de la v1 ----------
// L'ancien scanner enregistrait la finition préréglée (« Normale ») même sur une carte qui n'existe qu'en holo
// (Dracaufeu-ex 151 : f = ['holo']) ; Cardmarket ne la cote qu'en « holo » (le produit de base EST la holo).
// main.js charge les séries possédées au repos puis appelle repairFinishes(cartes de la série) : « normale » devient
// « holo » sur ces cartes (quantités additionnées) ; sur une carte qui n'existe qu'en Cosmo (promos SWSH / SV / ME : ni
// normale ni holo), elle devient « cosmos ». Rien d'autre n'est deviné. -> nombre de cartes corrigées
export const needsFinishCheck = () => D().fixFin === 1;
export function repairFinishes(cards) {
  let n = 0;
  for (const c of cards || []) {
    const rec = D().cards[c?.id];
    const f = Array.isArray(c?.finishes) ? c.finishes : null;
    if (!rec?.qty.normal || !f?.length || f.includes('normal')) continue;
    const to = f.includes('holo') ? 'holo' : f.includes('cosmos') ? 'cosmos' : null;
    if (!to) continue;
    rec.qty[to] = Math.min(999, (rec.qty[to] || 0) + rec.qty.normal);
    delete rec.qty.normal;
    n++;
  }
  if (n) emit({ type: 'reload' });
  return n;
}
export function finishCheckDone() {
  if (D().fixFin !== 1) return;
  delete D().fixFin;
  persist();
}

// ---------- produits scellés : possédés (prix d'achat) et suivis — comme l'ancienne appli ----------
export const sealedAll = () => Object.values(D().sealed);
export const sealedGet = id => D().sealed[String(id)];
export function sealedSet(id, entry) {
  const k = String(id);
  const e = entry && cleanSealed(k, { ...entry, id });
  if (e) D().sealed[k] = e;
  else if (D().sealed[k]) delete D().sealed[k];
  else return;
  emit({ type: 'sealed', id });
}
export const watching = id => D().watch.some(w => String(w) === String(id));
export function toggleWatch(id) {
  const i = D().watch.findIndex(w => String(w) === String(id));
  if (i >= 0) { const [w] = D().watch.splice(i, 1); delete D().watchMeta[String(w)]; }
  else { const c = cleanWatchId(id); if (c === null) return false; D().watch.push(c); D().watchMeta[String(c)] = newMeta(); }
  emit({ type: 'watch', id });
  return i < 0;
}
export const watchList = () => [...D().watch];

// détails d'un suivi (copie) ; null si le produit n'est pas suivi
export function watchGet(id) {
  const w = D().watch.find(x => String(x) === String(id));
  if (w === undefined) return null;
  const m = D().watchMeta[String(w)];
  return { since: m?.since ?? null, target: m?.target ?? null, note: m?.note ?? '' };
}

// objectif de prix (€ > 0, ou null pour l'enlever) et note (≤ 200 caractères) ; une clé absente garde sa valeur.
// Crée le suivi s'il manque (« depuis » = aujourd'hui). -> les détails enregistrés (copie)
export function watchSet(id, { target, note } = {}) {
  const known = D().watch.find(x => String(x) === String(id));
  const w = known !== undefined ? known : cleanWatchId(id);
  if (w === null) throw new TypeError('Produit invalide');
  const cur = known !== undefined ? D().watchMeta[String(w)] || newMeta() : newMeta();
  const next = { ...cur };
  if (target !== undefined) {
    if (target === null || target === '') next.target = null;
    else { const t = money(target); if (!t) throw new TypeError('Objectif de prix invalide'); next.target = t; }
  }
  if (note !== undefined) {
    if (note !== null && typeof note !== 'string') throw new TypeError('Note invalide');
    next.note = cleanText(note ?? '', false);
  }
  const changed = known === undefined || JSON.stringify(next) !== JSON.stringify(D().watchMeta[String(w)]);
  if (known === undefined) D().watch.push(w);
  D().watchMeta[String(w)] = next;
  if (changed) emit({ type: 'watch', id: w });
  return { ...next };
}

// ---------- journal des ventes ----------
// copies, la plus récente d'abord (date de vente, puis ordre d'ajout)
export function salesAll() {
  const list = D().sales.map((s, i) => [s, i]);
  list.sort((a, b) => (a[0].at < b[0].at ? 1 : a[0].at > b[0].at ? -1 : b[1] - a[1]));
  return list.map(([s]) => ({ ...s }));
}
export const saleGet = id => { const s = D().sales.find(x => x.id === id); return s ? { ...s } : undefined; };

// identifiant d'une nouvelle vente (heure + hasard, jamais celui d'une vente du journal)
function newSaleId() {
  let id = saleIdOnce();
  while (D().sales.some(x => x.id === id)) id = saleIdOnce();
  return id;
}

function saleOrThrow(e) {
  const [s, bad] = checkSale(e, false);
  if (!s) throw new TypeError(`Vente invalide (${bad})`);
  return s;
}

// entry : { at? (aujourd'hui), kind, ref, finish?, name?, qty, price, fees? (0), ship? (0), platform? ('autre'), cost? (null),
// bought? } ; l'identifiant est créé ici -> id
export function saleAdd(entry) {
  if (!plain(entry)) throw new TypeError('Vente invalide (entrée)');
  if (D().sales.length >= MAX_SALES) throw new RangeError('Journal des ventes plein');
  const s = saleOrThrow({ ...entry, id: newSaleId(), at: entry.at ?? today() });
  D().sales.push(s);
  emit({ type: 'sales', id: s.id });
  return s.id;
}

// patch : champs à changer (undefined = inchangé, null = vidé pour finish, cost et bought) ; l'identifiant ne change pas.
// -> false si la vente n'existe pas
export function saleUpdate(id, patch) {
  const i = D().sales.findIndex(x => x.id === id);
  if (i < 0) return false;
  const p = {};
  if (plain(patch)) for (const [k, v] of Object.entries(patch)) if (v !== undefined) p[k] = v;
  const s = saleOrThrow({ ...D().sales[i], ...p, id });
  if (JSON.stringify(s) !== JSON.stringify(D().sales[i])) { D().sales[i] = s; emit({ type: 'sales', id }); }
  return true;
}

export function saleDel(id) {
  const i = D().sales.findIndex(x => x.id === id);
  if (i < 0) return false;
  D().sales.splice(i, 1);
  emit({ type: 'sales', id });
  return true;
}

// Vente d'une partie (ou de la totalité) d'un produit de « Mon scellé », en une seule opération (un seul
// enregistrement) : la quantité possédée baisse, le prix d'achat des exemplaires vendus (prix à l'unité × qty, soit la
// part qty/possédés du coût du lot) passe dans la vente, la date d'achat aussi (bought) ; tout vendre retire le produit.
// qty > possédés, produit absent ou vente invalide : erreur, rien ne change. -> id de la vente
export function sellSealed(productId, { qty, price, fees, ship, platform, at, name } = {}) {
  const k = String(productId);
  const lot = hasOwn(D().sealed, k) ? D().sealed[k] : null;
  if (!lot) throw new RangeError('Ce produit n’est pas dans ton scellé');
  const n = toInt(qty, 1, 999);
  if (!n) throw new TypeError('Vente invalide (qty)');
  if (n > lot.qty) throw new RangeError(`Tu n’en as que ${lot.qty}`);
  if (D().sales.length >= MAX_SALES) throw new RangeError('Journal des ventes plein');
  const cost = lot.cost == null ? null : Math.round(lot.cost * n * 100) / 100;
  const s = saleOrThrow({ id: newSaleId(), at: at ?? today(), kind: 'sealed', ref: lot.id, name, qty: n, price, fees, ship,
    platform, cost, bought: lot.at || null });
  if (n === lot.qty) delete D().sealed[k];
  else lot.qty -= n;
  D().sales.push(s);
  emit({ type: 'sealed', id: lot.id });
  emit({ type: 'sales', id: s.id });
  return s.id;
}

// Scellé de l'ancienne version (identifiants TCGplayer) pas encore relié à Cardmarket : { sealed: [entrée…], watch: [id…] }
export const legacySealed = () => ({ sealed: Object.values(D().tcg?.sealed || {}), watch: [...(D().tcg?.watch || [])] });

// Relie le scellé de l'ancienne version à Cardmarket. map : Map ou objet { idTCGplayer: idCardmarket } ; sans map, la
// table data/market/sealed-img.json (idCardmarket -> idTCGplayer) est lue et inversée. Ce qui n'a pas de correspondance
// reste de côté (affiché comme « à retrouver », exporté dans les sauvegardes). -> { linked, left }
export async function linkLegacySealed(map) {
  const count = () => Object.keys(D().tcg?.sealed || {}).length + (D().tcg?.watch?.length || 0);
  if (!count()) return { linked: 0, left: 0 };
  let inv = map instanceof Map ? map : map && typeof map === 'object' ? new Map(Object.entries(map)) : null;
  if (!inv) {
    try { inv = invertImgMap(await dataFile('data/market/sealed-img.json')); } catch { return { linked: 0, left: count() }; }
  }
  const to = k => { const v = inv.get(String(k)) ?? inv.get(k); const id = cleanWatchId(typeof v === 'string' && /^\d+$/.test(v) ? Number(v) : v); return id; };
  let linked = 0;
  const tcg = D().tcg;
  for (const [k, e] of Object.entries(tcg.sealed)) {
    const id = to(k);
    if (id === null) continue;
    if (!D().sealed[String(id)]) D().sealed[String(id)] = { ...e, id };
    delete tcg.sealed[k];
    linked++;
  }
  tcg.watch = tcg.watch.filter(w => {
    const id = to(w);
    if (id === null) return true;
    if (!watching(id)) { D().watch.push(id); D().watchMeta[String(id)] = newMeta(); }
    linked++;
    return false;
  });
  if (!count()) delete D().tcg;
  if (linked) emit({ type: 'reload' });
  return { linked, left: count() };
}

// sealed-img.json : { idCardmarket: idTCGplayer } (éventuellement sous une clé), valeur nombre, texte ou { tcg | t | id }
function invertImgMap(d) {
  const inv = new Map();
  const isMap = o => o && typeof o === 'object' && !Array.isArray(o) && Object.keys(o).some(k => /^\d+$/.test(k));
  const src = isMap(d) ? d : Object.values(d || {}).find(isMap) || {};
  for (const [cm, v] of Object.entries(src)) {
    if (!/^\d+$/.test(cm)) continue;
    const t = v && typeof v === 'object' ? v.tcg ?? v.t ?? v.id : v;
    if (t != null && t !== '' && !inv.has(String(t))) inv.set(String(t), Number(cm));
  }
  return inv;
}

// ---------- sauvegarde fichier ----------
// fixFin : finitions de la v1 pas encore revues (séries injoignables) ; gardé dans le fichier, l'appareil qui
// l'importe fera la correction (sinon une carte holo seule resterait « Normale » pour de bon)
export function exportText() {
  const d = D();
  return JSON.stringify({ v: 3, app: 'cardex', exportedAt: new Date().toISOString(),
    cards: d.cards, sealed: d.sealed, watch: d.watch, watchMeta: d.watchMeta, sales: d.sales,
    ...(d.tcg ? { tcg: d.tcg } : {}), ...(d.fixFin === 1 ? { fixFin: 1 } : {}), savedAt: d.savedAt }, null, 1);
}

export function exportFile() {
  const text = exportText();
  const name = `cardex-sauvegarde-${new Date().toISOString().slice(0, 10)}.json`;
  const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
  const a = Object.assign(document.createElement('a'), { href: url, download: name, rel: 'noopener' });
  a.style.display = 'none';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
  D().exportedAt = Date.now();
  persist();
  return { name, size: text.length };
}

// Fusionne une sauvegarde (v1, v2 ou v3) : pour chaque carte et finition, la plus grande quantité ; scellé et ventes :
// ceux qui manquent (même produit ou même identifiant de vente : le nôtre est gardé) ; suivis : ceux qui manquent, et
// pour un produit déjà suivi, l'objectif et la note s'ils sont vides ici, « depuis » le plus ancien.
// Tout est validé (finitions connues, quantités entières 1–999, montants 0–10 000 000 €, textes ≤ 200 caractères,
// dates réelles 'YYYY-MM-DD', plateformes connues, identifiants sûrs).
export function importText(json) {
  let d;
  try { d = JSON.parse(json); } catch { throw new Error('Fichier illisible : ce n’est pas une sauvegarde Cardex'); }
  if (!d || typeof d !== 'object' || !d.cards || typeof d.cards !== 'object') throw new Error('Ce fichier n’est pas une sauvegarde Cardex');
  const inc = migrate(d, { strict: true });
  let cards = 0, updated = 0, sealed = 0, watch = 0, sales = 0, more = false;
  for (const r of Object.values(inc.cards)) {
    const cur = D().cards[r.id];
    if (!cur) { D().cards[r.id] = r; cards++; continue; }
    let up = false;
    for (const [f, n] of Object.entries(r.qty)) if (n > (cur.qty[f] || 0)) { cur.qty[f] = n; up = true; }
    for (const k of ['name', 'localId', 'setName', 'rarity', 'category', 'image']) if (!cur[k] && r[k]) cur[k] = r[k];
    if (cur.setTotal == null && r.setTotal != null) cur.setTotal = r.setTotal;
    if (!cur.dexId?.length && r.dexId.length) cur.dexId = r.dexId;
    if (up) updated++;
  }
  if (inc.fixFin && (cards || updated)) D().fixFin = 1;
  for (const [k, s] of Object.entries(inc.sealed)) if (!D().sealed[k]) { D().sealed[k] = s; sealed++; }
  for (const w of inc.watch) {
    const m = inc.watchMeta[String(w)];
    const known = D().watch.find(x => String(x) === String(w));
    if (known === undefined) { D().watch.push(w); D().watchMeta[String(w)] = { ...m }; watch++; continue; }
    const cur = (D().watchMeta[String(known)] ??= newMeta());
    if (cur.target == null && m.target != null) { cur.target = m.target; more = true; }
    if (!cur.note && m.note) { cur.note = m.note; more = true; }
    if (m.since && (!cur.since || m.since < cur.since)) { cur.since = m.since; more = true; }
  }
  const saleIds = new Set(D().sales.map(s => s.id));
  let full = 0;                                            // journal plein : ventes non importées, comptées comme rejetées
  for (const s of inc.sales) {
    if (saleIds.has(s.id)) continue;
    if (D().sales.length >= MAX_SALES) { full++; continue; }
    saleIds.add(s.id); D().sales.push(s); sales++;
  }
  // scellé de l'ancienne version (identifiants TCGplayer) : gardé à part, sans doublon
  if (inc.tcg) {
    const tcg = (D().tcg ??= { sealed: {}, watch: [] });
    for (const [k, s] of Object.entries(inc.tcg.sealed)) if (!tcg.sealed[k]) { tcg.sealed[k] = s; sealed++; }
    for (const w of inc.tcg.watch) if (!tcg.watch.some(x => String(x) === String(w))) { tcg.watch.push(w); watch++; }
  }
  // enregistré tout de suite : saved dit à l'écran si l'import est vraiment gardé (stockage plein…)
  const ok = cards || updated || sealed || watch || sales || more ? emitNow({ type: 'reload' }) : true;
  return { cards, updated, sealed, watch, sales, skipped: inc.skipped, salesSkipped: inc.salesSkipped + full, saved: ok };
}

// -> true si la collection vide est enregistrée
export function clearAll() {
  const exportedAt = D().exportedAt;
  DATA = empty();
  if (exportedAt) D().exportedAt = exportedAt;
  state.readOnly = false; state.corruptRaw = null;
  return emitNow({ type: 'reload' });
}

// Pour les tests (ne pas utiliser dans l'appli)
export const _debug = { reload() { Object.assign(state, { readOnly: false, corrupt: null, corruptRaw: null, error: null, notice: null, failures: 0, alert: false, lastKind: null }); DATA = load(); REV++; memo.clear(); }, data: () => D() };
