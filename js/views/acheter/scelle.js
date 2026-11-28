// Acheter › Scellé : le catalogue (W-R : recherche, tri, langue, puces de type avec compte). Les pistes sont parties
// dans Investir › Indices (SPEC-ETAPE1 §6). Paramètres dans l'adresse : q, type, tri, langue (int|ja|tout ; défaut :
// prefs sealedLang). Chaque ligne : cote (tendance) et variation, « dès X € · toutes langues » (offre la moins chère de
// Cardmarket, toutes langues et tous états : SPEC-ETAPE1 §1.8), « À venir · <date> » quand le calendrier des sorties
// (js/data/calendar.js) dit que le produit n'est pas encore sorti.
import { html, setHTML, delegate, selectChip } from '../../core/dom.js';
import { num, plural, dateFr, eur } from '../../core/format.js';
import { icon } from '../../core/icons.js';
import { setParams } from '../../core/router.js';
import { yieldToMain, whenIdle } from '../../core/idle.js';
import * as col from '../../state/collection.js';
import * as prefs from '../../state/prefs.js';
import { MESSAGES } from '../../core/net.js';
import * as sealed from '../../data/sealed.js';
import { pimgHTML, changeOf, blocOf, shortStill, priceText, ready as ptileReady } from '../ptile.js';

const PAGE = 60;
const LANGS = [['int', 'International'], ['ja', 'Japonais'], ['tout', 'Toutes les langues']];
const PREF_OF = { int: 'int', ja: 'ja', tout: 'int+ja' };
const FROM_PREF = { int: 'int', ja: 'ja', 'int+ja': 'tout' };
// libellés du tri : « Évolution » pour un gain (SPEC-ETAPE1 §1.8)
const SORT_LABEL = { mult: 'Évolution depuis le premier prix' };

let box = null, ctx = null;
let st = { q: '', type: '', tri: 'new', lang: 'int' };
let shown = PAGE, cur = [], keyC = '', wrev = 0, qT = 0, failed = null;
let catK = null, counts0 = null;
let pend = null, pendStop = null, ownSig = '', warmed = false;

const defLang = () => FROM_PREF[prefs.get('sealedLang', 'int')] || 'int';

// ---------- calendrier des sorties (CAL, facultatif : absent, hors ligne ou en panne, la liste s'affiche sans) ----------
// (exporté pour la fiche produit : un seul chargement, un seul module)
let calMod = null, calP = null;
export function calendar() {
  calP ??= import('../../data/calendar.js')
    .then(async m => { await m.load(); calMod = m; return m; })
    .catch(() => { calP = null; return null; });
  return calP;
}
// attendu au plus 800 ms : un calendrier lent (réseau faible) ne retient pas le catalogue ; s'il arrive ensuite, la
// liste est refaite (lateCal). La fiche produit fait de même (lateExtras).
const calendarSoon = (ms = 800) => Promise.race([calendar(), new Promise(res => setTimeout(res, ms, null))]);
const today = () => new Date().toLocaleDateString('sv');
// { label, entry } quand le produit n'est pas encore sorti : entrée du calendrier dont le statut n'est pas « sorti »
// (date du calendrier), sinon date de sortie du catalogue encore à venir ; null sinon
export function soonOf(p, cal = calMod) {
  if (!p) return null;
  let e = null;
  try { e = cal?.byCardmarket?.(p.id) || null; } catch { e = null; }
  if (e) {
    if (e.status === 'sorti') return null;
    let label = '';
    try { label = cal.dateLabel(e) || ''; } catch { label = ''; }
    return { label: label || 'date à venir', entry: e };
  }
  return p.rel && p.rel > today() ? { label: dateFr(p.rel), entry: null } : null;
}
export const soonText = s => `À venir · ${s.label}`;

// paramètre changé : adresse mise à jour (sans entrée d'historique) et lien de l'onglet « Scellé » aussi
function params(obj) {
  setParams(obj);
  ctx?.refreshTabs();
}

function readParams(r) {
  const q = r.q;
  const lang = LANGS.some(([k]) => k === q.get('langue')) ? q.get('langue') : defLang();
  const type = q.get('type') || '';
  const tri = sealed.SORTS[q.get('tri')] ? q.get('tri') : 'new';
  return { q: (q.get('q') || '').slice(0, 80), type: type === 'suivis' || sealed.KIND[type] ? type : '', tri, lang };
}

// ---------- ligne du catalogue ----------
const ownText = o => (o ? (o.qty > 1 ? `${o.qty} possédés` : '1 possédé') : '');
// insécables : à l'étroit, la ligne passe à la ligne avant « · toutes langues », jamais au milieu (ni coupée)
export const lowText = p => (p.low != null ? `dès\u00a0${eur(p.low)} ·\u00a0toutes\u00a0langues` : '');

function rowHTML(p, { key = null } = {}) {
  const own = col.sealedGet(p.id), watched = col.watching(p.id);
  const ch = changeOf(p, key);
  const soon = soonOf(p);
  const bloc = blocOf(p.sid);
  const s2 = [bloc || (p.set && !p.fr.includes(p.set) ? p.set : ''), soon ? '' : sealed.year(p), sealed.isJa(p) ? 'Japonais' : ''].filter(Boolean).join(' · ');
  const notes = [watched ? html`<span class="mk-flag">${icon('star-fill', { size: 12 })}<span class="mk-flagt">suivi</span></span>` : '', own ? html`<span class="mk-own">${ownText(own)}</span>` : '',
    ch.still ? html`<span class="mk-since">${shortStill(ch.still)}</span>` : ''].filter(Boolean);
  const low = lowText(p);
  const label = [p.fr, sealed.isJa(p) ? 'japonais' : '', soon ? soonText(soon) : '', p.eur == null ? priceText(p) : `cote ${eur(p.eur)}`,
    low ? `en vente dès ${eur(p.low)}, toutes langues, tous états` : '', ch.text, watched ? 'suivi' : '', ownText(own)].filter(Boolean).join(', ');
  return html`<a class="row mk-prow" href="#/produit/${p.id}" data-product="${p.id}" aria-label="${label}"><span class="sq">${pimgHTML(p)}</span><span class="body"><span class="t">${p.fr}</span>${
    soon ? html`<span class="s ach-soon"><span><b>À venir</b> · ${soon.label}</span></span>` : ''}${
    s2 ? html`<span class="s"><span>${s2}</span></span>` : ''}${
    low ? html`<span class="s ach-low"><span>${low}</span></span>` : ''}${
    notes.length ? html`<span class="s mk-note">${notes.map((n, i) => html`${i ? html`<i aria-hidden="true">·</i>` : ''}${n}`)}</span>` : ''}</span><span class="end">${
    p.eur == null ? html`<span class="mk-nosale">Pas de vente récente</span>` : html`<span class="price">${eur(p.eur)}</span>`}${ch.html}</span></a>`;
}

// ---------- squelette de la section ----------
function build() {
  setHTML(box, html`<div class="mk-cat">
<label class="search mk-search">${icon('search')}<input type="search" enterkeyhint="search" autocomplete="off" spellcheck="false" aria-label="Rechercher un produit scellé" placeholder="Série ou produit (ex. Dracaufeu, 151)"><button type="button" class="search-clear" aria-label="Effacer la recherche">${icon('close')}</button></label>
<div class="chips mk-cchips" role="group" aria-label="Trier et filtrer"></div>
<div class="group mk-list mk-plist"></div><div class="mk-pempty"></div>
<div class="btns"><button type="button" class="btn block" data-more hidden>Afficher plus</button></div>
<p class="caption mk-credit"></p>
</div>`);
  box.dataset.built = '1';
}

const skeleton = () => html`${Array.from({ length: 6 }, () => html`<span class="row sk-row"><span class="sk-a"></span><span class="body"><span class="sk-t"></span><span class="sk-s"></span></span></span>`)}`;

const creditLine = () => { const d = sealed.loaded()?.priceDate; return d ? `Cotes Cardmarket du ${dateFr(d)} · photos TCGplayer (version anglaise)` : ''; };

// ---------- catalogue ----------
function chipsHTML(counts) {
  const sort = selectChip({ label: 'Trier', options: sealed.sortOptions(st.tri).map(([k, t]) => [k, SORT_LABEL[k] || t]), value: st.tri, name: 'tri', cls: 'mk-sel' });
  const lang = selectChip({ label: 'Langue', options: LANGS, value: st.lang, name: 'langue', cls: 'mk-sel' });
  const chip = (k, label, n) => html`<button type="button" class="chip" data-type="${k}" aria-pressed="${st.type === k ? 'true' : 'false'}">${
    k === 'suivis' ? icon('star-fill', { size: 14 }) : ''}${label}<span class="n">${num(n || 0)}</span></button>`;
  const kinds = sealed.KIND_ORDER.filter(k => counts[k] || st.type === k);
  return [sort, lang, chip('', 'Tous', counts.all),
    counts.suivis || st.type === 'suivis' ? chip('suivis', 'Suivis', counts.suivis) : '',
    ...kinds.map(k => chip(k, sealed.CHIP[k], counts[k]))];
}

function emptyCat() {
  if (st.type === 'suivis' && !st.q) return html`<div class="empty"><span class="ic">${icon('star')}</span><b>Aucun produit suivi</b><p>Touche l’étoile d’une fiche produit pour le suivre.</p></div>`;
  const what = st.q ? html`Rien ne correspond à « ${st.q} »${st.type ? ' dans ce type' : ''}.` : 'Aucun produit de ce type dans cette langue.';
  const btn = st.type ? html`<button type="button" class="btn" data-type="">Chercher dans tous les types</button>`
    : st.lang !== 'tout' ? html`<button type="button" class="btn" data-lang="tout">Chercher dans toutes les langues</button>` : '';
  return html`<div class="empty"><span class="ic">${icon('search')}</span><b>Aucun produit</b><p>${what}</p>${btn}</div>`;
}

// puces (tri, langue, types) ; le focus clavier reste sur la même puce
function paintChips(counts) {
  counts0 = counts;
  const chips = box.querySelector('.mk-cchips');
  const focused = chips.contains(document.activeElement) ? document.activeElement : null;
  const fk = focused?.dataset.type ?? (focused?.tagName === 'SELECT' ? `sel:${focused.getAttribute('aria-label')}` : null);
  const sx = chips.scrollLeft;
  setHTML(chips, html`${chipsHTML(counts)}`);
  chips.scrollLeft = sx;
  // arrivée par un lien (puce d'un type) : la puce du type choisi est visible
  const on = !sx && st.type ? chips.querySelector('.chip[aria-pressed="true"]') : null;
  if (on && on.offsetLeft + on.offsetWidth > chips.clientWidth) chips.scrollLeft = on.offsetLeft - 16;
  if (fk != null) {
    const back = fk.startsWith?.('sel:') ? chips.querySelector(`select[aria-label="${fk.slice(4)}"]`) : chips.querySelector(`[data-type="${fk}"]`);
    back?.focus({ preventScroll: true });
  }
}

function renderCat(force = false) {
  const key = `${st.q}|${st.type}|${st.tri}|${st.lang}|${wrev}|${sealed.loaded() ? 1 : 0}|${calMod ? 1 : 0}`;
  if (key === keyC && !force) return;
  keyC = key;
  ownSig = sigOf();
  const input = box.querySelector('.mk-search input');
  if (input && input.value !== st.q && document.activeElement !== input) input.value = st.q;
  const { list, counts } = sealed.catalogue({ q: st.q, type: st.type, tri: st.tri, lang: st.lang, watch: col.watchList() });
  cur = list;
  if (!warmed) { warmed = true; whenIdle(sealed.warmSearch); }
  paintChips(counts);
  const g = box.querySelector('.mk-plist');
  const k = catK = sealed.sortKey(st.tri);
  g.hidden = !list.length;
  setHTML(g, html`${list.slice(0, shown).map(p => rowHTML(p, { key: k }))}`);
  g.removeAttribute('aria-busy');
  if (list.length) g.setAttribute('data-content', ''); else g.removeAttribute('data-content');
  setHTML(box.querySelector('.mk-pempty'), list.length ? '' : emptyCat());
  if (!list.length) box.querySelector('.mk-pempty .empty')?.setAttribute('data-content', '');
  moreBtn();
  box.querySelector('.mk-cat .mk-credit').textContent = [plural(list.length, 'produit', 'produits'), creditLine()].filter(Boolean).join(' · ');
}

function moreBtn() {
  const b = box.querySelector('[data-more]');
  const left = cur.length - shown;
  b.hidden = left <= 0;
  b.textContent = `Afficher plus (${num(Math.max(0, left))})`;
}

function appendMore() {
  const k = catK;
  const from = shown;
  shown += PAGE;
  box.querySelector('.mk-plist').insertAdjacentHTML('beforeend', cur.slice(from, shown).map(p => String(rowHTML(p, { key: k }))).join(''));
  moreBtn();
}

// ---------- ☆ ou Mon scellé changés (fiche produit) : seules les lignes concernées sont refaites ----------
const nodeOf = safe => { const t = document.createElement('template'); t.innerHTML = String(safe); return t.content.firstElementChild; };

function patchProducts(ids, watchChanged) {
  if (!keyC) return;
  if (watchChanged && st.type === 'suivis') { keyC = ''; return; }            // la liste elle-même change
  const g = box.querySelector('.mk-plist');
  for (const id of ids) {
    const p = sealed.get(id);
    const row = p && g.querySelector(`.row[data-product="${id}"]`);
    if (row) row.replaceWith(nodeOf(rowHTML(p, { key: catK })));
  }
  if (watchChanged && counts0) paintChips({ ...counts0, suivis: sealed.followedCount(st.q, col.watchList()) });
}

// changements vus section cachée (fiche produit ouverte) : appliqués au repos, ou au retour s'il n'est pas venu,
// jamais pendant le toucher de ☆
function queuePatch(ids, watchChanged) {
  pend ??= { ids: new Set(), watch: false };
  for (const id of ids) pend.ids.add(id);
  pend.watch ||= watchChanged;
  pendStop ??= whenIdle(flushPatch);
}
function flushPatch() {
  pendStop?.();
  pendStop = null;
  const q = pend;
  pend = null;
  if (q && sealed.loaded() && box.dataset.built) patchProducts([...q.ids], q.watch);
}
function dropPatch() { pendStop?.(); pendStop = pend = null; }

// la seule partie de la collection que montre la section : produits suivis et scellé possédé (quantités)
const sigOf = () => `${col.watchList().join(',')}|${col.sealedAll().map(o => `${o.id}:${o.qty}`).join(',')}`;

function setLang(lang) {
  st.lang = lang;
  prefs.set('sealedLang', PREF_OF[lang]);
  params({ langue: null });         // le choix est mémorisé : l'adresse n'en a plus besoin
  shown = PAGE;
  renderCat();
}

// ---------- chargement ----------
// calendrier arrivé après le premier rendu : la liste est refaite (lignes « À venir »)
function lateCal() {
  if (!calMod) calendar().then(m => { if (m && sealed.loaded() && box?.dataset.built) renderCat(); });
}

async function load(signal) {
  failed = null;
  try { await Promise.all([sealed.load(), ptileReady(), calendarSoon()]); }
  catch (e) { failed = e; }
  if (signal?.aborted) return false;
  if (failed) {
    const off = failed.kind === 'offline' || navigator.onLine === false;
    const msg = MESSAGES[failed.kind] || 'Connexion impossible';
    setHTML(box, html`<div class="empty" data-content><span class="ic">${icon(off ? 'wifi-off' : 'alert')}</span><b>Catalogue indisponible</b><p>${msg}. Le catalogue du scellé s’affichera dès que la connexion reviendra.</p><button type="button" class="btn" data-reload>Réessayer</button></div>`);
    box.dataset.built = '';
    keyC = '';
    return false;
  }
  return true;
}

export default {
  mount(el, c) {
    box = el;
    ctx = c;
    delegate(box, 'input', '.mk-search input', (e, input) => {
      clearTimeout(qT);
      qT = setTimeout(() => {
        const q = input.value.trim().slice(0, 80);
        if (q === st.q) return;
        st.q = q;
        shown = PAGE;
        params({ q: q || null });
        renderCat();
      }, input.value ? 200 : 0);
    });
    delegate(box, 'keydown', '.mk-search input', e => { if (e.key === 'Enter') e.target.blur(); });
    delegate(box, 'click', '[data-type]', (e, b) => {
      const t = b.dataset.type;
      if (t === st.type) return;
      st.type = t;
      shown = PAGE;
      params({ type: t || null });
      renderCat();
      if (b.classList.contains('btn')) box.querySelector('.mk-cchips [data-type=""]')?.focus({ preventScroll: true });
    });
    delegate(box, 'click', '[data-lang]', (e, b) => setLang(b.dataset.lang));
    delegate(box, 'change', '.mk-cchips select', (e, s) => {
      if (s.name === 'tri') {
        st.tri = sealed.SORTS[s.value] ? s.value : 'new';
        shown = PAGE;
        params({ tri: st.tri === 'new' ? null : st.tri });
        renderCat();
      } else if (s.name === 'langue') setLang(s.value);
    });
    delegate(box, 'click', '[data-more]', () => appendMore());
    delegate(box, 'click', '[data-reload]', async () => {
      if (!(await load(ctx.signal()))) return;
      build();
      renderCat(true);
      lateCal();
    });
  },

  async show(r) {
    const p = readParams(r);
    if (p.q !== st.q || p.type !== st.type || p.tri !== st.tri || p.lang !== st.lang) shown = PAGE;
    st = p;
    // ancienne adresse des pistes (vue=pistes, vue=catalogue) : cette vue n'existe plus ici, l'adresse est nettoyée
    if (r.q.has('vue')) params({ vue: null });
    if (!sealed.loaded()) {
      if (!box.dataset.built) build();
      const holder = box.querySelector('.mk-plist');
      if (holder) {
        setHTML(holder, skeleton());
        holder.hidden = false;
        holder.setAttribute('data-content', '');
        holder.setAttribute('aria-busy', 'true');
      }
      keyC = '';
      if (!(await load(r.signal))) return;
      await yieldToMain();          // lecture du catalogue et premier rendu : deux tâches distinctes
    } else {
      await ptileReady();
      if (!calMod) await calendarSoon();
    }
    if (r.signal.aborted) return;
    if (!box.dataset.built) build();
    const input = box.querySelector('.mk-search input');
    if (input && input.value.trim() !== st.q) input.value = st.q;     // adresse ouverte (lien, Retour) : le champ la suit
    flushPatch();
    renderCat();
    lateCal();
  },

  resume() { if (sealed.loaded() && box.dataset.built) { flushPatch(); renderCat(); } },
  hide() { clearTimeout(qT); },

  // ☆ ou Mon scellé : lignes corrigées sur place (au repos si la section est cachée) ; 'reload' (import, autre
  // onglet…) : tout refait, seulement si le suivi ou le scellé possédé ont changé (pas pour les cartes seules)
  onChange(events, isVisible) {
    if (events.some(e => e.type === 'reload')) {
      const sig = sigOf();
      if (sig === ownSig) return;
      ownSig = sig;
      dropPatch();
      wrev++;
      if (isVisible && sealed.loaded() && box.dataset.built) renderCat();
      return;
    }
    const mine = events.filter(e => e.type === 'watch' || e.type === 'sealed');
    if (!mine.length) return;
    ownSig = sigOf();
    if (!sealed.loaded() || !box.dataset.built) return;
    const ids = [...new Set(mine.map(e => Number(e.id)))], w = mine.some(e => e.type === 'watch');
    if (mine.length > 40) { dropPatch(); wrev++; }
    else if (isVisible) patchProducts(ids, w);
    else queuePatch(ids, w);
    if (isVisible) renderCat();     // ne refait que ce qui a été invalidé (liste « Suivis »)
  },

  // adresse de la section avec ses filtres : lien de l'onglet « Scellé »
  href() {
    if (/^#\/acheter\/scelle(\?|$)/.test(location.hash) && !/[?&]vue=/.test(location.hash)) return location.hash;      // section affichée : son adresse
    const q = new URLSearchParams();
    if (st.q) q.set('q', st.q);
    if (st.type) q.set('type', st.type);
    if (st.tri !== 'new') q.set('tri', st.tri);
    if (st.lang !== defLang()) q.set('langue', st.lang);
    const t = q.toString();
    return `#/acheter/scelle${t ? `?${t}` : ''}`;
  },

  info() {
    return {
      title: 'Scellé',
      body: [
        'Les produits scellés du JCC vendus sur Cardmarket (displays, coffrets, bundles, blisters, Pokébox…), avec leur cote et son évolution, calculée sur l’historique que Cardex enregistre chaque jour.',
        'La cote est la tendance Cardmarket du produit. « Dès X € » est l’offre la moins chère du moment sur Cardmarket, toutes langues et tous états confondus : un produit en langue étrangère ou abîmé peut être moins cher. La fiche d’un produit donne les liens vers Cardmarket et les boutiques.',
        '« À venir » : le produit n’est pas encore sorti d’après le calendrier des sorties (onglet Sorties), avec sa date prévue.',
        'International : les produits vendus en Europe (Cardmarket ne sépare pas leurs langues). Japonais : les produits japonais, vendus à part. Les cartons et présentoirs (vente aux boutiques) ont leur propre puce. Les produits que tu suis restent visibles dans toutes les langues.',
        'Les tendances passées des cotes (pistes et indices par ère) sont dans l’onglet Investir.',
        'Liens directs, sans affiliation : Cardex ne vend rien et ne touche aucune commission.',
        sealed.creditText(),
        sealed.PHOTO_CREDIT,
      ],
    };
  },
};
