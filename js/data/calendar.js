// Calendrier des sorties (SPEC-ETAPE1 §5.1) : data/calendar.json, construit chaque jour par tools/build_calendar.py
// (communiqués officiels, catalogue Cardmarket, entrées tenues à la main). Lu par net.data() (hash du manifest).
//   load() → { entries, events, built }            entry(id) · children(id) · byCardmarket(idProduct)
//   dateLabel(e) → '6 févr. 2027' | 'février 2027' | '2ᵉ trimestre 2027' | 'printemps 2027' | 'date à venir'
//   unseen() → nombre d'évènements nouveaux : chaque « annonce », et les autres (précommande, date, sortie) des entrées
//              suivies (ou dont l'extension est suivie) ; nouveau = seq > prefs.calSeen ; sans calSeen (première
//              visite), les évènements des 30 derniers jours seulement
//   markSeen() · follow(id, on) · followed(id) (prefs.calFollow) · icsFor(e) → .ics d'un évènement ('' sans date au jour)
//   FEED = 'calendar.ics' (abonnement : feedUrls() → { https, webcal, google })
//   refreshBadge() : charge les données puis publie 'cardex:tab-badge' (point de l'onglet Acheter et de Sorties)
// Une entrée d'une vente spéciale ou d'une promotion (type event / promo, ou produit d'une telle entrée) ne compte pas
// pour byCardmarket() : ses produits sont déjà en vente (coffrets 30ᵉ Anniversaire sur fnac.com).
import { data } from '../core/net.js';
import { dateFr } from '../core/format.js';
import * as prefs from '../state/prefs.js';

export const FEED = 'calendar.ics';
export const TYPES = ['set', 'box', 'halfbox', 'etb', 'bundle', 'coffret', 'tin', 'blister', 'booster', 'deck', 'prerelease',
  'kit', 'case', 'event', 'promo'];
export const STATUSES = ['annonce', 'precommande', 'sorti'];
export const CONFIDENCES = ['officiel', 'revendeur', 'rumeur', 'marketplace'];
export const SOURCE_KINDS = ['officiel', 'presse', 'communaute', 'revendeur', 'marketplace'];
// puces de l'écran Sorties : type -> groupe
export const GROUPS = {
  extensions: ['set'],
  coffrets: ['box', 'halfbox', 'etb', 'bundle', 'coffret', 'tin', 'blister', 'booster', 'deck', 'kit', 'case'],
  evenements: ['event', 'promo', 'prerelease'],
};
const SALE = new Set(['event', 'promo']);
const KID_ORDER = ['box', 'halfbox', 'etb', 'bundle', 'coffret', 'tin', 'blister', 'booster', 'deck', 'kit', 'case', 'prerelease', 'event', 'promo', 'set'];
const MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
const BADGE = { tab: 'buy', key: 'sorties', srText: 'nouvelle sortie annoncée' };
const MAX_FOLLOW = 200;
const NEW_DAYS = 30;

let DB = null, P = null;

// ---------- lecture (tolérante : une entrée mal formée est écartée, jamais d'erreur) ----------
const isStr = v => typeof v === 'string';
const str = v => (isStr(v) ? v : '');
const DAY = /^\d{4}-\d{2}-\d{2}$/;
// 'YYYY-MM-DD' qui existe au calendrier (pas de 30 février), sinon null
function day(v) {
  if (!isStr(v) || !DAY.test(v)) return null;
  const [y, m, d] = v.split('-').map(Number);
  const x = new Date(Date.UTC(y, m - 1, d));
  return x.getUTCFullYear() === y && x.getUTCMonth() === m - 1 && x.getUTCDate() === d ? v : null;
}
const ID = /^[a-z0-9][a-z0-9.-]{0,63}$/;
const pos = v => (typeof v === 'number' && Number.isFinite(v) && v > 0 ? v : null);
const https = u => (isStr(u) && /^https:\/\//.test(u) ? u : '');
const DATE_RX = { day: DAY, month: /^\d{4}-(0[1-9]|1[0-2])$/, quarter: /^\d{4}-Q[1-4]$/, year: /^\d{4}$/ };

function cleanDate(d) {
  const none = { value: null, precision: 'none', label: null };
  if (!d || typeof d !== 'object') return none;
  const p = d.precision;
  if (!DATE_RX[p] || !isStr(d.value) || !DATE_RX[p].test(d.value) || (p === 'day' && !day(d.value))) return none;
  return { value: d.value, precision: p, label: isStr(d.label) && d.label.trim() ? d.label.trim().slice(0, 60) : null };
}

function clean(e) {
  if (!e || typeof e !== 'object' || !isStr(e.id) || !ID.test(e.id) || !TYPES.includes(e.type)) return null;
  const name = { fr: str(e.name?.fr).trim() || null, en: str(e.name?.en).trim() || null };
  if (!name.fr && !name.en) return null;
  const L = e.links && typeof e.links === 'object' ? e.links : {};
  const xd = {};
  for (const k of ['prerelease', 'live', 'end']) { const v = day(e.extraDates?.[k]); if (v) xd[k] = v; }
  const msrp = pos(e.msrp?.eur) ? { eur: pos(e.msrp.eur), src: e.msrp.src && https(e.msrp.src.url) ? { name: str(e.msrp.src.name), url: https(e.msrp.src.url), seen: day(e.msrp.src.seen) } : null } : { eur: null };
  return {
    id: e.id, parent: isStr(e.parent) && ID.test(e.parent) ? e.parent : null, name, type: e.type,
    region: e.region === 'int' ? 'int' : 'fr', date: cleanDate(e.date), extraDates: xd,
    status: STATUSES.includes(e.status) ? e.status : 'annonce',
    confidence: CONFIDENCES.includes(e.confidence) ? e.confidence : 'rumeur', msrp,
    sources: (Array.isArray(e.sources) ? e.sources : []).filter(s => s && https(s.url)).map(s => ({
      url: s.url, kind: SOURCE_KINDS.includes(s.kind) ? s.kind : 'presse', seen: day(s.seen), title: str(s.title).slice(0, 160) })),
    links: {
      tcgdexSet: isStr(L.tcgdexSet) && /^[\w.-]{1,30}$/.test(L.tcgdexSet) ? L.tcgdexSet : null,
      cardmarketExpansion: Number.isInteger(L.cardmarketExpansion) ? L.cardmarketExpansion : null,
      cardmarket: (Array.isArray(L.cardmarket) ? L.cardmarket : []).filter(i => Number.isInteger(i) && i > 0),
    },
    precommandeCardmarket: day(e.precommandeCardmarket),
    cm: pos(e.cm?.low) ? { low: pos(e.cm.low), d: day(e.cm.d) } : null,
    note: str(e.note).trim().slice(0, 400) || null,
    auto: e.auto === true, updated: day(e.updated),
  };
}

function prep(j) {
  const entries = [];
  const byId = new Map();
  for (const raw of Array.isArray(j?.entries) ? j.entries : []) {
    const e = clean(raw);
    if (e && !byId.has(e.id)) { entries.push(e); byId.set(e.id, e); }
  }
  for (const e of entries) if (e.parent && !byId.has(e.parent)) e.parent = null;
  // produits d'une entrée : dans l'ordre du catalogue du scellé (display, demi-display, coffret…), avant-premières à la fin
  const kids = new Map();
  for (const e of entries) if (e.parent) { if (!kids.has(e.parent)) kids.set(e.parent, []); kids.get(e.parent).push(e); }
  const rank = e => (KID_ORDER.includes(e.type) ? KID_ORDER.indexOf(e.type) : KID_ORDER.length);
  for (const list of kids.values()) list.sort((a, b) => rank(a) - rank(b) || sortKey(a).localeCompare(sortKey(b)) || a.id.localeCompare(b.id));
  const byCm = new Map();
  for (const e of entries) {
    const fam = e.parent ? byId.get(e.parent)?.type : e.type;
    if (SALE.has(e.type) || SALE.has(fam)) continue;
    for (const i of e.links.cardmarket) if (!byCm.has(i)) byCm.set(i, e);
  }
  const events = (Array.isArray(j?.events) ? j.events : [])
    .filter(x => x && Number.isInteger(x.seq) && day(x.at) && isStr(x.id) && ['annonce', 'precommande', 'date', 'sortie'].includes(x.kind))
    .map(x => ({ seq: x.seq, at: x.at, id: x.id, kind: x.kind }))
    .sort((a, b) => a.seq - b.seq);
  DB = { entries, events, built: isStr(j?.built) ? j.built : null, byId, kids, byCm };
  return { entries, events, built: DB.built };
}

// data/calendar.json (mémorisé) ; rejette hors ligne sans copie (NetError), l'appel suivant réessaie
export function load() {
  P ??= data('data/calendar.json').then(prep).catch(e => { P = null; throw e; });
  return P;
}
export const loaded = () => (DB ? { entries: DB.entries, events: DB.events, built: DB.built } : null);
export const entry = id => DB?.byId.get(String(id)) || undefined;
export const children = id => (DB?.kids.get(String(id)) || []).slice();
export const byCardmarket = idProduct => DB?.byCm.get(Number(idProduct)) || undefined;

// ---------- dates ----------
// bornes de la date d'une entrée : [premier jour, dernier jour] ('YYYY-MM-DD'), [null, null] si inconnue
export function bounds(d) {
  if (!d || d.precision === 'none' || !d.value) return [null, null];
  const v = d.value, y = Number(v.slice(0, 4));
  const iso = (yy, m, dd) => `${yy}-${String(m).padStart(2, '0')}-${String(dd).padStart(2, '0')}`;
  const last = (yy, m) => new Date(Date.UTC(yy, m, 0)).getUTCDate();
  if (d.precision === 'day') return [v, v];
  if (d.precision === 'month') { const m = Number(v.slice(5, 7)); return [iso(y, m, 1), iso(y, m, last(y, m))]; }
  if (d.precision === 'quarter') { const q = Number(v.slice(-1)), m0 = 3 * (q - 1) + 1; return [iso(y, m0, 1), iso(y, m0 + 2, last(y, m0 + 2))]; }
  return [iso(y, 1, 1), iso(y, 12, 31)];
}
// clé de tri : premier jour possible, la date inconnue en dernier
export const sortKey = e => bounds(e?.date)[0] || '9999-99-99';

export function dateLabel(e) {
  const d = e?.date;
  if (!d || d.precision === 'none' || !d.value) return 'date à venir';
  if (d.label) return d.label;
  const y = d.value.slice(0, 4);
  if (d.precision === 'day') return dateFr(d.value);
  if (d.precision === 'month') return `${MONTHS[Number(d.value.slice(5, 7)) - 1]} ${y}`;
  if (d.precision === 'quarter') { const q = Number(d.value.slice(-1)); return `${q === 1 ? '1er' : `${q}ᵉ`} trimestre ${y}`; }
  return y;
}

// date du jour, heure locale ('YYYY-MM-DD')
export const today = (now = new Date()) => `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
// passée : sortie, ou dernier jour possible (fin d'une promotion comprise) avant aujourd'hui
export function isPast(e, t = today()) {
  if (e.status === 'sorti') return true;
  const hi = [bounds(e.date)[1], e.extraDates?.end].filter(Boolean).sort().pop();
  return !!hi && hi < t;
}

// ---------- évènements vus, suivis ----------
const follows = () => { const v = prefs.get('calFollow', []); return Array.isArray(v) ? v.filter(isStr) : []; };
export const followed = id => follows().includes(String(id));
export function follow(id, on) {
  const s = String(id);
  const list = follows().filter(x => x !== s);
  if (on) list.push(s);
  prefs.set('calFollow', list.slice(-MAX_FOLLOW));
}

function daysAgo(n) { const d = new Date(); d.setDate(d.getDate() - n); return today(d); }

export function unseen() {
  if (!DB) return 0;
  const seen = prefs.get('calSeen', null);
  const known = Number.isInteger(seen);
  const cut = known ? null : daysAgo(NEW_DAYS);
  const f = new Set(follows());
  let n = 0;
  for (const ev of DB.events) {
    if (known ? ev.seq <= seen : ev.at < cut) continue;
    const e = DB.byId.get(ev.id);
    if (!e) continue;
    if (ev.kind === 'annonce' || f.has(e.id) || (e.parent && f.has(e.parent))) n++;
  }
  return n;
}

function publish() {
  document.dispatchEvent(new CustomEvent('cardex:tab-badge', { detail: { ...BADGE, on: unseen() > 0 } }));
}

export function markSeen() {
  if (!DB) return;
  const max = DB.events.reduce((m, x) => Math.max(m, x.seq), 0);
  if (prefs.get('calSeen', null) !== max) prefs.set('calSeen', max);
  publish();
}

// point de l'onglet Acheter (main.js l'appelle au repos, au démarrage) ; false hors ligne sans copie
export async function refreshBadge() {
  try { await load(); } catch { return false; }
  publish();
  return unseen() > 0;
}

// autre onglet (ou fiche Sortie) : vu ou suivi changé -> point recalculé
prefs.on?.(k => { if (DB && (k === 'calSeen' || k === 'calFollow')) publish(); });

// ---------- agenda ----------
export function feedUrls(loc = globalThis.location) {
  const u = new URL(FEED, loc.href);
  u.hash = '';
  u.search = '';
  const webcal = u.href.replace(/^https?:/, 'webcal:');
  return { https: u.href, webcal, google: `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcal)}` };
}

const STATUS_ICS = { annonce: 'annoncée', precommande: 'en précommande', sorti: 'sortie' };
const CONF_ICS = { officiel: 'annonce officielle', revendeur: 'd’après un revendeur', rumeur: 'rumeur, non confirmée', marketplace: 'vu sur Cardmarket' };
const escText = s => String(s).replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\r?\n|\r/g, '\\n');
const enc = typeof TextEncoder === 'function' ? new TextEncoder() : null;
const bytes = s => (enc ? enc.encode(s).length : unescape(encodeURIComponent(s)).length);
// lignes de 75 octets au plus (UTF-8, jamais au milieu d'un caractère), suite précédée d'une espace (RFC 5545 §3.1)
export function foldLine(line) {
  if (bytes(line) <= 75) return line;
  const parts = [];
  let cur = '', size = 0, limit = 75;
  for (const ch of line) {
    const n = bytes(ch);
    if (size + n > limit) { parts.push(cur); cur = ''; size = 0; limit = 74; }
    cur += ch;
    size += n;
  }
  parts.push(cur);
  return parts.join('\r\n ');
}
const ymd = v => v.replace(/-/g, '');
const stampNow = (now = new Date()) => now.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '');

// .ics d'une entrée datée au jour près (bouton « Ajouter à mon agenda ») ; '' sans date au jour
export function icsFor(e, { url = '', now = new Date() } = {}) {
  if (!e || e.date?.precision !== 'day' || !day(e.date.value)) return '';
  const next = new Date(`${e.date.value}T12:00:00Z`);
  next.setUTCDate(next.getUTCDate() + 1);
  const desc = [`Statut : ${STATUS_ICS[e.status] || e.status} · ${CONF_ICS[e.confidence] || ''}`];
  if (e.extraDates?.prerelease) desc.push(`Avant-premières : ${dateFr(e.extraDates.prerelease)}`);
  if (e.extraDates?.end) desc.push(`Jusqu’au ${dateFr(e.extraDates.end)}`);
  const kids = children(e.id).filter(k => k.date?.value === e.date.value);
  if (kids.length) desc.push(`Produits : ${kids.map(k => k.name.fr || k.name.en).join(', ')}`);
  if (e.sources[0]?.url) desc.push(`Source : ${e.sources[0].url}`);
  desc.push('Calendrier Cardex (dates indicatives, vérifie auprès du magasin).');
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Cardex//Calendrier des sorties//FR', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH',
    'BEGIN:VEVENT', `UID:${e.id}@cardex`, `DTSTAMP:${stampNow(now)}`, `DTSTART;VALUE=DATE:${ymd(e.date.value)}`,
    `DTEND;VALUE=DATE:${ymd(next.toISOString().slice(0, 10))}`, `SUMMARY:${escText(e.name.fr || e.name.en)}`,
    `DESCRIPTION:${escText(desc.join('\n'))}`, `STATUS:${e.confidence === 'rumeur' || e.confidence === 'marketplace' ? 'TENTATIVE' : 'CONFIRMED'}`,
    'TRANSP:TRANSPARENT'];
  if (/^https?:\/\//.test(url)) lines.push(`URL:${url}`);
  lines.push('END:VEVENT', 'END:VCALENDAR');
  return lines.map(l => `${foldLine(l)}\r\n`).join('');
}

// Pour les tests
export function _reset() { DB = null; P = null; }
