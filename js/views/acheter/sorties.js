// Acheter › Sorties : calendrier des sorties (SPEC-ETAPE1 §6). Résumé « Prochaine sortie », puces de type (Tout,
// Extensions, Coffrets, Événements) et « Sorties passées », liste par mois (« Date à venir » en dernier), action
// « S'abonner » (webcal, Google Agenda, copier l'adresse). Ouvrir la section marque les évènements comme vus (le point
// de l'onglet Acheter s'éteint). Paramètres : type=extensions|coffrets|evenements (absent : tout ; dernier choix
// gardé dans prefs.calType), passees=1. Contrat des sections : js/views/acheter.js.
// Dans « Tout », les produits d'une extension qui sortent le même jour qu'elle sont sur sa fiche (« 7 produits ») ;
// un produit qui a sa propre date (avant-premières) a sa ligne. Les puces de type montrent aussi les produits.
import { html, setHTML, delegate } from '../../core/dom.js';
import { num, plural, dateFr, relDay } from '../../core/format.js';
import { icon } from '../../core/icons.js';
import { setParams } from '../../core/router.js';
import { MESSAGES } from '../../core/net.js';
import * as prefs from '../../state/prefs.js';
import * as cal from '../../data/calendar.js';
import * as catalog from '../../data/catalog.js';
import * as sealed from '../../data/sealed.js';
import { ready as ptileReady } from '../ptile.js';
import * as C from '../sortie/common.js';

const TYPES = [['', 'Tout'], ['extensions', 'Extensions'], ['coffrets', 'Coffrets'], ['evenements', 'Événements']];
const MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
let box = null, ctx = null, st = { type: '', past: false }, failed = null, key = '', visible = false, extrasDone = 0;

const validType = t => TYPES.some(([k]) => k === t);
function readParams(r) {
  const q = r.q;
  const t = q.has('type') ? q.get('type') : prefs.get('calType', '');
  return { type: validType(t) ? t : '', past: q.get('passees') === '1' };
}
function params(obj) { setParams(obj); ctx?.refreshTabs(); }

// produit d'une extension qui sort le même jour qu'elle (montré sur la fiche de l'extension, pas en ligne à part)
function folded(e) {
  const p = e.parent ? cal.entry(e.parent) : null;
  return !!p && e.date.value === p.date.value && e.date.precision === p.date.precision;
}

// ---------- liste ----------
function rowsOf(entries, t) {
  return entries.filter(e => {
    if (st.type ? C.groupOf(e) !== st.type : folded(e)) return false;
    return st.past ? cal.isPast(e, t) : !cal.isPast(e, t);
  });
}

// groupe d'une entrée : le mois (jour ou mois connu), la saison ou le trimestre, l'année, « Date à venir »
function groupKey(e) {
  const d = e.date;
  if (d.precision === 'none' || !d.value) return { k: 'none', label: 'Date à venir' };
  if (d.precision === 'day' || d.precision === 'month') {
    const y = d.value.slice(0, 4), m = Number(d.value.slice(5, 7));
    return { k: `${y}-${d.value.slice(5, 7)}`, label: `${MONTHS[m - 1][0].toUpperCase()}${MONTHS[m - 1].slice(1)} ${y}` };
  }
  const l = cal.dateLabel(e);
  return { k: `${cal.sortKey(e)}|${l}`, label: l[0].toUpperCase() + l.slice(1) };
}

function grouped(list) {
  const out = new Map();
  for (const e of list) {
    const g = groupKey(e);
    if (!out.has(g.k)) out.set(g.k, { label: g.label, items: [] });
    out.get(g.k).items.push(e);
  }
  const keys = [...out.keys()].sort((a, b) => (a === 'none') - (b === 'none') || a.localeCompare(b));
  if (st.past) {                                   // passées : la plus récente d'abord
    keys.reverse();
    for (const g of out.values()) g.items.reverse();
  }
  return keys.map(k => out.get(k));
}

function metaOf(e) {
  const bits = [];
  const kids = cal.children(e.id);
  if (!st.type) {
    const same = kids.filter(k => folded(k));
    if (same.length) bits.push(plural(same.length, 'produit', 'produits'));
  }
  const pre = e.extraDates.prerelease || kids.find(k => k.type === 'prerelease' && k.date.precision === 'day')?.date.value;
  if (pre && !cal.isPast(e) && !st.past) bits.push(`avant-premières le ${dateFr(pre)}`);
  if (e.extraDates.end) bits.push(`jusqu’au ${dateFr(e.extraDates.end)}`);
  if (e.parent && st.type) {                       // produit montré seul : son extension, si son nom ne la dit pas
    const p = cal.entry(e.parent);
    if (p && !C.nameOf(e).includes(C.shortName(p))) bits.push(C.shortName(p));
  }
  if (C.englishOnly(e)) bits.push('nom anglais');
  return bits;
}

// « dès X € (vendeurs Cardmarket) · toutes langues » : ligne à part, jamais coupée (§1.8 : toujours qualifié)
function lowOfRow(e) {
  if (e.type === 'set' || !e.links.cardmarket.length) return '';
  const l = C.lowOf(e);
  return l ? C.lowShort(l) : '';
}

function rowHTML(e) {
  const f = cal.followed(e.id) || (e.parent && cal.followed(e.parent));
  const bits = metaOf(e);
  const low = lowOfRow(e);
  const label = [C.nameOf(e), C.TYPE_LABEL[e.type], cal.dateLabel(e), C.statusText(e),
    e.confidence !== 'officiel' ? C.CONF_LABEL[e.confidence] : '', f ? 'suivie' : '', ...bits, low].filter(Boolean).join(', ');
  return html`<a class="row cal-row" href="#/sortie/${encodeURIComponent(e.id)}" data-entry="${e.id}" aria-label="${label}">${C.leadHTML(e)}<span class="body"><span class="t">${C.nameOf(e)}</span><span class="s cal-when"><span class="cal-d">${cal.dateLabel(e)}</span>${C.badgesHTML(e)}${
    f ? html`<span class="cal-flag">${icon('star-fill', { size: 12 })}</span>` : ''}</span>${
    bits.length ? html`<span class="s cal-meta"><span>${bits.join(' · ')}</span></span>` : ''}${
    low ? html`<span class="s cal-meta cal-low"><span>${low}</span></span>` : ''}</span>${icon('chevron-right', { cls: 'chev' })}</a>`;
}

function emptyHTML(all) {
  if (st.past) return html`<div class="empty" data-content><span class="ic">${icon('clock')}</span><b>Aucune sortie passée</b><p>${st.type ? 'Rien de ce type dans les sorties passées.' : 'Les sorties passées apparaîtront ici.'}</p>${st.type ? html`<button type="button" class="btn" data-type="">Voir toutes les sorties passées</button>` : ''}</div>`;
  if (st.type && all) return html`<div class="empty" data-content><span class="ic">${icon('calendar')}</span><b>Rien d’annoncé dans ce type</b><p>Aucune sortie à venir pour ce type de produit pour l’instant.</p><button type="button" class="btn" data-type="">Voir toutes les sorties</button></div>`;
  return html`<div class="empty" data-content><span class="ic">${icon('calendar')}</span><b>Aucune sortie annoncée</b><p>Le calendrier se met à jour chaque jour avec les annonces officielles et les nouveaux produits de Cardmarket.</p></div>`;
}

// prochaine sortie : la prochaine extension officielle à venir, sinon la prochaine annonce officielle
function nextOf(entries, t) {
  const up = entries.filter(e => !e.parent && e.confidence === 'officiel' && !cal.isPast(e, t) && e.date.precision !== 'none');
  return up.find(e => e.type === 'set') || up[0] || null;
}

function summaryHTML(entries, t) {
  const n = nextOf(entries, t);
  if (!n) return '';
  const lo = cal.bounds(n.date)[0];
  const when = n.date.precision === 'day' && lo ? (lo === t ? 'aujourd’hui' : relDay(lo)) : '';
  const pre = n.extraDates.prerelease || cal.children(n.id).find(k => k.type === 'prerelease')?.date.value;
  const sub = [when, pre && pre >= t ? `avant-premières le ${dateFr(pre)}` : ''].filter(Boolean).join(' · ');
  return html`<a class="cal-next" data-content href="#/sortie/${encodeURIComponent(n.id)}" aria-label="Prochaine sortie : ${C.shortName(n)}, ${cal.dateLabel(n)}${sub ? `, ${sub}` : ''}"><span class="body"><span class="cal-next-k">Prochaine sortie</span><span class="cal-next-t"><b>${C.shortName(n)}</b><i aria-hidden="true">·</i><span>${cal.dateLabel(n)}</span></span>${
    sub ? html`<span class="cal-next-s">${sub}</span>` : ''}</span>${icon('chevron-right', { cls: 'chev' })}</a>`;
}

function chipsHTML(entries, t) {
  const pool = entries.filter(e => (st.past ? cal.isPast(e, t) : !cal.isPast(e, t)));
  const count = k => pool.filter(e => (k ? C.groupOf(e) === k : !folded(e))).length;
  return html`${TYPES.map(([k, l]) => html`<button type="button" class="chip" data-type="${k}" aria-pressed="${st.type === k ? 'true' : 'false'}">${l}<span class="n">${num(count(k))}</span></button>`)}<button type="button" class="chip cal-past" data-past aria-pressed="${st.past ? 'true' : 'false'}">${icon('clock', { size: 14 })}Sorties passées</button>`;
}

function render(force = false) {
  const d = cal.loaded();
  if (!d) return;
  const t = cal.today();
  const k = `${st.type}|${st.past}|${d.built}|${t}|${JSON.stringify(prefs.get('calFollow', []))}|${extrasDone}`;
  if (k === key && !force) return;
  key = k;
  const list = rowsOf(d.entries, t);
  const chips = box.querySelector('.cal-chips');
  const a = document.activeElement;
  const focused = chips.contains(a) ? (a.hasAttribute('data-past') ? 'past' : a.dataset.type ?? null) : null;
  const sx = chips.scrollLeft;
  setHTML(chips, chipsHTML(d.entries, t));
  chips.scrollLeft = sx;
  if (focused != null) chips.querySelector(focused === 'past' ? '[data-past]' : `[data-type="${focused}"]`)?.focus({ preventScroll: true });
  setHTML(box.querySelector('.cal-sum'), summaryHTML(d.entries, t));
  const groups = grouped(list);
  setHTML(box.querySelector('.cal-list'), groups.length
    ? html`${groups.map((g, i) => html`<div class="sect">${g.label}</div><div class="group cal-group"${i ? '' : html` data-content`}>${g.items.map(rowHTML)}</div>`)}`
    : emptyHTML(d.entries.length > 0));
  const built = d.built ? dateFr(d.built.slice(0, 10)) : '';
  const cmDay = d.entries.find(e => e.cm?.d)?.cm.d;
  box.querySelector('.cal-credit').textContent = [built ? `Calendrier mis à jour le ${built}` : '', 'communiqués officiels, Cardmarket, presse', 'dates indicatives',
    cmDay ? `offres Cardmarket du ${dateFr(cmDay)}` : ''].filter(Boolean).join(' · ');
}

function skeleton() {
  const rows = Array.from({ length: 6 }, () => html`<span class="row sk-row"><span class="sk-a"></span><span class="body"><span class="sk-t"></span><span class="sk-s"></span></span></span>`);
  return html`<div class="sect"><span class="sk cal-sk-sect"></span></div><div class="group" aria-busy="true" data-content>${rows}</div>`;
}

function build() {
  setHTML(box, html`<div class="cal-sum"></div><div class="chips cal-chips" role="group" aria-label="Filtrer les sorties"></div><div class="cal-list"></div><p class="caption cal-credit"></p>`);
  box.dataset.built = '1';
}

async function load(signal) {
  failed = null;
  try { await cal.load(); } catch (e) { failed = e; }
  if (signal?.aborted) return false;
  if (failed) {
    setHTML(box, html`<div class="empty" data-content><span class="ic">${icon('wifi-off')}</span><b>Calendrier indisponible</b><p>${MESSAGES[failed.kind] || 'Connexion impossible'}. Le calendrier des sorties s’affichera dès que la connexion reviendra.</p><button type="button" class="btn" data-reload>Réessayer</button></div>`);
    box.dataset.built = '';
    key = '';
    return false;
  }
  return true;
}

// logos des séries, photos et offres du catalogue : en plus, jamais bloquants (hors ligne : sans eux)
function extras() {
  return Promise.all([catalog.sets().catch(() => null), sealed.load().catch(() => null), ptileReady().catch(() => null)])
    .then(([s, p]) => { extrasDone = (s ? 1 : 0) + (p ? 2 : 0); });
}

export default {
  mount(el, c) {
    box = el;
    ctx = c;
    delegate(box, 'click', '[data-type]', (e, b) => {
      const t = b.dataset.type;
      if (t === st.type) return;
      st.type = t;
      prefs.set('calType', t);
      params({ type: t || null });
      render();
      if (b.classList.contains('btn')) box.querySelector('.cal-chips [data-type=""]')?.focus({ preventScroll: true });
    });
    delegate(box, 'click', '[data-past]', () => {
      st.past = !st.past;
      params({ passees: st.past ? '1' : null });
      render();
    });
    delegate(box, 'click', '[data-reload]', async () => {
      if (!(await load(ctx.signal()))) return;
      build();
      render(true);
      cal.markSeen();
    });
  },

  async show(r) {
    visible = true;
    st = readParams(r);
    if (!cal.loaded()) {
      if (!box.dataset.built) build();
      setHTML(box.querySelector('.cal-sum'), '');
      setHTML(box.querySelector('.cal-list'), skeleton());
      key = '';
      // les extras ont 800 ms : la première image a ses logos et ses prix sans attendre un réseau lent
      const [ok] = await Promise.all([load(r.signal), Promise.race([extras(), new Promise(res => setTimeout(res, 800))])]);
      if (!ok || r.signal.aborted) return;
    }
    if (!box.dataset.built) build();
    render();
    cal.markSeen();                                // section ouverte : les évènements sont vus, le point s'éteint
    extras().then(() => { if (visible && cal.loaded() && box.dataset.built) render(); });
  },

  resume() { visible = true; if (cal.loaded() && box.dataset.built) { render(); cal.markSeen(); } },
  hide() { visible = false; },

  actions: () => [{ icon: 'calendar-plus', label: 'S’abonner au calendrier', onClick: () => C.openSubscribe() }],

  href() {
    if (/^#\/acheter\/sorties(\?|$)/.test(location.hash)) return location.hash;
    const q = new URLSearchParams();
    if (st.type) q.set('type', st.type);
    if (st.past) q.set('passees', '1');
    const s = q.toString();
    return `#/acheter/sorties${s ? `?${s}` : ''}`;
  },

  info: () => ({
    title: 'Sorties',
    body: [
      'Le calendrier des sorties du JCC Pokémon en France : extensions, coffrets, avant-premières et ventes spéciales, avec leur date et leurs sources.',
      'À venir : annoncée, pas encore sortie. Précommandes : des vendeurs Cardmarket proposent déjà le produit. Disponible : sortie (la série est arrivée dans le catalogue de Cardex, ou la date officielle est passée).',
      `Fiabilité : ${C.CONF_LONG.officiel} ${C.CONF_LONG.revendeur} ${C.CONF_LONG.rumeur} ${C.CONF_LONG.marketplace}`,
      C.LOW_LONG,
      C.PP_LONG,
      'Suis une sortie (étoile de sa fiche) : le point de l’onglet Acheter s’allume aussi pour ses précommandes, ses changements de date et sa sortie. « S’abonner » ajoute tout le calendrier à ton agenda.',
      C.SOURCES_TEXT,
      C.CM_CREDIT,
    ],
  }),
};
