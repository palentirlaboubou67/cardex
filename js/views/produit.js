// Fiche d'un produit scellé (W-U) : photo, nom français et Cardmarket, cote (tendance) et « dès … » (toutes langues,
// tous états), courbe de notre historique avec plages 7 j · 30 j · 3 mois · 1 an · Tout et lecture au doigt, dernière
// variation (ou « prix inchangé depuis … »), premier prix et plus haut, prix par booster (lien vers l'outil), date de
// sortie quand le produit est à venir (calendrier des sorties), Mon scellé (quantité, prix d'achat, « J'ai vendu »),
// Suivi (objectif de prix et note), « Où acheter » (Cardmarket et boutiques : liens seulement, aucun site lu).
// Produit absent du catalogue mais annoncé dans le calendrier : fiche courte (date, liens, suivi).
import { setBar, updateAction } from '../core/appbar.js';
import { html, setHTML, delegate } from '../core/dom.js';
import { eur, eurDelta, pct, dateDay, toDate, plural, nbsp } from '../core/format.js';
import { icon } from '../core/icons.js';
import { param, setParams, setHref } from '../core/router.js';
import { openSheet, infoSheet } from '../core/sheet.js';
import { toast } from '../core/toast.js';
import { MESSAGES } from '../core/net.js';
import { lineChart, deltaHTML } from '../components/chart.js';
import * as wtb from '../components/wheretobuy.js';
import * as col from '../state/collection.js';
import * as sealed from '../data/sealed.js';
import { pimgHTML, pictoHTML, ready as ptileReady, blocOf, inCatalog, stillText, relText, dayText } from './ptile.js';
import { soonOf, calendar } from './acheter/scelle.js';

const RANGES = ['7j', '30j', '3m', '1a', 'tout'];
const RKEY = { '7j': 'c7', '30j': 'c30', '3m': 'c90', '1a': 'c365', tout: null };
const RDAYS = { '7j': 7, '30j': 30, '3m': 92, '1a': 366, tout: Infinity };   // mêmes plages que chart.js
const DAY = 86400000;
let el = null, p = null, pts = null, chart = null, range = 'tout', sig = null, histFail = false;
let soon = null;          // { label, entry } si le produit n'est pas encore sorti
let ghost = null;         // fiche courte d'un produit du calendrier absent du catalogue : { id, entry }

const monthYear = d => toDate(d).toLocaleDateString('fr-FR', { month: 'short', year: 'numeric' });
const x2 = v => nbsp(v.toLocaleString('fr-FR', { maximumFractionDigits: 2 }));
const sign = v => (v > 0.004 ? 'up' : v < -0.004 ? 'down' : 'flat');
const cents = v => (v == null ? '' : x2(Math.round(v * 100) / 100).replace(/\s/g, ''));
const fix2 = v => (v == null ? '' : v.toFixed(2).replace('.', ','));        // champ d'objectif : « 12,50 »
// « 12,50 », « 12.5 », « 12,50 € », « 1 200 » → nombre ; vide → null ; illisible → NaN
export const parseEuros = s => {
  const t = String(s ?? '').replace(/[\s  €]/g, '').replace(',', '.');
  if (!t) return null;
  return /^\d+(\.\d{1,2})?$/.test(t) ? Number(t) : NaN;
};
const curId = () => (p ? p.id : ghost ? ghost.id : null);
// main.js peut refaire la même adresse sans rappeler la vue (signal de son show() annulé, fiche toujours affichée) :
// la fiche visible garde la main sur sa barre ; une fiche quittée, jamais (même règle que la fiche carte)
const barOpt = () => ({ signal: sig?.aborted && el && !el.hidden ? undefined : sig });

// requête des boutiques : « Pokémon Coffret Dresseur d'Élite Règne Delta » (sans tiret ni parenthèses)
export function shopQuery(prod) {
  const { type, name } = sealed.split(prod);
  const q = `${type} ${name}`.replace(/[–—()[\]]/g, ' ').replace(/\s+/g, ' ').trim();
  return /pok[ée]mon/i.test(q) ? q : `Pokémon ${q}`;
}

// ---------- barre d'app ----------
const starAction = () => {
  const id = curId();
  const on = id != null && col.watching(id);
  return { icon: on ? 'star-fill' : 'star', label: on ? 'Ne plus suivre ce produit' : 'Suivre ce produit', pressed: on, onClick: toggleWatch };
};
const infoItem = { icon: 'info', label: 'À propos de cette fiche', onClick: () => pageInfo() };
function bar() {
  const { type } = sealed.split(p);
  setBar({
    title: type, subtitle: [p.set, sealed.isJa(p) ? 'Japonais' : ''].filter(Boolean).join(' · '), back: true, signal: sig,
    actions: [starAction()],
    menu: [{ icon: 'external', label: 'Voir sur Cardmarket', onClick: () => window.open(sealed.cmUrl(p), '_blank', 'noopener,noreferrer') }, infoItem],
  });
}
function toggleWatch() {
  const id = curId();
  if (id == null) return;
  const on = col.toggleWatch(id);
  updateAction(0, starAction(), barOpt());
  toast(on ? 'Produit suivi' : 'Tu ne suis plus ce produit', on ? { action: 'Objectif', onAction: () => { if (curId() === id) followSheet(); } } : {});
}

function pageInfo() {
  infoSheet('Fiche produit', [
    'La cote est la tendance Cardmarket du produit ; son évolution vient de l’historique que Cardex enregistre chaque jour. « Dès X € » est l’offre la moins chère du moment sur Cardmarket, toutes langues et tous états confondus : un produit en langue étrangère ou abîmé peut être moins cher.',
    'Prix par booster : la cote divisée par le nombre de boosters du produit, quand il est connu.',
    'Suivi : un objectif de prix et une note, gardés sur cet appareil. La fiche indique quand l’offre la moins chère de Cardmarket (toutes langues, tous états) passe sous ton objectif ; ton portefeuille, quand la cote passe dessous.',
    'Où acheter : des liens de recherche vers Cardmarket et des boutiques. Cardex ne lit pas ces sites et ne touche aucune commission : vérifie le prix et le stock sur le site.',
    sealed.creditText(),
  ]);
}
function shopsInfo() {
  infoSheet('Où acheter', [
    'Chaque lien ouvre la recherche du produit sur le site, dans un nouvel onglet. Cardex ne lit pas ces sites : il ne connaît ni leur prix ni leur stock. Vérifie le prix et le stock sur le site.',
    'Liens directs, sans affiliation : Cardex ne touche aucune commission.',
    'Sur Cardmarket, « dès X € » est l’offre la moins chère, toutes langues et tous états confondus. Le prix affiché par une boutique est un prix constaté, à la date où tu le vois.',
  ]);
}

// ---------- contenu ----------
function kvHTML() {
  const cell = (k, label) => {
    const still = sealed.stillSince(p, sealed.DAYS[k]);
    return html`<div><small>${label}</small>${p.eur != null && still ? html`<b class="mk-flat">inchangé</b>` : p[k] != null ? deltaHTML(p[k]) : html`<b>—</b>`}</div>`;
  };
  return html`<div class="kv mk-pkv">${cell('c7', '7 jours')}${cell('c30', '30 jours')}${cell('c90', '3 mois')}${cell('c365', '1 an')}</div>`;
}

function ownHTML() {
  const o = col.sealedGet(p.id);
  if (!o) {
    return html`<button type="button" class="row mk-addown" data-own><span class="lead">${icon('plus')}</span><span class="body"><span class="t">Ajouter à mon scellé</span><span class="s"><span>Quantité et prix d’achat</span></span></span></button>`;
  }
  const value = p.eur != null ? p.eur * o.qty : null;
  const gain = p.eur != null && o.cost != null ? (p.eur - o.cost) * o.qty : null;
  const t = o.cost != null ? `${o.qty} × acheté ${eur(o.cost)}` : `${plural(o.qty, 'exemplaire', 'exemplaires')} · prix d’achat non renseigné`;
  const s = [value != null ? `Valeur ${eur(value)}` : 'Pas de vente récente', o.at ? `depuis le ${dayText(o.at)}` : ''].filter(Boolean).join(' · ');
  const y = gain != null && o.cost ? pct(((p.eur - o.cost) / o.cost) * 100) : '';
  return html`<button type="button" class="row" data-own aria-label="Modifier mon scellé : ${t}, ${s}${gain != null ? `, évolution ${eurDelta(gain)}` : ''}${y ? ` (${y})` : ''}"><span class="lead">${icon('box')}</span><span class="body"><span class="t">${t}</span><span class="s"><span>${s}</span></span></span><span class="end">${
    gain != null ? html`<span class="mk-gain ${sign(gain)}">${eurDelta(gain)}</span>${y ? html`<span class="mk-gain-p">${y}</span>` : ''}` : ''}</span>${icon('chevron-right', { cls: 'chev' })}</button>
<button type="button" class="row ach-sell" data-sell><span class="lead">${icon('receipt')}</span><span class="body"><span class="t">J’ai vendu</span><span class="s"><span>Enregistre la vente dans ton journal</span></span></span>${icon('chevron-right', { cls: 'chev' })}</button>`;
}

// suivi : objectif de prix et note (STATE watchGet / watchSet)
function followHTML() {
  const id = curId();
  const w = id != null ? col.watchGet(id) : null;
  if (!w) {
    return html`<button type="button" class="row ach-follow" data-follow><span class="lead">${icon('star')}</span><span class="body"><span class="t">Suivre ce produit</span><span class="s"><span>Objectif de prix et note</span></span></span>${icon('chevron-right', { cls: 'chev' })}</button>`;
  }
  const low = p?.low ?? null;
  const under = w.target != null && low != null && low <= w.target;
  const t = w.target != null ? `Objectif ${eur(w.target)}` : 'Suivi, sans objectif de prix';
  const s = w.since ? `Suivi depuis le ${dayText(w.since)}` : 'Suivi';
  const label = [t, s, under ? `en vente sous ton objectif, dès ${eur(low)}, toutes langues, tous états` : '', w.note ? `note : ${w.note}` : ''].filter(Boolean).join(', ');
  return html`<button type="button" class="row ach-follow on" data-follow aria-label="Modifier le suivi : ${label}"><span class="lead">${icon('star-fill')}</span><span class="body"><span class="t">${t}</span><span class="s"><span>${s}</span></span>${
    under ? html`<span class="s ach-underl"><span><b class="ach-under">En vente sous ton objectif</b> · dès ${eur(low)} · toutes langues</span></span>` : ''}${
    w.note ? html`<span class="s ach-note"><span>${w.note}</span></span>` : ''}</span>${icon('chevron-right', { cls: 'chev' })}</button>`;
}

function boosterHTML() {
  const nb = sealed.boosters(p);
  if (!(nb > 1) || p.eur == null) return '';
  // l'outil ne liste que les produits internationaux d'une série du catalogue : sans elle, pas de lien (il ouvrirait
  // une autre série)
  if (p.l !== 'int' || !inCatalog(p.sid)) {
    return html`<div class="group ach-pb"><div class="row"><span class="lead">${icon('calculator')}</span><span class="body"><span class="t">${eur(p.eur / nb)} par booster</span><span class="s"><span>Cote ÷ ${nb} boosters</span></span></span></div></div>`;
  }
  const href = `#/outil/booster?serie=${encodeURIComponent(p.sid)}`;
  return html`<div class="group ach-pb"><a class="row" href="${href}" aria-label="${`${eur(p.eur / nb)} par booster : cote divisée par ${nb} boosters. Comparer avec les produits de la série`}"><span class="lead">${icon('calculator')}</span><span class="body"><span class="t">${eur(p.eur / nb)} par booster</span><span class="s"><span>Cote ÷ ${nb} boosters · comparer la série</span></span></span>${icon('chevron-right', { cls: 'chev' })}</a></div>`;
}

function soonHTML() {
  if (!soon) return '';
  const e = soon.entry;
  const extra = [e?.status === 'precommande' ? 'en précommande' : '', e && e.confidence && e.confidence !== 'officiel' ? 'date non officielle' : ''].filter(Boolean).join(' · ');
  return html`<p class="ach-soonline"><span class="ach-badge">À venir</span><span>${soon.label}${extra ? ` · ${extra}` : ''}</span></p>`;
}

function whereHTML(prod) {
  return html`<div class="sect"><span class="grow">Où acheter</span><button type="button" class="ibtn" data-shops-info aria-label="À propos des liens d’achat">${icon('info')}</button></div><div class="ach-wtb">${
    wtb.buyLinksHTML({ kind: 'sealed', query: shopQuery(prod), cardmarket: sealed.cmUrl(prod) })}</div>`;
}

function render() {
  const bloc = blocOf(p.sid);
  const meta = [bloc || (p.set && !p.fr.includes(p.set) ? p.set : ''), soon ? '' : relText(p), sealed.isJa(p) ? 'produit japonais' : ''].filter(Boolean).join(' · ');
  const m = sealed.mult(p);
  const stats = [p.first ? `Premier prix ${eur(p.first)}${p.since ? ` (${monthYear(p.since)})` : ''}` : '', m ? `×${x2(m)}` : '', p.max ? `Plus haut ${eur(p.max)}` : ''].filter(Boolean).join(' · ');
  const links = [];
  if (soon?.entry?.id) links.push(html`<a class="row" href="#/sortie/${encodeURIComponent(soon.entry.id)}"><span class="lead">${icon('calendar')}</span><span class="body"><span class="t">Voir la sortie</span><span class="s"><span>${soon.label}</span></span></span>${icon('chevron-right', { cls: 'chev' })}</a>`);
  if (inCatalog(p.sid)) links.push(html`<a class="row" href="${setHref(p.sid)}"><span class="lead">${icon('series')}</span><span class="body"><span class="t">Voir la série</span><span class="s"><span>${p.set}</span></span></span>${icon('chevron-right', { cls: 'chev' })}</a>`);
  setHTML(el, html`<div class="mk-pgrid">
<div class="mk-pside"><div class="mk-pimg${p.img ? '' : ' nophoto'}">${pimgHTML(p, { big: true, eager: true })}</div></div>
<div class="mk-pmain">
<div class="mk-phead" data-content><h2 class="mk-ptitle">${p.fr}</h2>${meta ? html`<p class="mk-pmeta">${meta[0].toUpperCase() + meta.slice(1)}</p>` : ''}${p.n ? html`<p class="mk-pcm">Nom Cardmarket : ${p.n}</p>` : ''}${soonHTML()}</div>
<div class="mk-pprice"><div class="mk-pline">${p.eur != null ? html`<span class="price big">${eur(p.eur)}</span>` : html`<span class="price big mk-nosale">Pas de vente récente</span>`}<span class="mk-pdelta"></span></div>
${p.low != null ? html`<p class="mk-plow">En vente dès ${eur(p.low)} · toutes langues, tous états</p>` : ''}<p class="mk-pmove"></p></div>
<div class="mk-chart" aria-busy="true"><div class="chart-empty">Chargement de l’historique…</div></div>
${stats ? html`<p class="mk-pstats">${stats}</p>` : ''}
${kvHTML()}
${boosterHTML()}
<div class="sect">Mon scellé</div>
<div class="group mk-own">${ownHTML()}</div>
<div class="sect">Suivi</div>
<div class="group ach-fol">${followHTML()}</div>
${whereHTML(p)}
${links.length ? html`<div class="sect">Liens</div><div class="group">${links}</div>` : ''}
<p class="caption mk-credit">${sealed.creditText()}${p.img ? ` ${sealed.PHOTO_CREDIT}` : ''}</p>
</div></div>`);
  headline();
}

// produit annoncé dans le calendrier, pas encore dans le catalogue Cardmarket de Cardex
function ghostRender() {
  const e = ghost.entry;
  const name = e?.name?.fr || e?.name?.en || `Produit ${ghost.id}`;
  const prod = { fr: name, n: e?.name?.en || '', k: sealed.KIND[e?.type] ? e.type : 'case' };
  // premier prix vu chez les vendeurs Cardmarket (calendrier, CAL) : « dès », toutes langues et tous états
  const low = typeof e?.cm?.low === 'number' && e.cm.low > 0 ? e.cm.low : null;
  setHTML(el, html`<div class="mk-pgrid">
<div class="mk-pside"><div class="mk-pimg nophoto">${pictoHTML(prod.k)}</div></div>
<div class="mk-pmain">
<div class="mk-phead" data-content><h2 class="mk-ptitle">${name}</h2><p class="mk-pmeta">Pas encore dans le catalogue Cardmarket de Cardex</p>${soonHTML()}</div>
${low != null ? html`<div class="mk-pprice"><p class="mk-plow">En précommande dès ${eur(low)} · toutes langues, tous états${e.cm?.d ? ` (vendeurs Cardmarket, ${dayText(e.cm.d)})` : ' (vendeurs Cardmarket)'}</p></div>` : ''}
<div class="sect">Suivi</div>
<div class="group ach-fol">${followHTML()}</div>
${whereHTML(prod)}
${e?.id ? html`<div class="sect">Liens</div><div class="group"><a class="row" href="#/sortie/${encodeURIComponent(e.id)}"><span class="lead">${icon('calendar')}</span><span class="body"><span class="t">Voir la sortie</span><span class="s"><span>${soon?.label || ''}</span></span></span>${icon('chevron-right', { cls: 'chev' })}</a></div>` : ''}
</div></div>`);
}

// variation de la plage choisie (ou « prix inchangé depuis … ») et dernier mouvement de la cote
function headline() {
  const dEl = el.querySelector('.mk-pdelta'), mEl = el.querySelector('.mk-pmove');
  if (!dEl || !mEl) return;
  const lm = pts?.length ? sealed.lastMove(pts) : null;
  const last = pts?.length ? pts[pts.length - 1] : null;
  const days = RDAYS[range];
  const start = last ? (days === Infinity ? pts[0].d : new Date(toDate(last.d).getTime() - days * DAY).toISOString().slice(0, 10)) : null;
  const key = RKEY[range];
  let d = '';
  if (p.eur != null) {
    const frozenSince = lm ? (lm.since || (lm.date && start && lm.date <= start ? lm.date : null)) : sealed.stillSince(p, days === Infinity ? 0 : days);
    if (frozenSince && (lm || days !== Infinity)) d = html`<span class="mk-still">${stillText(frozenSince)}</span>`;
    else if (key && p[key] != null) d = deltaHTML(p[key], { per: sealed.PER[key] });
    else if (pts?.length > 1) {
      const vis = pts.filter(x => x.d >= start);
      const from = vis.length > 1 ? vis[0] : null;
      if (from) d = deltaHTML(((last.v - from.v) / from.v) * 100, { per: range === 'tout' ? `depuis ${monthYear(from.d)}` : `depuis le ${dateDay(from.d)}` });
    }
  }
  setHTML(dEl, html`${d}`);
  let move = '';
  if (p.eur == null && last) move = `Dernière cote connue ${eur(last.v)}, le ${dayText(last.d)}`;
  else if (lm?.date) move = html`Dernière variation le ${dayText(lm.date)} : ${deltaHTML(lm.pct)} <span class="muted">(avant ${eur(lm.prev)})</span>`;
  else if (!lm && p.chg && p.eur != null && sealed.stillSince(p, 1)) move = stillText(p.chg);
  setHTML(mEl, html`${move}`);
  mEl.hidden = !move;
}

async function loadHistory(my) {
  const box = el.querySelector('.mk-chart');
  histFail = false;
  let err = null;
  try { pts = await sealed.history(my); }
  catch (e) { pts = null; histFail = true; err = e; }
  // fiche quittée entre-temps : la courbe se dessine quand même (vue gardée en cache, Retour la retrouve)
  if (p !== my || !box.isConnected) return;
  box.removeAttribute('aria-busy');
  if (histFail) {
    setHTML(box, html`<div class="errrow">${icon('wifi-off')}<span class="grow">Historique indisponible · ${MESSAGES[err?.kind] || MESSAGES.network}</span><button type="button" class="btn text" data-hist>Réessayer</button></div>`);
    return;
  }
  if (!pts.length) { setHTML(box, html`<div class="chart-empty">Pas encore d’historique pour ce produit</div>`); headline(); return; }
  chart?.destroy();
  chart = lineChart(box, pts, {
    ranges: RANGES, range, format: eur, label: `Cote de ${p.fr}`,
    onRange: k => { range = k; setParams({ periode: k === 'tout' ? null : k }); headline(); },
  });
  if (pts.length < 2) box.insertAdjacentHTML('beforeend', '<p class="chart-empty mk-onept">Un seul relevé pour l’instant : la courbe se dessine au fil des jours.</p>');
  headline();
}

// ---------- Mon scellé : feuille quantité / prix d'achat ----------
function ownSheet() {
  const prod = p, id = p.id;      // la fiche peut changer avant « Annuler » : on agit toujours sur ce produit
  const o = col.sealedGet(id);
  const today = new Date().toLocaleDateString('sv');
  // nouveau produit : prix d'achat vide (jamais la cote du jour à la place : l'évolution serait fausse) ;
  // la cote est rappelée dessous, avec un bouton pour la reprendre si c'est vraiment le prix payé
  const cost = o ? cents(o.cost) : '';
  const body = html`<form class="form mk-oform" novalidate>
<div class="two"><label class="field">Quantité<input name="qty" type="number" inputmode="numeric" min="1" max="999" step="1" value="${o?.qty || 1}" required></label>
<label class="field">Prix d’achat à l’unité<input name="cost" type="text" inputmode="decimal" autocomplete="off" value="${cost}" placeholder="ex. 150,00" aria-describedby="mk-fhint"></label></div>
<label class="field">Acheté le<input name="at" type="date" value="${o?.at || today}" max="${today}"></label>
<div class="mk-fhintrow"><p class="mk-fhint" id="mk-fhint">${prod.eur != null ? `Cote du jour ${eur(prod.eur)}${prod.low != null ? ` · dès ${eur(prod.low)}, toutes langues` : ''}` : 'Pas de vente récente'}. Laisse le prix vide si tu ne le connais pas.</p>${
  prod.eur != null ? html`<button type="button" class="btn text sm mk-usecote" data-cote="${cents(prod.eur)}">Utiliser la cote</button>` : ''}</div>
<p class="mk-ferr" role="alert" hidden></p>
<button type="submit" class="btn primary block">${o ? 'Enregistrer' : 'Ajouter à mon scellé'}</button>
${o ? html`<button type="button" class="btn block danger" data-remove>Retirer de mon scellé</button>` : ''}
</form>`;
  const s = openSheet({ title: o ? 'Mon scellé' : 'Ajouter à mon scellé', body });
  const form = s.el.querySelector('form');
  const err = form.querySelector('.mk-ferr');
  let done = false;                                     // une seule action par feuille (double appui pendant la fermeture)
  const fail = (msg, input) => { err.textContent = msg; err.hidden = false; input?.focus(); input?.setAttribute('aria-invalid', 'true'); };
  form.querySelector('.mk-usecote')?.addEventListener('click', e => {
    const c = form.elements.cost;
    c.value = e.currentTarget.dataset.cote;
    c.removeAttribute('aria-invalid');
    c.focus();
  });
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const q = form.elements.qty, c = form.elements.cost, a = form.elements.at;
    for (const i of [q, c, a]) i.removeAttribute('aria-invalid');
    const qty = Number(q.value);
    if (!Number.isInteger(qty) || qty < 1 || qty > 999) return fail('Indique une quantité entière entre 1 et 999.', q);
    const raw = c.value.replace(/[\s €]/g, '').replace(',', '.');
    const costV = raw === '' ? null : Number(raw);
    if (costV != null && !(Number.isFinite(costV) && costV >= 0 && costV < 1e7)) return fail('Indique un prix d’achat valide (ex. 150,00), ou laisse le champ vide.', c);
    const at = /^\d{4}-\d{2}-\d{2}$/.test(a.value) && a.value <= today ? a.value : (o?.at || today);
    if (done) return;
    done = true;
    const prev = o ? { ...o } : null;
    col.sealedSet(id, { qty, cost: costV, at });
    await s.close();
    toast(prev ? 'Mon scellé mis à jour' : 'Ajouté à ton scellé', prev ? {} : { action: 'Annuler', onAction: () => col.sealedSet(id, null) });
  });
  form.querySelector('[data-remove]')?.addEventListener('click', async () => {
    if (done) return;
    done = true;
    const lot = col.sealedGet(id);
    if (!lot) { await s.close(); return; }
    const prev = { ...lot };
    col.sealedSet(id, null);
    await s.close();
    toast('Retiré de ton scellé', { action: 'Annuler', onAction: () => col.sealedSet(id, prev) });
  });
  return prod;
}

// ---------- Suivi : feuille objectif de prix et note ----------
function followSheet() {
  const id = curId();
  if (id == null) return null;
  const prod = p;
  const w = col.watchGet(id);
  const hint = prod?.low != null ? `En vente dès ${eur(prod.low)} · toutes langues, tous états${prod.eur != null ? ` · cote ${eur(prod.eur)}` : ''}.`
    : prod?.eur != null ? `Cote ${eur(prod.eur)}.` : 'Pas encore de prix connu.';
  const body = html`<form class="form ach-fform" novalidate>
<label class="field">Objectif de prix (€)<input name="target" type="text" inputmode="decimal" autocomplete="off" value="${fix2(w?.target ?? null)}" placeholder="ex. 150,00" aria-describedby="ach-fhint"></label>
<p class="ach-fhint" id="ach-fhint">${hint} Facultatif : la fiche indique quand une offre passe sous ton objectif, ton portefeuille quand la cote passe dessous.</p>
<label class="field">Note<input name="note" type="text" maxlength="200" autocomplete="off" value="${w?.note || ''}" placeholder="ex. pour compléter la série"></label>
<p class="ach-ferr" role="alert" hidden></p>
<button type="submit" class="btn primary block">${w ? 'Enregistrer' : 'Suivre ce produit'}</button>
${w ? html`<button type="button" class="btn block danger" data-unfollow>Ne plus suivre</button>` : ''}
</form>`;
  const s = openSheet({ title: w ? 'Suivi' : 'Suivre ce produit', body });
  const form = s.el.querySelector('form');
  const err = form.querySelector('.ach-ferr');
  let done = false;                                     // une seule action par feuille (double appui pendant la fermeture)
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const t = form.elements.target, n = form.elements.note;
    t.removeAttribute('aria-invalid');
    const target = parseEuros(t.value);
    if (target !== null && !(target > 0 && target < 1e7)) {
      err.textContent = 'Indique un objectif en euros (ex. 150,00), ou laisse le champ vide.';
      err.hidden = false;
      t.setAttribute('aria-invalid', 'true');
      t.focus();
      return;
    }
    if (done) return;
    done = true;
    const was = !!w;
    try { col.watchSet(id, { target, note: n.value }); }
    catch { done = false; err.textContent = 'Enregistrement impossible.'; err.hidden = false; return; }
    await s.close();
    toast(was ? 'Suivi mis à jour' : 'Produit suivi');
  });
  form.querySelector('[data-unfollow]')?.addEventListener('click', async () => {
    if (done) return;
    done = true;
    const prev = col.watchGet(id);
    if (!prev) { await s.close(); return; }
    col.toggleWatch(id);
    await s.close();
    toast('Tu ne suis plus ce produit', { action: 'Annuler', onAction: () => { try { col.watchSet(id, { target: prev?.target ?? null, note: prev?.note || '' }); } catch { /* rien */ } } });
  });
  return s;
}

// ---------- « J'ai vendu » (INV, js/features/sell.js) ----------
async function sell() {
  const prod = p;
  const o = prod && col.sealedGet(prod.id);
  if (!o) return;
  let m = null;
  try { m = await import('../features/sell.js'); } catch { m = null; }
  if (!m?.openSellSheet) { toast('Vente indisponible pour l’instant'); return; }
  try { await m.openSellSheet({ kind: 'sealed', ref: prod.id, name: prod.fr, maxQty: o.qty, unitCost: o.cost ?? null }); }
  catch (e) { console.error(e); toast('Vente impossible pour l’instant'); }
}

function stateHTML(kind, e) {
  if (kind === 'missing') {
    return html`<div class="empty" data-content><span class="ic">${icon('box')}</span><b>Produit introuvable</b><p>Ce produit n’est plus dans le catalogue Cardmarket de Cardex.</p><a class="btn" href="#/acheter/scelle">Voir le catalogue</a></div>`;
  }
  const off = e?.kind === 'offline' || navigator.onLine === false;
  return html`<div class="empty" data-content><span class="ic">${icon(off ? 'wifi-off' : 'alert')}</span><b>Fiche indisponible</b><p>${MESSAGES[e?.kind] || 'Connexion impossible'}. Le catalogue du scellé s’affichera dès que la connexion reviendra.</p><button type="button" class="btn" data-again>Réessayer</button></div>`;
}

// boutiques ou calendrier arrivés après le premier rendu : date de sortie (fiche refaite) ou « Où acheter » refaits
function lateExtras(my) {
  if (p !== my || !el.isConnected) return;
  const s = soonOf(p);
  if (s?.label !== soon?.label || s?.entry?.id !== soon?.entry?.id) {
    soon = s;
    render();
    loadHistory(p);
    return;
  }
  const w = el.querySelector('.ach-wtb');
  if (w) setHTML(w, wtb.buyLinksHTML({ kind: 'sealed', query: shopQuery(p), cardmarket: sealed.cmUrl(p) }));
}

function patchMine() {
  updateAction(0, starAction(), barOpt());
  const own = el.querySelector('.mk-own');
  if (own && p) setHTML(own, ownHTML());
  const fol = el.querySelector('.ach-fol');
  if (fol) setHTML(fol, followHTML());
}

let lastR = null;
const api = {
  mount(section) {
    el = section;
    el.classList.add('mk-prod');
    delegate(el, 'click', '[data-own]', () => { if (p) ownSheet(); });
    delegate(el, 'click', '[data-sell]', () => sell());
    delegate(el, 'click', '[data-follow]', () => followSheet());
    delegate(el, 'click', '[data-shops-info]', () => shopsInfo());
    delegate(el, 'click', '[data-hist]', () => { if (p) { setHTML(el.querySelector('.mk-chart'), html`<div class="chart-empty">Chargement de l’historique…</div>`); loadHistory(p); } });
    delegate(el, 'click', '[data-again]', () => { if (lastR) api.show(lastR); });
  },

  async show(r) {
    lastR = r;
    sig = r.signal;
    const id = Number(param(r));
    const per = r.q.get('periode');
    range = RANGES.includes(per) ? per : 'tout';
    const known = sealed.get(id);
    setBar({ title: known ? sealed.split(known).type : 'Produit', back: true, signal: sig, actions: [{ icon: 'star', label: 'Suivre ce produit', pressed: false, disabled: true, onClick: () => {} }] });
    if (!known) setHTML(el, html`<div class="mk-pgrid" aria-busy="true"><div class="mk-pside"><div class="mk-pimg sk"></div></div><div class="mk-pmain" data-content><span class="sk mk-sk-title"></span><span class="sk mk-sk-line"></span><span class="sk mk-sk-hero"></span></div></div>`);
    // liens des boutiques et calendrier : facultatifs (absents ou hors ligne, la fiche s'affiche sans) ; attendus au
    // plus 800 ms (réseau faible : la fiche ne les attend pas, lateExtras les ajoute à leur arrivée)
    const extras = Promise.all([wtb.load().catch(() => null), calendar()]);
    let extrasIn = false;
    extras.then(() => { extrasIn = true; });
    try { await Promise.all([sealed.load(), ptileReady(), Promise.race([extras, new Promise(res => setTimeout(res, 800))])]); }
    catch (e) {
      if (sig.aborted) return;
      p = null; ghost = null;
      setHTML(el, stateHTML('error', e));
      return;
    }
    if (sig.aborted) return;
    const next = sealed.get(id);
    chart?.destroy();
    chart = null;
    pts = null;
    if (!next) {
      // absent du catalogue : seul le calendrier peut le montrer (fiche courte), il est attendu
      const [, cal] = await extras;
      if (sig.aborted) return;
      p = null;
      let e = null;
      try { e = cal?.byCardmarket?.(id) || null; } catch { e = null; }
      ghost = e ? { id, entry: e } : null;
      soon = e ? soonOf({ id, rel: null }, cal) : null;
      if (ghost) {
        setBar({ title: sealed.KIND[e.type] || 'Produit', subtitle: 'À venir', back: true, signal: sig, actions: [starAction()], menu: [infoItem] });
        ghostRender();
      } else {
        setBar({ title: 'Produit', back: true, signal: sig });
        setHTML(el, stateHTML('missing'));
      }
      return;
    }
    ghost = null;
    p = next;
    soon = soonOf(p);
    bar();
    render();
    loadHistory(p);       // la courbe arrive ensuite (place réservée : rien ne bouge)
    if (!extrasIn) extras.then(() => lateExtras(next));
  },

  // retour sur la fiche gardée en cache : la barre remise par main.js peut dater d'avant un changement (☆)
  resume(r) {
    lastR = r;
    sig = r.signal;
    // fiche restée en erreur (ou introuvable) : on retente, la connexion a pu revenir
    if (!p && !ghost) { api.show(r); return; }
    patchMine();
  },

  hide() {},

  onChange(events) {
    const id = curId();
    if (id == null) return;
    const mine = events.some(e => e.type === 'reload' || ((e.type === 'watch' || e.type === 'sealed') && String(e.id) === String(id)));
    if (mine) patchMine();
  },
};
export default api;
