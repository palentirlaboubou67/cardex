// Investir › Portefeuille (W-S, SPEC-ETAPE1 §6) : valeur du scellé possédé, somme payée, évolution (€ et %), puis
// évolution annualisée (TRI, après un an de détention), comparaison au Livret A et à l'inflation, valeur nette après
// frais de revente, valeur des cartes de la collection ; produits possédés (« J'ai vendu » par openSellSheet, lot
// modifiable), ventes (journal, totaux par année, évolution réalisée), produits suivis (objectif et note de watchGet).
// Le scellé et les produits suivis de l'ancienne version (identifiants TCGplayer) sont reliés à Cardmarket dès le
// chargement de ce module (main.js précharge Investir au repos) et après chaque import ; ce qui reste est signalé.
// Contrat des sections : js/views/investir.js. Formules : js/features/invest.js ; paramètres : data/invest/refs.json.
import { html, setHTML, delegate } from '../../core/dom.js';
import { eur, eurDelta, pct, num, plural, dateFr, dateDay, toDate } from '../../core/format.js';
import { icon } from '../../core/icons.js';
import { infoSheet, openSheet, menuSheet } from '../../core/sheet.js';
import { toast } from '../../core/toast.js';
import { MESSAGES } from '../../core/net.js';
import { go } from '../../core/router.js';
import { whenIdle } from '../../core/idle.js';
import { deltaHTML } from '../../components/chart.js';
import * as col from '../../state/collection.js';
import * as sealed from '../../data/sealed.js';
import { pimgHTML, ready as ptileReady, dayText } from '../ptile.js';
import { xirr, livretA, deflate, netResale, days as daysBetween, todayLocal } from '../../features/invest.js';
import { openSellSheet, parseEur } from '../../features/sell.js';
import { refs, cpiAt, cpiLast, feeRule, feeVerified, PLATFORM_LABEL, UNVERIFIED } from './refs.js';

let box = null, dirty = true, visible = false, linking = null, loading = null, R = null, Rerr = false;
const lows = new Map();          // id produit -> { since } (plus bas depuis le …), lu dans l'historique
let lowsKey = '';
const SALES_PAGE = 20;
let salesShown = SALES_PAGE;

const sign = v => (v > 0.004 ? 'up' : v < -0.004 ? 'down' : 'flat');
const monthLabel = m => toDate(`${m}-15`).toLocaleDateString('fr-FR', { month: 'short', year: 'numeric' });
const gainHTML = (g, base, big = false) => (g == null ? '' : html`<span class="mk-gain${big ? ' big' : ''} ${sign(g)}">${eurDelta(g)}${base ? html`<span class="per"> (${pct((g / base) * 100)})</span>` : ''}</span>`);

// ---------- calculs ----------
function lotsOf(db) {
  return col.sealedAll().map(o => ({ o, p: db?.byId.get(Number(o.id)) })).filter(x => x.p);
}

function perf(rows, today) {
  // lots complets : prix d'achat, date d'achat et cote connus
  const full = rows.filter(({ o, p }) => o.cost != null && o.at && p.eur != null);
  const out = { full: full.length, partial: rows.length - full.length, value: 0, cost: 0, oldest: null };
  if (!full.length) return out;
  const flows = [];
  for (const { o, p } of full) {
    out.value += p.eur * o.qty;
    out.cost += o.cost * o.qty;
    if (o.cost > 0) flows.push({ d: o.at, v: -o.cost * o.qty });
    if (!out.oldest || o.at < out.oldest) out.oldest = o.at;
  }
  out.age = daysBetween(out.oldest, today);
  out.tri = out.age >= 365 && flows.length ? xirr([...flows, { d: today, v: out.value }]) : null;
  if (R?.livretA?.rates?.length && flows.length) {
    out.livret = livretA(flows, R.livretA.rates, today);
    // le taux de la période d'achat la plus ancienne est-il vérifié ?
    const first = [...R.livretA.rates].reverse().find(r => r.from <= out.oldest);
    out.livretChecked = R.livretA.rates.filter(r => r.from >= (first?.from || '')).every(r => r.verified);
  }
  const last = cpiLast(R);
  if (last) {
    let adj = 0, ok = 0;
    for (const { o } of full) {
      const c = cpiAt(R, o.at.slice(0, 7));
      if (!c || o.at.slice(0, 7) < (R.cpi.values[0]?.m || '')) continue;
      adj += deflate(o.cost * o.qty, c.v, last.v);
      ok++;
    }
    if (ok === full.length) { out.constant = adj; out.cpiMonth = last.m; out.cpiProv = last.provisional; }
  }
  return out;
}

function salesByYear(list) {
  const years = new Map();
  for (const s of list) {
    const y = s.at.slice(0, 4);
    if (!years.has(y)) years.set(y, { y, list: [], net: 0, cost: 0, gain: 0, priced: 0, n: 0 });
    const Y = years.get(y);
    const net = s.price - (s.fees || 0) - (s.ship || 0);
    Y.list.push(s);
    Y.net += net;
    Y.n++;
    if (s.cost != null) { Y.cost += s.cost; Y.gain += net - s.cost; Y.priced++; }
  }
  return [...years.values()].sort((a, b) => (a.y < b.y ? 1 : -1));
}

// ---------- rendu ----------
function lotHTML({ o, p }) {
  const value = p.eur != null ? p.eur * o.qty : null;
  const gain = p.eur != null && o.cost != null ? (p.eur - o.cost) * o.qty : null;
  const base = o.cost != null ? o.cost * o.qty : null;
  const bought = o.cost != null ? `${o.qty} × acheté ${eur(o.cost)}` : `${plural(o.qty, 'exemplaire', 'exemplaires')} · prix d’achat non renseigné`;
  const label = [p.fr, bought, o.at ? `le ${dateFr(o.at)}` : '', value != null ? `valeur ${eur(value)}` : 'pas de vente récente',
    gain != null ? `évolution ${eurDelta(gain)}${base ? ` (${pct((gain / base) * 100)})` : ''}` : ''].filter(Boolean).join(', ');
  return html`<div class="row iv-lot" data-product="${p.id}"><a class="iv-lotlink" href="#/produit/${p.id}" aria-label="${label}"><span class="sq">${pimgHTML(p)}</span><span class="body"><span class="t">${p.fr}</span><span class="s"><span>${bought}</span></span>${
    o.at ? html`<span class="s mk-note"><span>le ${dayText(o.at)}</span></span>` : ''}</span><span class="end">${
    value != null ? html`<span class="price">${eur(value)}</span>` : html`<span class="mk-nosale">Pas de vente récente</span>`}${gain != null ? gainHTML(gain, null) : ''}</span></a><button type="button" class="ibtn iv-more" data-lot="${p.id}" aria-label="Actions : ${p.fr}">${icon('more')}</button></div>`;
}

// valeur des cartes de la collection (lien vers Collection) ; '' sans carte
function cardsRowHTML(c) {
  if (!c.total) return '';
  return html`<div class="group iv-cardsrow"><a class="row iv-prow" href="#/collection/cartes" aria-label="Cartes de ta collection : ${c.pending ? 'cotes en chargement' : eur(c.value)}, voir la collection"><span class="lead">${icon('collection')}</span><span class="body"><span class="t">Cartes de ta collection</span><span class="s"><span>${plural(c.total, 'carte', 'cartes')}${c.unpriced ? ` · ${num(c.unpriced)} sans cote` : ''}</span></span></span><span class="end"><span class="price iv-cards">${c.pending ? '…' : eur(c.value)}</span></span>${icon('chevron-right', { cls: 'chev' })}</a></div>`;
}

function perfHTML(P, cards) {
  const rows = [];
  const row = (ic, t, s, end, extra = '') => html`<div class="row iv-prow"${extra}><span class="lead">${icon(ic)}</span><span class="body"><span class="t">${t}</span>${s ? html`<span class="s"><span>${s}</span></span>` : ''}</span>${end ? html`<span class="end">${end}</span>` : ''}</div>`;
  if (!P.full) {
    rows.push(row('clock', 'Évolution annualisée', 'Ajoute le prix et la date d’achat de tes produits pour la calculer', html`<span class="muted">—</span>`));
  } else {
    rows.push(P.age >= 365
      ? row('clock', 'Évolution annualisée', `Taux annuel calculé sur tes dates d’achat (TRI), depuis le ${dateFr(P.oldest)}`, P.tri != null ? html`<span class="price">${pct(P.tri * 100)}</span><span class="iv-unit">par an</span>` : html`<span class="muted">—</span>`)
      : row('clock', 'Évolution annualisée', `Après un an de détention : ton plus ancien achat a ${plural(P.age, 'jour', 'jours')}`, html`<span class="muted">—</span>`));
    if (P.livret != null) {
      const d = P.value - P.livret;
      rows.push(row('wallet', 'Sur un Livret A', `Les mêmes sommes, aux mêmes dates : ton scellé vaut ${eurDelta(d).replace(/^[+−]/, '')} de ${d >= 0 ? 'plus' : 'moins'}${P.livretChecked ? '' : ` (taux anciens : ${UNVERIFIED})`}`,
        html`<span class="price">${eur(P.livret)}</span>`));
    } else if (Rerr || !R) {
      rows.push(row('wallet', 'Sur un Livret A', Rerr ? 'Taux indisponibles hors ligne' : 'Taux pas encore disponibles', html`<span class="muted">—</span>`));
    }
    if (P.constant != null) {
      const d = P.value - P.constant;
      rows.push(row('percent', 'En euros constants', `Ce que tu as payé, en euros de ${monthLabel(P.cpiMonth)} (inflation INSEE${P.cpiProv ? ', mois provisoire' : ''}) : ton scellé vaut ${eurDelta(d).replace(/^[+−]/, '')} de ${d >= 0 ? 'plus' : 'moins'}`,
        html`<span class="price">${eur(P.constant)}</span>`));
    }
    const rule = R ? feeRule(R, 'cardmarket') : null;
    if (rule) {
      const net = netResale(P.value, rule, 0);
      rows.push(row('receipt', 'Valeur nette après frais de revente', `Commission Cardmarket de ${num(rule.pct)} %${feeVerified(R, 'cardmarket') ? '' : ` (${UNVERIFIED})`}, envoi payé par l’acheteur`, html`<span class="price">${eur(net)}</span>`));
    }
  }
  const note = P.partial ? html`<p class="caption iv-pnote">${plural(P.partial, 'produit sans prix d’achat, date ou cote n’est pas compté', 'produits sans prix d’achat, date ou cote ne sont pas comptés')} dans ces calculs.</p>` : '';
  // cartes de la collection
  const cv = cardsRowHTML(cards);
  return html`<div class="sect">Performance</div><div class="group iv-perf">${rows}</div>${note}${cv}`;
}

function saleHTML(s) {
  const net = s.price - (s.fees || 0) - (s.ship || 0);
  const g = s.cost != null ? net - s.cost : null;
  const sub = [dateDay(s.at), PLATFORM_LABEL[s.platform] || 'Autre', s.qty > 1 ? `${num(s.qty)} exemplaires` : ''].filter(Boolean).join(' · ');
  // texte lu tel quel par les lecteurs d'écran : nom, date · plateforme, net reçu, évolution réalisée
  return html`<div class="row iv-sale" data-sale="${s.id}"><span class="lead">${icon(s.kind === 'card' ? 'card' : 'tag')}</span><span class="body"><span class="t">${s.name || 'Vente'}</span><span class="s"><span>${sub}</span></span></span><span class="end"><span class="price"><span class="sr">net reçu </span>${eur(net)}</span>${
    g != null ? html`<span class="mk-gain ${sign(g)}"><span class="sr">évolution réalisée </span>${eurDelta(g)}</span>` : html`<span class="iv-unit">coût inconnu</span>`}</span><button type="button" class="ibtn iv-more" data-sale-menu="${s.id}" aria-label="Actions : vente ${s.name || ''} du ${dateFr(s.at)}">${icon('more')}</button></div>`;
}

function salesHTML() {
  const all = col.salesAll();
  if (!all.length) return '';
  const years = salesByYear(all);
  const tot = years.reduce((a, Y) => ({ gain: a.gain + Y.gain, cost: a.cost + Y.cost }), { gain: 0, cost: 0 });
  let left = salesShown;
  const parts = [];
  for (const Y of years) {
    if (left <= 0) break;
    const list = Y.list.slice(0, left);
    left -= list.length;
    parts.push(html`<div class="iv-yhead"><b>${Y.y}</b><span>${plural(Y.n, 'vente', 'ventes')} · net reçu ${eur(Y.net)}${Y.priced ? html` · évolution réalisée ${gainHTML(Y.gain, Y.cost)}` : ''}</span></div><div class="group iv-sales">${list.map(saleHTML)}</div>`);
  }
  const more = all.length - salesShown;
  return html`<div class="sect">Ventes</div><p class="caption iv-stot">${tot.cost ? html`Évolution réalisée au total ${gainHTML(tot.gain, tot.cost)} · ` : ''}net reçu = prix − frais − envoi</p>${parts}${
    more > 0 ? html`<div class="btns"><button type="button" class="btn block" data-more-sales>Afficher plus (${num(more)})</button></div>` : ''}`;
}

function watchHTML(db) {
  const ids = col.watchList();
  if (!ids.length) return '';
  const rows = [];
  for (const id of [...ids].reverse()) {
    const p = db?.byId.get(Number(id));
    if (!p) continue;
    const w = col.watchGet(id) || {};
    const under = w.target != null && p.eur != null && p.eur <= w.target;
    const low = lows.get(p.id);
    const notes = [
      w.target != null ? html`<span>Objectif ${eur(w.target)}</span>` : '',
      under ? html`<span class="iv-under">${icon('check', { size: 12 })}cote sous ton objectif</span>` : '',
      low?.since ? html`<span>plus bas depuis le ${dayText(low.since)}</span>` : '',
      p.c7 != null && Math.abs(p.c7) >= 0.5 ? html`<span class="iv-c7">${deltaHTML(p.c7)}<span> en 7 jours</span></span>` : '',
    ].filter(Boolean);
    const label = [p.fr, p.eur != null ? eur(p.eur) : 'pas de vente récente', w.target != null ? `objectif ${eur(w.target)}` : '', under ? 'cote sous ton objectif' : '',
      low?.since ? `plus bas depuis le ${dateFr(low.since)}` : '', p.c7 != null ? `${pct(p.c7)} en 7 jours` : '', w.note ? `note : ${w.note}` : ''].filter(Boolean).join(', ');
    rows.push(html`<div class="row iv-lot iv-watch" data-product="${p.id}"><a class="iv-lotlink" href="#/produit/${p.id}" aria-label="${label}"><span class="sq">${pimgHTML(p)}</span><span class="body"><span class="t">${p.fr}</span>${
      notes.length ? html`<span class="s mk-note iv-wnotes">${notes}</span>` : ''}${
      w.note ? html`<span class="s iv-wnote"><span>${w.note}</span></span>` : ''}</span><span class="end">${
      p.eur != null ? html`<span class="price">${eur(p.eur)}</span>` : html`<span class="mk-nosale">Pas de vente récente</span>`}</span></a><button type="button" class="ibtn iv-more" data-watch="${p.id}" aria-label="Objectif et note : ${p.fr}">${icon('edit')}</button></div>`);
  }
  if (!rows.length) return '';
  return html`<div class="sect">Suivis</div><div class="group mk-list iv-watches">${rows}</div><p class="caption">Objectif comparé à la cote du jour. Les alertes par notification arriveront plus tard ; pour l’instant tout est ici.</p>`;
}

function legacyHTML() {
  const leftN = col.legacySealed().sealed.length;
  return leftN ? html`<div class="group mk-legacy"><button type="button" class="row" data-legacy><span class="lead">${icon('alert')}</span><span class="body"><span class="t">${plural(leftN, 'produit de l’ancienne version', 'produits de l’ancienne version')} à retrouver</span><span class="s"><span>Pas d’équivalent Cardmarket trouvé</span></span></span>${icon('chevron-right', { cls: 'chev' })}</button></div>` : '';
}

function render() {
  dirty = false;
  const db = sealed.loaded();
  const mine = col.sealedAll();
  const sales = col.salesAll();
  const legacy = legacyHTML();
  if (!mine.length && !sales.length && !col.watchList().length) {
    const cards = col.stats();
    setHTML(box, html`<div class="empty" data-content><span class="ic">${icon('wallet')}</span><b>Aucun produit scellé</b><p>Ouvre un produit du catalogue et touche « Ajouter à mon scellé » avec ton prix d’achat.</p><a class="btn primary" href="#/acheter/scelle">Parcourir le catalogue</a></div>${cardsRowHTML(cards)}${legacy}`);
    if (cards.pending && cards.total) whenIdle(() => col.ensurePrices().then(() => { if (visible) patchCards(); else dirty = true; }), { timeout: 3000 });
    return;
  }
  const rows = lotsOf(db);
  const lost = mine.length - rows.length;       // produits retirés du catalogue Cardmarket
  let value = 0, invested = 0, gain = 0, base = 0, unpriced = 0, nocost = 0, n = 0;
  for (const { o, p } of rows) {
    n += o.qty;
    if (p.eur != null) value += p.eur * o.qty; else unpriced++;
    if (o.cost != null) invested += o.cost * o.qty; else nocost++;
    if (p.eur != null && o.cost != null) { gain += (p.eur - o.cost) * o.qty; base += o.cost * o.qty; }
  }
  rows.sort((a, b) => (b.p.eur ?? 0) * b.o.qty - (a.p.eur ?? 0) * a.o.qty);
  const meta = [`Payé ${eur(invested)}`, plural(n, 'produit', 'produits'),
    unpriced ? `${num(unpriced)} sans cote` : '', nocost ? `${num(nocost)} sans prix d’achat` : '', lost ? `${num(lost)} introuvable${lost > 1 ? 's' : ''}` : ''].filter(Boolean).join(' · ');
  const today = todayLocal();
  const head = rows.length
    ? html`<div class="summary mk-sum mk-msum" data-content><span class="hero num" aria-label="Valeur ${eur(value)}">${eur(value)}</span>${base ? html`<span class="iv-evo"><span class="iv-evol">Évolution</span>${gainHTML(gain, base, true)}</span>` : ''}<span class="meta full">${meta}</span></div>`
    : html`<div class="summary mk-sum" data-content><span class="hero num">${eur(0)}</span><span class="meta full">Aucun produit scellé en ce moment</span></div>`;
  const P = perf(rows, today);
  const cards = col.stats();
  setHTML(box, html`${head}
${rows.length ? perfHTML(P, cards) : ''}
${rows.length ? html`<div class="sect">Mes produits</div><div class="group mk-list iv-lots">${rows.map(lotHTML)}</div>` : ''}
${salesHTML()}
${watchHTML(db)}
${legacy ? html`<div class="mk-gap"></div>${legacy}` : ''}
<p class="caption mk-credit">${[db?.priceDate ? `Cotes Cardmarket du ${dateFr(db.priceDate)}` : '', R?.updated ? `taux et indices tenus à jour le ${dateFr(R.updated)}` : ''].filter(Boolean).join(' · ')}</p>`);
  if (cards.pending && rows.length) whenIdle(() => col.ensurePrices().then(() => { if (visible) patchCards(); else dirty = true; }), { timeout: 3000 });
  loadLows(db);
}

function patchCards() {
  const c = col.stats();
  const el = box.querySelector('.iv-cards');
  if (el && !c.pending) { el.textContent = eur(c.value); el.closest('a')?.setAttribute('aria-label', `Cartes de ta collection : ${eur(c.value)}, voir la collection`); }
}

// « plus bas depuis le … » des produits suivis : historique lu au repos (au plus 30 produits)
function lowSince(pts) {
  if (!pts?.length) return null;
  const now = pts[pts.length - 1].v;
  let i = pts.length - 2;
  while (i >= 0 && pts[i].v >= now - 0.005) i--;
  const since = pts[i + 1].d;
  return daysBetween(since, pts[pts.length - 1].d) >= 14 ? since : null;
}
function loadLows(db) {
  const ids = col.watchList().map(id => db?.byId.get(Number(id))).filter(p => p?.eur != null).slice(-30);
  const key = ids.map(p => p.id).join(',');
  if (!ids.length || key === lowsKey) return;
  lowsKey = key;
  whenIdle(async () => {
    let changed = false;
    for (const p of ids) {
      if (lows.has(p.id)) continue;
      try { lows.set(p.id, { since: lowSince(await sealed.history(p)) }); changed = true; }
      catch { lowsKey = ''; break; }          // hors ligne : nouvel essai au prochain rendu
    }
    if (changed && visible) { const w = box.querySelector('.iv-watches'); if (w) render(); }
  }, { timeout: 4000 });
}

// relie le scellé et les produits suivis de l'ancienne version (table sealed-img.json), sans bloquer l'affichage ;
// ce qui n'a pas d'équivalent reste « à retrouver » (ligne ci-dessus)
function linkLegacy() {
  const old = col.legacySealed();
  if (linking || (!old.sealed.length && !old.watch.length)) return;
  linking = col.linkLegacySealed().catch(() => null).finally(() => { linking = null; });
}
// une collection v1 qui suit des produits sans en posséder n'a aucune raison d'ouvrir le portefeuille : le lien se fait
// au repos dès qu'Investir est chargé, puis après un import (événement 'reload')
if (typeof window !== 'undefined') {
  whenIdle(linkLegacy, { timeout: 4000 });
  col.on(evs => { if (evs.some(e => e.type === 'reload')) whenIdle(linkLegacy, { timeout: 4000 }); });
}

// catalogue et paramètres chargés si besoin (squelette pendant le chargement), puis rendu ; un seul chargement à la fois
async function refresh() {
  const need = col.sealedAll().length || col.watchList().length;
  if ((sealed.loaded() || !need) && (R || Rerr)) {
    render();
    // paramètres en échec au premier affichage (hors ligne) : nouvel essai discret, les lignes se complètent au retour
    if (Rerr) refs().then(r => { R = r; Rerr = false; if (visible) render(); else dirty = true; }, () => {});
    return;
  }
  if (loading) return loading;
  if (!sealed.loaded() && need) {
    setHTML(box, html`<div class="summary mk-sum" data-content aria-busy="true"><span class="hero"><span class="sk mk-sk-hero"></span></span><span class="meta"><span class="sk mk-sk-line"></span></span></div><div class="group">${Array.from({ length: 4 }, () => html`<span class="row sk-row"><span class="sk-a"></span><span class="body"><span class="sk-t"></span><span class="sk-s"></span></span></span>`)}</div>`);
  }
  loading = (async () => {
    // paramètres facultatifs : hors ligne, les lignes Livret A et inflation l'indiquent
    const rp = refs().then(r => { R = r; Rerr = false; }, () => { Rerr = true; });
    try { await Promise.all([need ? sealed.load() : null, ptileReady(), rp]); }
    catch (e) {
      dirty = true;                 // nouvel essai au prochain affichage
      if (!visible) return;
      setHTML(box, html`<div class="empty" data-content><span class="ic">${icon('wifi-off')}</span><b>Catalogue indisponible</b><p>${MESSAGES[e.kind] || 'Connexion impossible'}. La valeur de ton scellé s’affichera dès que la connexion reviendra.</p><button type="button" class="btn" data-again>Réessayer</button></div>`);
      return;
    }
    if (visible) render(); else dirty = true;
  })().finally(() => { loading = null; });
  return loading;
}

// ---------- feuilles ----------
function lotSheet(key) {
  const o = col.sealedGet(key);
  const p = sealed.get(key);
  if (!o || !p) return;
  const id = o.id;              // l'identifiant enregistré (nombre), pas celui du DOM (texte) : le type reste le même
  const today = todayLocal();
  const cost = o.cost == null ? '' : o.cost.toFixed(2).replace('.', ',');
  const s = openSheet({ title: 'Modifier le lot', body: html`<form class="form mk-oform" novalidate>
<p class="sl-what"><b>${p.fr}</b></p>
<div class="two"><label class="field">Quantité<input name="qty" type="number" inputmode="numeric" min="1" max="999" step="1" value="${o.qty}" required></label>
<label class="field">Prix d’achat à l’unité<input name="cost" type="text" inputmode="decimal" autocomplete="off" value="${cost}" placeholder="ex. 150,00"></label></div>
<label class="field">Acheté le<input name="at" type="date" value="${o.at || ''}" max="${today}"></label>
<p class="mk-fhint">Laisse le prix vide si tu ne le connais pas : le lot n’entre alors pas dans l’évolution.</p>
<p class="mk-ferr" role="alert" hidden></p>
<button type="submit" class="btn primary block">Enregistrer</button>
<button type="button" class="btn block danger" data-remove>Retirer de mon scellé</button>
</form>` });
  const form = s.el.querySelector('form');
  const err = form.querySelector('.mk-ferr');
  let done = false;             // une seule action par feuille (double appui pendant la fermeture)
  const fail = (msg, input) => { err.textContent = msg; err.hidden = false; input.setAttribute('aria-invalid', 'true'); input.focus(); };
  form.addEventListener('input', e => { e.target.removeAttribute?.('aria-invalid'); err.hidden = true; });
  form.addEventListener('submit', async e => {
    e.preventDefault();
    if (done) return;
    const F = form.elements;
    const qty = Number(F.qty.value);
    if (!Number.isInteger(qty) || qty < 1 || qty > 999) return fail('Indique une quantité entière entre 1 et 999.', F.qty);
    const c = parseEur(F.cost.value, null);
    if (Number.isNaN(c)) return fail('Indique un prix d’achat valide (ex. 150,00), ou laisse le champ vide.', F.cost);
    const at = F.at.value;
    if (at && (!/^\d{4}-\d{2}-\d{2}$/.test(at) || at > today)) return fail('Indique une date d’achat passée.', F.at);
    const prev = { ...o };
    done = true;
    col.sealedSet(id, { qty, cost: c, at: at || '' });
    await s.close();
    toast('Lot mis à jour', { action: 'Annuler', onAction: () => col.sealedSet(id, prev) });
  });
  form.querySelector('[data-remove]').addEventListener('click', async () => {
    if (done) return;
    const cur = col.sealedGet(id);
    if (!cur) { s.close(); return; }          // déjà retiré (autre onglet) : rien à annuler
    const prev = { ...cur };
    done = true;
    col.sealedSet(id, null);
    await s.close();
    toast('Retiré de ton scellé', { action: 'Annuler', onAction: () => col.sealedSet(id, prev) });
  });
}

function watchSheet(key) {
  const p = sealed.get(key);
  const w = col.watchGet(key);
  if (!p || !w) return;
  // l'identifiant tel qu'il est dans la liste des suivis (« Annuler » le remet tel quel), pas le texte du DOM
  const id = col.watchList().find(x => String(x) === String(key)) ?? p.id;
  const t = w.target == null ? '' : w.target.toFixed(2).replace('.', ',');
  const s = openSheet({ title: 'Objectif et note', body: html`<form class="form mk-oform" novalidate>
<p class="sl-what"><b>${p.fr}</b><span>${p.eur != null ? `Cote du jour ${eur(p.eur)}${p.low != null ? ` · dès ${eur(p.low)} · toutes langues` : ''}` : 'Pas de vente récente'}${w.since ? ` · suivi depuis le ${dateFr(w.since)}` : ''}</span></p>
<label class="field">Objectif de prix<input name="target" type="text" inputmode="decimal" autocomplete="off" value="${t}" placeholder="ex. 120,00" aria-describedby="iv-thint"></label>
<p class="mk-fhint" id="iv-thint">Cardex indique « cote sous ton objectif » quand la cote du jour passe dessous (la fiche du produit, quand l’offre la moins chère passe dessous). Laisse vide pour ne pas en avoir.</p>
<label class="field">Note<textarea name="note" maxlength="200" rows="3" placeholder="ex. pour compléter la série">${w.note}</textarea></label>
<p class="mk-ferr" role="alert" hidden></p>
<button type="submit" class="btn primary block">Enregistrer</button>
<button type="button" class="btn block danger" data-unwatch>Ne plus suivre</button>
</form>` });
  const form = s.el.querySelector('form');
  const err = form.querySelector('.mk-ferr');
  let done = false;             // une seule action par feuille (« Ne plus suivre » appuyé deux fois le rétablirait)
  form.addEventListener('input', e => { e.target.removeAttribute?.('aria-invalid'); err.hidden = true; });
  form.addEventListener('submit', async e => {
    e.preventDefault();
    if (done) return;
    const F = form.elements;
    const target = parseEur(F.target.value, null);
    if (Number.isNaN(target) || target === 0) { err.textContent = 'Indique un objectif valide (ex. 120,00), ou laisse le champ vide.'; err.hidden = false; F.target.setAttribute('aria-invalid', 'true'); F.target.focus(); return; }
    const prev = col.watchGet(id);
    try { col.watchSet(id, { target, note: F.note.value }); }
    catch { err.textContent = 'L’objectif n’a pas pu être enregistré.'; err.hidden = false; return; }
    done = true;
    await s.close();
    toast('Objectif enregistré', { action: 'Annuler', onAction: () => { try { col.watchSet(id, { target: prev.target, note: prev.note }); } catch (x) { console.error(x); } } });
  });
  form.querySelector('[data-unwatch]').addEventListener('click', async () => {
    if (done) return;
    const prev = col.watchGet(id);
    if (!prev) return;
    done = true;
    col.toggleWatch(id);
    await s.close();
    toast('Tu ne suis plus ce produit', { action: 'Annuler', onAction: () => { col.toggleWatch(id); try { col.watchSet(id, { target: prev.target, note: prev.note }); } catch (x) { console.error(x); } } });
  });
}

function sell(id) {
  const o = col.sealedGet(id), p = sealed.get(id);
  if (!o || !p) return;
  openSellSheet({ kind: 'sealed', ref: o.id, name: p.fr, maxQty: o.qty, unitCost: o.cost });
}

const api = {
  mount(el) {
    box = el;
    delegate(box, 'click', '[data-legacy]', () => infoSheet('Ancienne version', [
      'Ces produits venaient de l’ancien catalogue de Cardex (TCGplayer). Cardex n’a pas trouvé leur équivalent sur Cardmarket.',
      'Ajoute-les à nouveau depuis le catalogue avec ton prix d’achat. Ils restent dans tes sauvegardes tant que tu ne les remplaces pas.',
    ]));
    delegate(box, 'click', '[data-again]', () => refresh());
    delegate(box, 'click', '[data-lot]', (e, b) => {
      const id = b.dataset.lot;
      const p = sealed.get(id);
      menuSheet([
        { icon: 'tag', label: 'J’ai vendu', sub: 'Enregistrer une vente', onClick: () => sell(id) },
        { icon: 'edit', label: 'Modifier le lot', sub: 'Quantité, prix et date d’achat', onClick: () => lotSheet(id) },
        { icon: 'box', label: 'Voir la fiche', onClick: () => go(`#/produit/${id}`) },
      ], p?.fr || 'Produit');
    });
    delegate(box, 'click', '[data-watch]', (e, b) => watchSheet(b.dataset.watch));
    delegate(box, 'click', '[data-sale-menu]', (e, b) => {
      const id = b.dataset.saleMenu;
      const s = col.saleGet(id);
      if (!s) return;
      menuSheet([{ icon: 'trash', label: 'Supprimer cette vente', sub: 'Le scellé vendu n’est pas remis dans ton portefeuille', danger: true, onClick: () => {
        col.saleDel(id);
        toast('Vente supprimée', { action: 'Annuler', onAction: () => { try { col.saleAdd({ ...s, id: undefined }); } catch (x) { console.error(x); } } });
      } }], s.name || 'Vente');
    });
    delegate(box, 'click', '[data-more-sales]', () => { salesShown += SALES_PAGE; render(); });
  },
  async show() {
    visible = true;
    linkLegacy();
    await refresh();
  },
  resume() { visible = true; if (dirty) refresh(); },
  hide() { visible = false; },
  // scellé, ventes, suivis, import : même chemin que show() ; cotes des cartes arrivées : la ligne « Cartes »
  onChange(events, isVisible) {
    if (!events.some(e => ['sealed', 'reload', 'sales', 'watch', 'qty'].includes(e.type))) return;
    if (events.every(e => e.type === 'qty')) { if (isVisible) patchCards(); else dirty = true; return; }
    if (isVisible) refresh(); else dirty = true;
  },
  info: () => ({
    title: 'Portefeuille',
    body: [
      'Ajoute un produit depuis sa fiche avec ton prix d’achat à l’unité et sa date : Cardex calcule son évolution avec la cote Cardmarket du jour (tendance).',
      'Évolution : la valeur du jour moins ce que tu as payé, en euros et en pourcentage de ce que tu as payé.',
      'Évolution annualisée : le taux annuel qui, appliqué à chaque achat depuis sa date, donne la valeur du jour (TRI). Affichée après un an de détention, car sur quelques mois elle exagère tout.',
      'Livret A : ce que seraient devenues les mêmes sommes versées aux mêmes dates sur un Livret A (intérêts par quinzaine, ajoutés au capital chaque 31 décembre, taux officiels de chaque période).',
      'Euros constants : ce que tu as payé, corrigé de l’inflation jusqu’au dernier mois connu (indice des prix à la consommation de l’INSEE, base 100 en 2025).',
      'Valeur nette après frais de revente : la valeur moins la commission de Cardmarket pour un particulier ; l’envoi est en général payé par l’acheteur.',
      'Ventes : « J’ai vendu » sur un produit l’enregistre ici. Net reçu = prix − frais − envoi ; évolution réalisée = net reçu − ce que tu avais payé pour ces exemplaires.',
      'Suivis : les produits marqués d’une étoile, avec ton objectif de prix et ta note. « Cote sous ton objectif » : la cote du jour est au niveau de ton objectif ou dessous. « Dès X € » : l’offre la moins chère sur Cardmarket, toutes langues et tous états confondus.',
      `Sources : taux du Livret A de la Banque de France et de service-public.fr, indice des prix à la consommation de l’INSEE (base 2025)${R?.updated ? `, relevés le ${dateFr(R.updated)}` : ''}. Les taux qui n’ont pas pu être relus sur une source officielle sont marqués « ${UNVERIFIED} ».`,
      sealed.creditText(),
    ],
  }),
};
export default api;
