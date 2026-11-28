// Investir › Indices (SPEC-ETAPE1 §6) : indice du scellé par ère (data/market/index.json, MK2) — courbe de l'ère choisie
// (lineChart), type (Tous, Displays, Coffrets Dresseur d'élite), tableau des ères (depuis la base, 30 jours, produits
// comptés), méthode et note sur les données rares dans la feuille ⓘ ; dessous, les « Pistes » venues d'Acheter › Scellé
// (tendances passées : pistes, pas des conseils). Paramètres : ere (id de bloc), type (all | box | etb) ; dernière ère
// choisie dans prefs.investEra. Contrat des sections : js/views/investir.js.
import { html, raw, setHTML, delegate } from '../../core/dom.js';
import { num, plural, dateFr, nbsp } from '../../core/format.js';
import { icon } from '../../core/icons.js';
import { setParams } from '../../core/router.js';
import { infoSheet } from '../../core/sheet.js';
import { MESSAGES } from '../../core/net.js';
import { lineChart, deltaHTML } from '../../components/chart.js';
import * as col from '../../state/collection.js';
import * as prefs from '../../state/prefs.js';
import * as sealed from '../../data/sealed.js';
import { ptileHTML, ready as ptileReady } from '../ptile.js';

const TYPES = [['all', 'Tous'], ['box', 'Displays'], ['etb', 'Coffrets Dresseur d’élite']];
const TYPE_LONG = { all: 'tous les types (sans cartons ni boosters à l’unité)', box: 'displays et demi-displays', etb: 'Coffrets Dresseur d’élite' };
const SMALL_N = 8;           // moins de produits comptés : pas d'évolution sur 30 jours (une vente isolée suffit à la faire bouger)
const RAIL = 12;
const FROM_PREF = { int: 'int', ja: 'ja', 'int+ja': 'tout' };
const WARN = ['Ce sont des pistes, pas des conseils. Elles classent les produits d’après l’évolution passée de leur cote Cardmarket, qui ne dit rien de l’avenir.',
  'Une hausse passée peut s’arrêter ou s’inverser. Vérifie toujours le prix et l’état d’un produit sur le site du vendeur.'];
const DAY = 86400000;
const ms = d => new Date(`${d}T12:00:00`).getTime();

let box = null, ctx = null, visible = false;
let idx = null, idxErr = null, era = '', type = 'all', chart = null, keyI = '', keyP = '', ptok = 0, loadingI = null;
let navRaf = 0;

const idxNum = v => nbsp(v.toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }));
const eraIds = () => Object.keys(idx?.eras || {});
const series = (e, g) => idx?.eras?.[e]?.[g] || null;

// dernière valeur, depuis la base, sur 30 jours (null si trop peu de produits ou pas de relevé 30 jours avant)
function stats(s) {
  if (!s?.d.length) return null;
  const i = s.d.length - 1, last = s.v[i], n = s.n[i];
  const t = ms(s.d[i]) - 30 * DAY;
  let j = -1;
  for (let k = i; k >= 0; k--) if (ms(s.d[k]) <= t) { j = k; break; }
  const c30 = j >= 0 && n >= SMALL_N ? ((last / s.v[j]) - 1) * 100 : null;
  return { last, base: last - 100, c30, n, first: s.d[0], date: s.d[i], small: n < SMALL_N };
}

// relevés rares au début : « un relevé le …, un le …, puis chaque jour depuis le … »
function sparse(s) {
  if (!s?.d.length) return '';
  // début de la série quotidienne : après le dernier écart de plus de 14 jours entre deux relevés
  const T = s.d.map(ms);
  let k = 0;
  for (let i = 1; i < T.length; i++) if (T[i] - T[i - 1] > 14 * DAY) k = i;
  const lone = s.d.slice(0, k).map(d => dateFr(d));
  const daily = dateFr(s.d[k]);
  if (!lone.length) return `Un relevé par jour (ou presque) depuis le ${daily}.`;
  return `${lone.map((d, i) => `${i ? 'un' : 'Un'} relevé le ${d}`).join(', ')}, puis presque chaque jour depuis le ${daily} : entre deux relevés éloignés, la courbe trace une droite.`;
}

// ---------- squelette de la section ----------
function build() {
  setHTML(box, html`<div class="chips iv-ichips" role="group" aria-label="Ère"></div>
<div class="iv-itool"><div class="seg" role="group" aria-label="Type de produits">${TYPES.map(([k, l]) => html`<button type="button" data-type="${k}" aria-pressed="${k === type ? 'true' : 'false'}">${l}</button>`)}</div></div>
<div class="iv-ihead" data-content></div>
<div class="iv-chart"></div>
<p class="caption iv-isparse"></p>
<div class="sect">Toutes les ères</div>
<div class="iv-etable"></div>
<p class="caption iv-icredit"></p>
<section class="iv-pistes" aria-labelledby="iv-p-h"><div class="sect iv-ph"><span class="grow" id="iv-p-h">Pistes</span></div><div class="iv-pbody"></div></section>`);
  box.dataset.built = '1';
  chart = null;
  keyI = keyP = '';
}

function skeleton() {
  setHTML(box.querySelector('.iv-ihead'), html`<div class="summary" aria-busy="true"><span class="hero"><span class="sk mk-sk-hero"></span></span><span class="meta"><span class="sk mk-sk-line"></span></span></div>`);
  setHTML(box.querySelector('.iv-chart'), html`<div class="sk iv-sk-chart"></div>`);
  setHTML(box.querySelector('.iv-etable'), html`<div class="group">${Array.from({ length: 4 }, () => html`<span class="row sk-row"><span class="body"><span class="sk-t"></span><span class="sk-s"></span></span></span>`)}</div>`);
}

// ---------- indice ----------
function pickEra(want) {
  const ids = eraIds();
  if (ids.includes(want)) return want;
  const p = prefs.get('investEra', '');
  return ids.includes(p) ? p : ids[0] || '';
}

function renderIndex() {
  const key = `${era}|${type}|${idx?.built}`;
  if (key === keyI) return;
  keyI = key;
  const E = idx.eras[era];
  const g = series(era, type) ? type : 'all';
  const s = series(era, g);
  const st = stats(s);
  // puces d'ère (le focus clavier reste sur la même) ; type (les vieilles ères n'ont que « Tous »)
  const chips = box.querySelector('.iv-ichips');
  const focused = chips.contains(document.activeElement) ? document.activeElement.dataset.era : null;
  const sx = chips.scrollLeft;
  setHTML(chips, html`${eraIds().map(e => html`<button type="button" class="chip" data-era="${e}" aria-pressed="${e === era ? 'true' : 'false'}">${idx.eras[e].name}</button>`)}`);
  chips.scrollLeft = sx;
  if (focused) chips.querySelector(`[data-era="${focused}"]`)?.focus({ preventScroll: true });
  const on = chips.querySelector('[aria-pressed="true"]');
  if (on && (on.offsetLeft + on.offsetWidth > chips.scrollLeft + chips.clientWidth || on.offsetLeft < chips.scrollLeft)) chips.scrollLeft = Math.max(0, on.offsetLeft - 16);
  for (const b of box.querySelectorAll('.iv-itool [data-type]')) {
    const has = !!series(era, b.dataset.type);
    b.setAttribute('aria-pressed', b.dataset.type === g ? 'true' : 'false');
    b.disabled = !has;
    b.title = has ? '' : 'Pas assez de produits de ce type dans cette ère';
  }
  // en-tête : valeur, depuis la base, 30 jours, produits comptés, date de la base de cette série
  setHTML(box.querySelector('.iv-ihead'), html`<div class="summary iv-isum"><span class="hero num">${idxNum(st.last)}</span><span class="meta full">Indice ${E.name} · ${TYPE_LONG[g]}</span>
<span class="meta full iv-ideltas"><span class="iv-d"><span>Depuis la base</span>${deltaHTML(st.base)}</span>${st.c30 != null ? html`<span class="iv-d"><span>30 jours</span>${deltaHTML(st.c30)}</span>` : html`<span>${st.small ? 'Trop peu de produits pour 30 jours' : '30 jours : pas encore de recul'}</span>`}</span>
<span class="meta full">Base 100 le ${dateFr(st.first)} · ${plural(st.n, 'produit compté', 'produits comptés')} le ${dateFr(st.date)}${g !== type ? ' · type non suivi dans cette ère' : ''}</span></div>`);
  const pts = sealed.indexPoints(idx, era, g);
  const el = box.querySelector('.iv-chart');
  if (!chart || !el.classList.contains('chart')) {
    setHTML(el, '');
    chart = lineChart(el, pts, { ranges: ['30j', '90j', 'tout'], range: 'tout', format: idxNum, label: `Indice du scellé, ${E.name}` });
  } else chart.update(pts);
  box.querySelector('.iv-isparse').textContent = sparse(s);
  renderTable();
  box.querySelector('.iv-icredit').textContent = `Indice calculé par Cardex sur les cotes Cardmarket (tendance), produits internationaux${idx.built ? `, jusqu’au ${dateFr(idx.built)}` : ''}.`;
}

function renderTable() {
  const rows = eraIds().map(e => {
    const g = series(e, type) ? type : 'all';
    return { e, name: idx.eras[e].name, g, st: stats(series(e, g)) };
  });
  setHTML(box.querySelector('.iv-etable'), html`<div class="group iv-tablewrap"><table class="iv-table"><caption class="sr">Indice du scellé par ère, ${TYPE_LONG[type]}</caption>
<thead><tr><th scope="col">Ère</th><th scope="col" class="n">Depuis la base</th><th scope="col" class="n">30 jours</th><th scope="col" class="n">Produits</th></tr></thead>
<tbody>${rows.map(r => html`<tr${r.e === era ? raw(' class="on"') : ''}><th scope="row"><button type="button" data-era="${r.e}" aria-pressed="${r.e === era ? 'true' : 'false'}"><span>${r.name}</span>${r.g !== type ? html`<small>tous types</small>` : ''}</button></th>
<td class="n">${deltaHTML(r.st.base)}</td><td class="n">${r.st.c30 != null ? deltaHTML(r.st.c30) : html`<span class="muted">—</span>`}</td><td class="n num${r.st.small ? ' iv-few' : ''}">${num(r.st.n)}</td></tr>`)}</tbody></table></div>
<p class="caption">Depuis la base : depuis le premier relevé de la série. 30 jours : « — » quand moins de ${num(SMALL_N)} produits sont comptés. Produits : comptés au dernier relevé.</p>`);
}

async function loadIndex(signal) {
  if (idx) return true;
  loadingI ??= sealed.index().then(v => { idx = v; idxErr = null; }, e => { idxErr = e; }).finally(() => { loadingI = null; });
  await loadingI;
  if (signal?.aborted) return false;
  if (idxErr) {
    setHTML(box.querySelector('.iv-ihead'), html`<div class="empty"><span class="ic">${icon('wifi-off')}</span><b>Indice indisponible</b><p>${MESSAGES[idxErr.kind] || 'Connexion impossible'}. L’indice s’affichera dès que la connexion reviendra.</p><button type="button" class="btn" data-again>Réessayer</button></div>`);
    setHTML(box.querySelector('.iv-chart'), '');
    setHTML(box.querySelector('.iv-etable'), '');
    chart = null;
    keyI = '';
    return false;
  }
  if (!idx || !eraIds().length) {
    setHTML(box.querySelector('.iv-ihead'), html`<div class="empty"><span class="ic">${icon('chart')}</span><b>Pas encore d’indice</b><p>L’indice du scellé se calcule chaque nuit sur l’historique des cotes. Reviens dans quelques jours.</p></div>`);
    setHTML(box.querySelector('.iv-chart'), '');
    setHTML(box.querySelector('.iv-etable'), '');
    idx = null;
    return false;
  }
  return true;
}

// ---------- pistes (venues d'Acheter › Scellé) ----------
// titres et sous-titres de js/data/sealed.js ideas(), récrits sans conseil ni promesse (SPEC-ETAPE1 §1.8)
function wordIdea(s) {
  const first = t => (t.split(/ : |\. /)[0] || t).replace(/\.$/, '');
  const per = s.per ? sealed.PER_LONG[s.per] : '';
  switch (s.id) {
    case 'reguliere': return { ...s, sub: `${first(s.sub)}.` };
    case 'dynamique': return { ...s, sub: 'Les plus fortes hausses récentes. Une hausse rapide peut aussi retomber.' };
    case 'sortie': return { ...s, sub: 'Sortis il y a moins de 10 mois, au plus 10 % au-dessus de leur premier prix connu.' };
    case 'plusvalues': return { ...s, title: s.title.replace('Les plus belles plus-values', 'Les plus fortes évolutions') };
    case 'baisse': return { ...s, sub: `${first(s.sub)}${per ? ` sur ${per}` : ''}.` };
    default: return s;
  }
}
const lang = () => FROM_PREF[prefs.get('sealedLang', 'int')] || 'int';

function ideaHTML(s, n) {
  const more = s.type ? `#/acheter/scelle?type=${s.type}` : `#/acheter/scelle?tri=${s.tri}`;
  return html`<section class="mk-idea" data-idea="${s.id}" aria-labelledby="iv-i-${s.id}"><div class="sect"><span class="grow" id="iv-i-${s.id}">${s.title}</span><span class="mk-rnav" hidden><button type="button" class="ibtn sm" data-rail="-1" aria-label="Produits précédents">${icon('chevron-left')}</button><button type="button" class="ibtn sm" data-rail="1" aria-label="Produits suivants">${icon('chevron-right')}</button></span>${
    s.list.length > 3 || s.type ? html`<a href="${more}" aria-label="Tout voir : ${s.title}">Tout voir${icon('chevron-right')}</a>` : ''}</div><p class="mk-isub">${s.sub}</p><div class="mk-rail" data-per="${s.per || ''}">${
    s.list.slice(0, n).map(p => ptileHTML(p, { key: s.per || null }))}</div></section>`;
}

async function renderPistes(signal) {
  const body = box.querySelector('.iv-pbody');
  if (!body) return;
  if (!sealed.loaded()) {
    if (!keyP) setHTML(body, html`<div class="mk-skrail" aria-busy="true">${Array.from({ length: 3 }, () => html`<span class="mk-sktile"><span class="sk mk-sk-sq"></span><span class="sk mk-sk-line"></span><span class="sk mk-sk-line s"></span></span>`)}</div>`);
    try { await Promise.all([sealed.load(), ptileReady()]); }
    catch (e) {
      if (signal?.aborted) return;
      keyP = '';
      setHTML(body, html`<div class="errrow" role="status">${icon('wifi-off')}<span class="grow">Pistes indisponibles · ${MESSAGES[e.kind] || 'Connexion impossible'}</span><button type="button" class="btn text" data-pretry>Réessayer</button></div>`);
      return;
    }
  } else await ptileReady();
  const key = `${lang()}|${col.watchList().join(',')}|${col.sealedAll().map(o => `${o.id}:${o.qty}`).join(',')}`;
  if (key === keyP) return;
  keyP = key;
  const tok = ++ptok;
  const S = sealed.ideas({ lang: lang(), watch: col.watchList() }).map(wordIdea);
  const L = lang() === 'int' ? '' : lang() === 'ja' ? ' · produits japonais' : ' · toutes les langues';
  const n = Math.min(RAIL, Math.ceil(innerWidth / (innerWidth >= 900 ? 172 : 152)));
  setHTML(body, html`<button type="button" class="mk-warn" data-warn>${icon('info', { size: 18 })}<span class="grow">Tendances passées : pistes, pas des conseils${L}</span>${icon('chevron-right', { size: 18 })}</button>
${S.length ? S.map(s => ideaHTML(s, n)) : html`<div class="empty"><span class="ic">${icon('box')}</span><b>Pas encore de piste</b><p>Les pistes se calculent sur l’historique des cotes : reviens dans quelques jours.</p></div>`}
<p class="caption mk-credit">${sealed.loaded()?.priceDate ? `Cotes Cardmarket du ${dateFr(sealed.loaded().priceDate)} · photos TCGplayer (version anglaise)` : ''}</p>`);
  // suite des rails (hors écran, à droite) après l'affichage
  requestAnimationFrame(() => setTimeout(() => {
    if (tok !== ptok) return;
    const byId = new Map(S.map(s => [s.id, s]));
    for (const rail of body.querySelectorAll('.mk-rail')) {
      const s = byId.get(rail.closest('.mk-idea')?.dataset.idea);
      if (s && rail.children.length < Math.min(RAIL, s.list.length)) rail.insertAdjacentHTML('beforeend', s.list.slice(rail.children.length, RAIL).map(p => String(ptileHTML(p, { key: s.per || null }))).join(''));
    }
    railNavSoon();
  }, 0));
}

// flèches des rails (ordinateur avec souris) : masquées quand tout tient, inactives en bout de rail
const NAVQ = typeof matchMedia === 'function' ? matchMedia('(min-width: 900px) and (hover: hover)') : null;
function railNav(rail) {
  const nav = rail.closest('.mk-idea')?.querySelector('.mk-rnav');
  if (!nav) return;
  const over = rail.scrollWidth > rail.clientWidth + 2;
  nav.hidden = !over;
  if (!over) return;
  const l = Math.abs(rail.scrollLeft);
  const [prev, next] = nav.querySelectorAll('button');
  prev.setAttribute('aria-disabled', l <= 2 ? 'true' : 'false');
  next.setAttribute('aria-disabled', l + rail.clientWidth >= rail.scrollWidth - 2 ? 'true' : 'false');
}
function railNavSoon() {
  if (!NAVQ?.matches || navRaf) return;
  navRaf = requestAnimationFrame(() => { navRaf = 0; if (visible) for (const r of box.querySelectorAll('.mk-rail')) railNav(r); });
}

// ---------- choix ----------
function setEra(e) {
  if (!idx?.eras[e] || e === era) return;
  era = e;
  prefs.set('investEra', e);
  setParams({ ere: e });
  ctx?.refreshTabs();
  renderIndex();
}
function setType(t) {
  if (!TYPES.some(([k]) => k === t) || t === type) return;
  type = t;
  setParams({ type: t === 'all' ? null : t });
  ctx?.refreshTabs();
  renderIndex();
}

export default {
  mount(el, c) {
    box = el;
    ctx = c;
    delegate(box, 'click', '[data-era]', (e, b) => setEra(b.dataset.era));
    delegate(box, 'click', '.iv-itool [data-type]', (e, b) => { if (!b.disabled) setType(b.dataset.type); });
    delegate(box, 'click', '[data-again]', async () => { skeleton(); if (await loadIndex(ctx.signal())) { era = pickEra(era); keyI = ''; renderIndex(); } });
    delegate(box, 'click', '[data-pretry]', () => renderPistes(ctx.signal()));
    delegate(box, 'click', '[data-warn]', () => infoSheet('Pistes', WARN));
    delegate(box, 'click', '[data-rail]', (e, b) => {
      if (b.getAttribute('aria-disabled') === 'true') return;
      const rail = b.closest('.mk-idea')?.querySelector('.mk-rail');
      if (!rail) return;
      const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
      rail.scrollBy({ left: Number(b.dataset.rail) * Math.max(172, rail.clientWidth - 172), behavior: still ? 'auto' : 'smooth' });
    });
    box.addEventListener('scroll', e => { if (e.target.classList?.contains('mk-rail')) railNav(e.target); }, { capture: true, passive: true });
    addEventListener('resize', () => { if (visible) railNavSoon(); }, { passive: true });
  },

  async show(r) {
    visible = true;
    const t = r.q.get('type');
    type = TYPES.some(([k]) => k === t) ? t : 'all';
    if (!box.dataset.built) build();
    if (!idx) skeleton();
    const pistes = renderPistes(r.signal);
    if (await loadIndex(r.signal)) {
      if (r.signal.aborted) return;
      era = pickEra(r.q.get('ere') || era);
      renderIndex();
    }
    await pistes;
  },
  resume() { visible = true; if (idx) renderIndex(); renderPistes(ctx?.signal()); railNavSoon(); },
  hide() { visible = false; },
  // ☆ ou scellé changé : pistes refaites (tuiles « suivi », « possédé »), tout de suite si la section est affichée
  onChange(events, isVisible) {
    if (!events.some(e => e.type === 'watch' || e.type === 'sealed' || e.type === 'reload')) return;
    if (isVisible && box.dataset.built) renderPistes(ctx?.signal());
  },
  href() {
    if (/^#\/investir\/indices(\?|$)/.test(location.hash)) return location.hash;
    const q = new URLSearchParams();
    if (era) q.set('ere', era);
    if (type !== 'all') q.set('type', type);
    const s = q.toString();
    return `#/investir/indices${s ? `?${s}` : ''}`;
  },
  info() {
    const s = idx ? series(era, series(era, type) ? type : 'all') : null;
    return {
      title: 'Indices',
      body: [
        'L’indice du scellé suit la cote des produits scellés de chaque ère (Méga-Évolution, Écarlate et Violet…). Il vaut 100 au premier relevé de la série.',
        'Méthode : à chaque relevé, Cardex compare la cote (tendance Cardmarket) de chaque produit à celle du relevé précédent, fait la moyenne géométrique de ces rapports et l’enchaîne à la valeur d’avant. Seuls les produits internationaux comptent, sans cartons ni boosters à l’unité. Une cote inchangée depuis plus de 30 jours, ou qui triple ou tombe au tiers d’un relevé à l’autre, est écartée.',
        `Données rares : ${s ? sparse(s) : 'un relevé en décembre 2024, un en juin 2026, puis chaque jour depuis septembre 2026.'} L’évolution sur 30 jours n’est affichée qu’à partir de ${num(SMALL_N)} produits comptés.`,
        'Quand l’historique ancien sera regroupé par semaine (à partir de 2027), les valeurs passées de l’indice pourront bouger un peu.',
        'Pistes : des listes de produits classés d’après l’évolution passée de leur cote. Ce sont des pistes, pas des conseils.',
        sealed.creditText(),
      ],
    };
  },
};
