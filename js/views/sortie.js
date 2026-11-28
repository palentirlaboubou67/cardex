// Fiche d'une sortie (#/sortie/:id, SPEC-ETAPE1 §6) : titre, dates (sortie, avant-premières, JCC Pokémon Live, fin
// d'une promotion), statut et fiabilité, « Suivre », « Ajouter à mon agenda » (fichier .ics d'un évènement), produits
// de l'extension (lien vers #/produit/<id Cardmarket> quand le produit est au catalogue), prix public indicatif quand une
// source le donne (sinon celui de la dernière extension pour le même type, data/refs/prix.json, nommé, avec sa source), offre Cardmarket du
// jour, sources (liens). Pièces communes : js/views/sortie/common.js. Id inconnu : « Sortie introuvable ».
import { setBar } from '../core/appbar.js';
import { html, setHTML, delegate } from '../core/dom.js';
import { eur, dateFr, toDate } from '../core/format.js';
import { icon } from '../core/icons.js';
import { infoSheet } from '../core/sheet.js';
import { toast } from '../core/toast.js';
import { MESSAGES } from '../core/net.js';
import { param, back } from '../core/router.js';
import * as cal from '../data/calendar.js';
import * as catalog from '../data/catalog.js';
import * as sealed from '../data/sealed.js';
import { ready as ptileReady } from './ptile.js';
import * as C from './sortie/common.js';

let el = null, cur = null, lastR = null, refs = null;

const longDay = d => toDate(d).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
const seriesOf = e => { const n = C.nameOf(e); const i = n.indexOf(' – '); return e.type === 'set' && i > 0 ? n.slice(0, i) : ''; };

function info() {
  infoSheet('Sortie', [
    'La fiche d’une sortie : ses dates, son statut, ses produits, leur prix et les sources de chaque information.',
    'À venir : annoncée, pas encore sortie. Précommandes : des vendeurs Cardmarket proposent déjà le produit. Disponible : sortie.',
    `Fiabilité : ${C.CONF_LONG.officiel} ${C.CONF_LONG.revendeur} ${C.CONF_LONG.rumeur} ${C.CONF_LONG.marketplace}`,
    C.LOW_LONG,
    C.PP_LONG,
    'Suivre : le point de l’onglet Acheter s’allume pour les précommandes, les changements de date et la sortie de cette fiche. Ajouter à mon agenda : un fichier d’agenda avec la date (seulement quand le jour est connu).',
    C.SOURCES_TEXT,
    C.CM_CREDIT,
  ]);
}

function bar(r, e) {
  const p = e?.parent ? cal.entry(e.parent) : null;
  setBar({
    title: e ? 'Sortie' : 'Sortie introuvable',
    subtitle: e ? [C.TYPE_LABEL[e.type], p ? C.shortName(p) : seriesOf(e)].filter(Boolean).join(' · ') : '',
    back: true, signal: r.signal,
    actions: [{ icon: 'info', label: 'À propos de cet écran', onClick: info }],
  });
}

// ---------- morceaux ----------
function whenText(e) {
  const d = e.date;
  if (d.precision === 'day' && !d.label) {
    const t = longDay(d.value);
    return e.extraDates.end ? `du ${dateFr(d.value)} au ${dateFr(e.extraDates.end)}` : t;
  }
  return cal.dateLabel(e);
}

function datesHTML(e) {
  const rows = [];
  const kids = cal.children(e.id);
  const k = { event: 'Date', promo: 'Période', prerelease: 'Date' }[e.type] || 'Sortie';
  rows.push(html`<div class="row dl"><span class="k">${k}</span><span class="v">${whenText(e)}</span></div>`);
  const preKid = kids.find(x => x.type === 'prerelease');
  const pre = preKid?.date.precision === 'day' ? preKid.date.value : e.extraDates.prerelease;
  if (pre) {
    rows.push(preKid
      ? html`<a class="row dl" href="#/sortie/${encodeURIComponent(preKid.id)}"><span class="k">Avant-premières</span><span class="v">à partir du ${dateFr(pre)}</span>${icon('chevron-right', { cls: 'chev' })}</a>`
      : html`<div class="row dl"><span class="k">Avant-premières</span><span class="v">à partir du ${dateFr(pre)}</span></div>`);
  }
  if (e.extraDates.live) rows.push(html`<div class="row dl"><span class="k">JCC Pokémon Live</span><span class="v">${dateFr(e.extraDates.live)}</span></div>`);
  if (e.precommandeCardmarket) rows.push(html`<div class="row dl"><span class="k">Précommandes</span><span class="v">premières offres sur Cardmarket le ${dateFr(e.precommandeCardmarket)}</span></div>`);
  rows.push(html`<div class="row dl"><span class="k">Fiabilité</span><span class="v">${C.CONF_LONG[e.confidence]}</span></div>`);
  const p = e.parent ? cal.entry(e.parent) : null;
  if (p) rows.push(html`<a class="row dl" href="#/sortie/${encodeURIComponent(p.id)}"><span class="k">${C.TYPE_LABEL[p.type]}</span><span class="v">${C.nameOf(p)}</span>${icon('chevron-right', { cls: 'chev' })}</a>`);
  return html`<div class="group cal-dates">${rows}</div>`;
}

function actionsHTML(e) {
  const on = cal.followed(e.id);
  const day = e.date.precision === 'day';
  return html`<div class="btns cal-acts"><button type="button" class="btn" data-follow aria-pressed="${on ? 'true' : 'false'}" aria-label="Suivre cette sortie">${icon(on ? 'star-fill' : 'star')}<span>${on ? 'Suivie' : 'Suivre'}</span></button><button type="button" class="btn" data-ics${day ? '' : html` disabled aria-describedby="cal-noday"`}>${icon('calendar-plus')}<span>Ajouter à mon agenda</span></button></div>${
    day ? '' : html`<p class="caption cal-noday" id="cal-noday">Le jour n’est pas encore connu : l’ajout à l’agenda sera possible avec la date précise.</p>`}`;
}

// ligne d'un produit de l'extension
function kidHTML(k, e, usedRef) {
  const p = C.productOf(k);
  const pp = C.publicPrice(k, refs);
  if (pp?.ref) usedRef.add(pp);
  const low = C.lowOf(k);
  const own = k.date.value !== e.date.value || k.date.precision !== e.date.precision;
  const s1 = [own ? `le ${cal.dateLabel(k)}` : '', pp ? C.ppShort(pp) : ''].filter(Boolean).join(' · ');
  const s2 = low ? C.lowShort(low) : '';
  const href = p ? `#/produit/${p.id}` : `#/sortie/${encodeURIComponent(k.id)}`;
  const label = [C.productName(k, e), s1, s2, k.status === 'precommande' ? 'précommandes' : ''].filter(Boolean).join(', ');
  return html`<a class="row cal-prow" href="${href}" aria-label="${label}">${C.leadHTML(k)}<span class="body"><span class="t">${C.productName(k, e)}</span>${
    s1 ? html`<span class="s cal-wrap"><span>${s1}</span></span>` : ''}${s2 ? html`<span class="s cal-meta cal-low"><span>${s2}</span></span>` : ''}</span>${icon('chevron-right', { cls: 'chev' })}</a>`;
}

function productsHTML(e) {
  const kids = cal.children(e.id).filter(k => k.type !== 'prerelease' || k.links.cardmarket.length);
  if (!kids.length) return '';
  const used = new Set();
  const rows = kids.map(k => kidHTML(k, e, used));
  const ref = [...used][0];
  const stated = kids.map(k => C.publicPrice(k, refs)).find(pp => pp && !pp.ref && pp.src?.name);
  const lowDay = kids.map(k => C.lowOf(k)?.d).find(Boolean);
  const refL = ref ? C.ppLabel(ref) : '';
  const notes = [ref ? `${refL[0].toUpperCase()}${refL.slice(1)} : celui de ${ref.basisName || 'la dernière extension'} pour le même type de produit, en attendant celui de cette sortie (source : ${C.ppSource(ref)}).` : '',
    stated ? `Prix public indicatif : source ${C.ppSource(stated)}.` : '',
    kids.some(k => C.lowOf(k)) ? `« dès » : l’offre la moins chère des vendeurs Cardmarket${lowDay ? ` au ${dateFr(lowDay)}` : ''}, toutes langues et tous états.` : ''].filter(Boolean);
  return html`<div class="sect">${e.type === 'set' ? 'Produits de l’extension' : 'Produits'}</div><div class="group">${rows}</div>${
    notes.length ? html`<p class="caption">${notes.join(' ')}</p>` : ''}`;
}

// prix d'un produit (fiche d'un produit, sans enfants)
function priceHTML(e) {
  if (e.type === 'set' || cal.children(e.id).length) return '';
  const pp = C.publicPrice(e, refs);
  const low = C.lowOf(e);
  const p = C.productOf(e);
  if (!pp && !low && !e.links.cardmarket.length) return '';
  const rows = [];
  if (pp) {
    const src = C.ppSource(pp);
    rows.push(html`<div class="row"><span class="lead">${icon('tag')}</span><span class="body"><span class="t cal-wrapt">${pp.ref ? `Prix public indicatif de ${pp.basisName || 'la dernière extension'} : ${eur(pp.eur)}` : `Prix public indicatif ${eur(pp.eur)}`}</span><span class="s cal-wrap"><span>${
      pp.ref ? `Celui de ${pp.basisName || 'la dernière extension'} pour ce type de produit : le prix de cette sortie n’est pas encore connu.${src ? ` Source : ${src}.` : ''}` : src ? `Source : ${src}.` : ''}</span></span></span></div>`);
  }
  if (low) {
    rows.push(html`<div class="row"><span class="lead">${icon('market')}</span><span class="body"><span class="t">Dès ${eur(low.eur)} sur Cardmarket</span><span class="s cal-wrap"><span>Offre la moins chère des vendeurs${low.d ? ` au ${dateFr(low.d)}` : ''}, toutes langues et tous états${e.status === 'precommande' ? ' (précommande)' : ''}.</span></span></span></div>`);
  }
  if (p) rows.push(html`<a class="row" href="#/produit/${p.id}"><span class="lead">${icon('box')}</span><span class="body"><span class="t">Voir la fiche du produit</span><span class="s"><span>Cote, historique, Mon scellé</span></span></span>${icon('chevron-right', { cls: 'chev' })}</a>`);
  // pas encore au catalogue : la fiche courte du produit (ACH, #/produit/<id Cardmarket>) donne « Où acheter » et le suivi
  const cmId = !p && e.links.cardmarket.find(i => cal.byCardmarket(i)?.id === e.id);
  if (cmId) rows.push(html`<a class="row" href="#/produit/${cmId}"><span class="lead">${icon('bag')}</span><span class="body"><span class="t">Où acheter et suivre</span><span class="s"><span>Boutiques, objectif de prix</span></span></span>${icon('chevron-right', { cls: 'chev' })}</a>`);
  if (!p && (e.name.en || e.links.cardmarket.length)) {
    const q = (e.name.en || C.nameOf(e)).replace(/\s*\[[^\]]+\]/g, '').trim();
    rows.push(html`<a class="row" href="https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString=${encodeURIComponent(q)}" target="_blank" rel="noopener noreferrer"><span class="lead">${icon('external')}</span><span class="body"><span class="t">Voir sur Cardmarket</span><span class="s"><span>${q}</span></span></span></a>`);
  }
  return html`<div class="sect">${pp || low ? 'Prix' : 'Liens'}</div><div class="group">${rows}</div>`;
}

// mentions du bas : Cardmarket seulement si la fiche montre une offre ou une source Cardmarket, photos TCGplayer s'il y en a
function creditText(e) {
  const all = [e, ...cal.children(e.id)];
  const cm = all.some(x => C.lowOf(x) || x.sources.some(s => s.kind === 'marketplace'));
  const photo = all.some(x => C.productOf(x)?.img);
  return ['Dates indicatives, vérifie auprès du magasin.', cm ? C.CM_CREDIT : '', photo ? sealed.PHOTO_CREDIT : ''].filter(Boolean).join(' ');
}

function render(e) {
  // le type et l'extension sont déjà sous le titre de la barre d'app : ici le nom complet d'une extension, ou la langue du nom
  const kicker = [e.type === 'set' && seriesOf(e) ? C.nameOf(e) : '', C.englishOnly(e) ? 'Nom anglais (Cardmarket)' : ''].filter(Boolean).join(' · ');
  setHTML(el, html`<div class="cal-page">
<header class="cal-hero" data-content>${C.leadHTML(e, { size: 'hero' })}<div class="cal-htext">${kicker ? html`<p class="cal-kicker">${kicker}</p>` : ''}<h2 class="cal-title">${e.type === 'set' ? C.shortName(e) : C.nameOf(e)}</h2><p class="cal-badges">${C.badgesHTML(e)}</p></div></header>
${datesHTML(e)}
${actionsHTML(e)}
${e.note ? html`<p class="cal-notep">${e.note}</p>` : ''}
${productsHTML(e)}
${priceHTML(e)}
${e.sources.length ? html`<div class="sect">Sources</div><div class="group">${e.sources.map(C.sourceRowHTML)}</div>` : ''}
<p class="caption cal-credit">${creditText(e)}</p>
</div>`);
}

function skeleton() {
  return html`<div class="cal-page" aria-busy="true" data-content><div class="cal-hero"><span class="cal-lead sk"></span><div class="cal-htext"><span class="sk mk-sk-line s"></span><span class="sk mk-sk-title"></span><span class="sk mk-sk-line s"></span></div></div><div class="group">${
    Array.from({ length: 3 }, () => html`<span class="row sk-row"><span class="body"><span class="sk-t"></span><span class="sk-s"></span></span></span>`)}</div></div>`;
}

async function show(r) {
  lastR = r;
  const id = param(r);
  if (!cal.loaded()) {
    setBar({ title: 'Sortie', back: true, signal: r.signal, actions: [{ icon: 'info', label: 'À propos de cet écran', onClick: info }] });
    setHTML(el, skeleton());
    try { await cal.load(); } catch (e) {
      if (r.signal.aborted) return;
      setHTML(el, html`<div class="empty" data-content><span class="ic">${icon('wifi-off')}</span><b>Fiche indisponible</b><p>${MESSAGES[e.kind] || 'Connexion impossible'}. La fiche de cette sortie s’affichera dès que la connexion reviendra.</p><button type="button" class="btn" data-again>Réessayer</button></div>`);
      return;
    }
  }
  if (r.signal.aborted) return;
  // logos, photos et offres du catalogue, prix publics indicatifs : 800 ms au plus, puis sans eux (hors ligne)
  const extras = Promise.all([catalog.sets().catch(() => null), sealed.load().catch(() => null), ptileReady().catch(() => null),
    sealed.prixRefs().then(x => { refs = x; }, () => null)]);
  await Promise.race([extras, new Promise(res => setTimeout(res, 800))]);
  if (r.signal.aborted) return;
  const e = cal.entry(id);
  cur = e || null;
  bar(r, e);
  if (!e) {
    setHTML(el, html`<div class="empty" data-content><span class="ic">${icon('calendar')}</span><b>Sortie introuvable</b><p>Cette sortie n’est plus dans le calendrier, ou l’adresse est incomplète.</p><button type="button" class="btn" data-back>Voir les sorties</button></div>`);
    return;
  }
  render(e);
  extras.then(() => { if (cur === e && lastR === r && !r.signal.aborted) render(e); });
}

export default {
  mount(section) {
    el = section;
    el.classList.add('cal-view');
    delegate(el, 'click', '[data-back]', () => back());
    delegate(el, 'click', '[data-again]', () => { if (lastR) show(lastR); });
    delegate(el, 'click', '[data-follow]', (ev, b) => {
      if (!cur) return;
      const on = !cal.followed(cur.id);
      cal.follow(cur.id, on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.querySelector('use')?.setAttribute('href', `#i-${on ? 'star-fill' : 'star'}`);
      b.querySelector('span').textContent = on ? 'Suivie' : 'Suivre';
      toast(on ? 'Sortie suivie : tu verras ses précommandes et ses changements de date' : 'Tu ne suis plus cette sortie');
    });
    delegate(el, 'click', '[data-ics]', () => { if (cur) C.downloadIcs(cur); });
  },
  show,
  // retour sur la fiche gardée en cache : l'étoile suit ce qui a pu changer ailleurs (autre onglet)
  resume() {
    const b = el?.querySelector('[data-follow]');
    if (!b || !cur) return;
    const on = cal.followed(cur.id);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.querySelector('use')?.setAttribute('href', `#i-${on ? 'star-fill' : 'star'}`);
    b.querySelector('span').textContent = on ? 'Suivie' : 'Suivre';
  },
  hide() {},
  onChange() {},                     // la fiche ne montre pas la collection
};
