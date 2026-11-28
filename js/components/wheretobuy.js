// « Où acheter » : liens de recherche vers Cardmarket et les boutiques (data/shops.json, tenu à la main, SPEC-ETAPE1
// §4.2 et §5.3). Cardex ne lit jamais ces sites : il construit un lien que la personne touche (nouvel onglet,
// rel="noopener noreferrer", sans paramètre d'affiliation). La requête est encodée dans l'adresse et échappée dans le
// texte ; un motif qui n'est pas en https, sans {q}, ou qui ne donne pas une adresse valide est écarté.
//
//   await load()                                    → données validées | null (fichier absent ou hors ligne : réessayé)
//   buyLinksHTML({ kind: 'sealed' | 'card', query, cardmarket /* url */ }) → Safe (groupes de liens, une ligne d'aide)
//     sealed : Cardmarket (cardmarket ou recherche de query), puis les boutiques par groupe (shops[].for contient 'sealed')
//     card   : Cardmarket filtré (français, Near Mint ou mieux : language=2&minCondition=2), Cardmarket sans filtre
//              (secours), puis eBay, Vinted, Leboncoin (recherche « <nom> <numéro> »)
//   cmFiltered(url) → url avec les filtres de langue et d'état (recherche B §3, à vérifier à la main)
//   searchUrl(pattern, query) → url | ''
import { html } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { data, NetError } from '../core/net.js';

export const NOTE = 'Vérifie le prix et le stock sur le site.';
// Cardmarket : idLanguage 2 = français, minCondition 2 = Near Mint (1 Mint … 7 Poor) — recherche B §3
export const CM_FILTER = 'language=2&minCondition=2';
const CM_SEARCH = 'https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString={q}';
const KINDS = ['sealed', 'card'];

// ---------- données ----------
let DATA = null, P = null;
const str = (v, n = 80) => (typeof v === 'string' ? v.trim().slice(0, n) : '');
const day = v => (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : null);
const ID = /^[a-z0-9-]{1,30}$/;

// motif de recherche sûr : https, {q} présent, adresse valide une fois remplie
export const okPattern = p => typeof p === 'string' && p.length <= 300 && /^https:\/\/[a-z0-9.-]+\.[a-z]{2,}\//i.test(p)
  && p.includes('{q}') && !!searchUrl(p, 'test');

function prep(j) {
  if (!j || typeof j !== 'object') return null;
  const groups = (Array.isArray(j.groups) ? j.groups : [])
    .filter(g => g && ID.test(g.id) && str(g.label)).map(g => ({ id: g.id, label: str(g.label, 60) }));
  const gid = new Set(groups.map(g => g.id));
  const seen = new Set();
  const once = s => !seen.has(s.id) && seen.add(s.id);
  const shops = (Array.isArray(j.shops) ? j.shops : [])
    .filter(s => s && ID.test(s.id) && str(s.name) && gid.has(s.group) && okPattern(s.search) && once(s))
    .map(s => ({
      id: s.id, name: str(s.name, 40), group: s.group, search: s.search,
      for: (Array.isArray(s.for) ? s.for : ['sealed']).filter(k => KINDS.includes(k)),
      checked: day(s.checked), readable: s.readable === true,
    }));
  seen.clear();
  const singles = (Array.isArray(j.singles) ? j.singles : [])
    .filter(s => s && ID.test(s.id) && str(s.name) && okPattern(s.search) && once(s))
    .map(s => ({ id: s.id, name: str(s.name, 40), search: s.search, checked: day(s.checked), readable: s.readable === true }));
  return { v: j.v, groups, shops, singles };
}

// mémorisé ; null si le fichier manque (ancien déploiement) ou ne se lit pas (hors ligne sans copie : réessayé)
export function load() {
  P ??= data('data/shops.json').then(prep, e => {
    P = null;
    if (!(e instanceof NetError)) throw e;
    return null;
  }).then(d => (d ? (DATA = d) : DATA));
  return P;
}
export const loaded = () => DATA;

// ---------- adresses ----------
// requête : texte simple, sans caractères de contrôle, espaces réduits, 120 caractères au plus
export const cleanQuery = q => String(q ?? '').replace(/[\u0000-\u001f\u007f‪-‮⁦-⁩]/g, ' ')
  .replace(/[’‘]/g, "'").replace(/\s+/g, ' ').trim().slice(0, 120);

export function searchUrl(pattern, query) {
  if (typeof pattern !== 'string' || !pattern.includes('{q}')) return '';
  const u = pattern.split('{q}').join(encodeURIComponent(cleanQuery(query)));
  return safeUrl(u);
}
// adresse https valide (sinon '') : jamais javascript:, data: ou une adresse relative
export function safeUrl(u) {
  try {
    const x = new URL(String(u ?? ''));
    return x.protocol === 'https:' && x.hostname.includes('.') ? x.href : '';
  } catch { return ''; }
}
// filtres ajoutés à la fin de la requête, avant un éventuel #fragment (le reste est gardé tel quel : pas de réécriture
// des espaces en « + ») ; jamais l'adresse sans filtre sous le libellé « filtré »
export function cmFiltered(url) {
  const u = safeUrl(url);
  if (!u) return '';
  const i = u.indexOf('#');
  const head = i < 0 ? u : u.slice(0, i), frag = i < 0 ? '' : u.slice(i);
  const base = head.replace(/([?&])(language|minCondition)=[^&]*/g, '$1').replace(/&{2,}/g, '&').replace(/[?&]+$/, '').replace(/\?&/, '?');
  return safeUrl(`${base}${base.includes('?') ? '&' : '?'}${CM_FILTER}${frag}`);
}

// ---------- rendu ----------
// une ligne de lien (nouvel onglet) ; label : nom accessible complet
function linkRow(href, t, s, label) {
  return html`<a class="row wtb-a" href="${href}" target="_blank" rel="noopener noreferrer" aria-label="${label}"><span class="body"><span class="t">${t}</span>${
    s ? html`<span class="s"><span>${s}</span></span>` : ''}</span>${icon('external', { cls: 'chev' })}</a>`;
}
const NEW_TAB = 's’ouvre dans un nouvel onglet';

export function buyLinksHTML({ kind = 'sealed', query = '', cardmarket = '' } = {}) {
  const q = cleanQuery(query);
  const k = KINDS.includes(kind) ? kind : 'sealed';
  const D = DATA;
  const out = [];
  const cmSingle = D?.singles.find(s => s.id === 'cardmarket');
  const plain = safeUrl(cardmarket) || searchUrl(cmSingle?.search || CM_SEARCH, q);
  const forQ = q ? ` « ${q} »` : '';
  if (k === 'card') {
    const f = cmFiltered(plain);
    out.push(html`<div class="group wtb-cm">${[
      f ? linkRow(f, 'Offres en français, Near Mint ou mieux', 'Cardmarket · vérifie les filtres sur la page',
        `Cardmarket : offres en français, Near Mint ou mieux (${NEW_TAB})`) : '',
      plain ? linkRow(plain, 'Toutes les offres', 'Cardmarket · toutes langues, tous états', `Cardmarket : toutes les offres, toutes langues, tous états (${NEW_TAB})`) : '',
    ]}</div>`);
    const others = (D?.singles || []).filter(s => s.id !== 'cardmarket')
      .concat((D?.shops || []).filter(s => s.for.includes('card')));
    const rows = others.map(s => { const u = searchUrl(s.search, q); return u ? linkRow(u, s.name, q ? `Recherche « ${q} »` : '', `${s.name} : rechercher${forQ} (${NEW_TAB})`) : ''; }).filter(Boolean);
    if (rows.length) out.push(html`<div class="sect">Autres sites</div><div class="group wtb-list">${rows}</div>`);
  } else {
    if (plain) out.push(html`<div class="group wtb-cm">${linkRow(plain, 'Cardmarket', 'Vendeurs particuliers et professionnels', `Cardmarket : rechercher${forQ} (${NEW_TAB})`)}</div>`);
    for (const g of D?.groups || []) {
      const rows = D.shops.filter(s => s.group === g.id && s.for.includes(k))
        .map(s => { const u = searchUrl(s.search, q); return u ? linkRow(u, s.name, '', `${s.name} : rechercher${forQ} (${NEW_TAB})`) : ''; }).filter(Boolean);
      if (rows.length) out.push(html`<div class="sect">${g.label}</div><div class="group wtb-list${rows.length >= 4 ? ' wtb-grid' : ''}">${rows}</div>`);
    }
  }
  if (!D) out.push(html`<p class="caption wtb-off">${icon('wifi-off', { size: 16 })}<span>Liste des boutiques indisponible pour l’instant (hors ligne).</span></p>`);
  out.push(html`<p class="caption wtb-note">${NOTE}</p>`);
  return html`${out}`;
}

// Pour les tests
export function _reset() { DATA = null; P = null; }
