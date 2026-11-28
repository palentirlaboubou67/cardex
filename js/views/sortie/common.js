// Pièces communes du calendrier (Acheter › Sorties et fiche #/sortie/:id) : libellés, vignette d'une entrée (logo de
// la série, photo du produit ou pictogramme du type), pastilles de statut et de fiabilité, prix (« dès X € »
// Cardmarket, prix public indicatif), feuille « S'abonner », fichier d'agenda.
// Règles des montants (SPEC-ETAPE1 §1.8) : « dès X € » = offre la moins chère des vendeurs Cardmarket, toujours
// « toutes langues » (phrase complète dans la feuille ⓘ) ; prix de vente public = toujours « prix public indicatif » :
// celui de la sortie quand une source le donne, sinon celui de la dernière extension pour le même type de produit
// (data/refs/prix.json), nommé (« prix public indicatif de Règne Delta »), avec sa source et sa date.
import { html, raw } from '../../core/dom.js';
import { eur, dateFr } from '../../core/format.js';
import { icon } from '../../core/icons.js';
import { openSheet } from '../../core/sheet.js';
import { toast } from '../../core/toast.js';
import { setLogoHTML } from '../../components/setlogo.js';
import * as catalog from '../../data/catalog.js';
import * as sealed from '../../data/sealed.js';
import * as cal from '../../data/calendar.js';
import { pictoHTML, pimgHTML } from '../ptile.js';

export const TYPE_LABEL = {
  set: 'Extension', event: 'Vente spéciale', promo: 'Promotion', prerelease: 'Avant-premières',
  box: 'Display', halfbox: 'Demi-display', etb: 'Coffret Dresseur d’Élite', bundle: 'Bundle', coffret: 'Coffret',
  tin: 'Pokébox', blister: 'Blister', booster: 'Booster', deck: 'Deck', kit: 'Kit du dresseur', case: 'Carton',
};
export const STATUS_LABEL = { annonce: 'À venir', precommande: 'Précommandes', sorti: 'Disponible' };
export const CONF_LABEL = { officiel: 'Officiel', revendeur: 'Annonce d’un revendeur', rumeur: 'Rumeur', marketplace: 'Vu sur Cardmarket' };
export const CONF_LONG = {
  officiel: 'Annonce officielle (The Pokémon Company ou la marque).',
  revendeur: 'Annoncé par un revendeur (sa propre vente), pas par The Pokémon Company.',
  rumeur: 'Rumeur : relayée par la presse ou la communauté, non confirmée.',
  marketplace: 'Vu sur Cardmarket : le produit est en ligne chez Cardmarket, sans date ni annonce en France.',
};
export const SRC_LABEL = { officiel: 'Source officielle', presse: 'Presse', communaute: 'Communauté', revendeur: 'Revendeur', marketplace: 'Cardmarket' };
export const LOW_SHORT = 'vendeurs Cardmarket';
export const LOW_LONG = '« dès X € » : l’offre la moins chère des vendeurs Cardmarket à la date indiquée, toutes langues et tous états confondus (une précommande quand le produit n’est pas encore sorti). Ce n’est pas le prix en magasin.';
export const PP_LONG = 'Prix public indicatif : le prix de vente annoncé, avec sa source. Quand celui d’une sortie n’est pas encore connu, Cardex montre celui de la dernière extension pour le même type de produit, en le nommant (« prix public indicatif de Règne Delta »).';
export const SOURCES_TEXT = 'Sources : communiqués de presse officiels de The Pokémon Company International, catalogue Cardmarket (nouveaux produits et premières offres), presse et revendeurs cités sur chaque fiche. Les dates sont indicatives : vérifie auprès du magasin.';
export const CM_CREDIT = 'Offres Cardmarket mises à jour chaque nuit. Cardex n’est pas affilié à Cardmarket.';

// nom affiché ; sans nom français : le nom anglais de Cardmarket
export const nameOf = e => e.name.fr || e.name.en || e.id;
export const englishOnly = e => !e.name.fr && !!e.name.en;
// « Méga-Évolution – Poings Fluides » → « Poings Fluides » (résumé, produits d'une extension)
export const shortName = e => { const n = nameOf(e); const i = n.indexOf(' – '); return e.type === 'set' && i > 0 ? n.slice(i + 3) : n; };
// nom d'un produit sans le nom de son extension (« Coffret Dresseur d’Élite – Poings Fluides » → « Coffret Dresseur d’Élite »)
export function productName(e, parent) {
  const n = nameOf(e);
  const p = parent ? shortName(parent) : '';
  return p && n.endsWith(` – ${p}`) ? n.slice(0, -(p.length + 3)) : n;
}

export function groupOf(e) {
  for (const [g, types] of Object.entries(cal.GROUPS)) if (types.includes(e.type)) return g;
  return 'coffrets';
}

// ---------- prix ----------
// produit scellé du catalogue lié à l'entrée (le premier connu), ou null
export function productOf(e) {
  for (const i of e.links.cardmarket) { const p = sealed.get(i); if (p) return p; }
  return null;
}
// offre la moins chère : celle du catalogue (plausible) si le produit y est, sinon celle du guide gardée par le calendrier
export function lowOf(e) {
  const p = productOf(e);
  if (p?.low != null) return { eur: p.low, d: sealed.loaded()?.priceDate || null };
  return e.cm ? { eur: e.cm.low, d: e.cm.d } : null;
}
// insécables : à l'étroit, « · toutes langues » passe à la ligne d'un bloc, jamais coupé en deux
export const lowShort = l => `dès ${eur(l.eur)} (${LOW_SHORT}) · toutes langues`;
// clé de data/refs/prix.json : tripack pour un blister de 3 boosters
export function refKind(e) {
  const p = productOf(e);
  if (p) return sealed.refKey(p);
  if (e.type === 'blister' && /tripack|3-pack/i.test(`${e.name.fr} ${e.name.en}`)) return 'tripack';
  return e.type;
}
// prix public : celui d'une source ({ eur, src, ref: false }) ou l'indicatif du type ({ eur, ref: true, … }), ou null
export function publicPrice(e, refs) {
  if (e.msrp?.eur) return { eur: e.msrp.eur, src: e.msrp.src, ref: false };
  const r = refs?.kinds?.[refKind(e)]?.pp;
  return r ? { eur: r.eur, src: r.src, date: r.date, basisName: r.basisName, ref: true, label: refs.labels?.pp || 'prix public indicatif' } : null;
}
// « prix public indicatif 55,99 € » (celui de la sortie) ou « prix public indicatif de Règne Delta : 55,99 € » (§1.8)
export const ppLabel = pp => (pp.ref ? `${pp.label} de ${pp.basisName || 'la dernière extension'}` : 'prix public indicatif');
export const ppShort = pp => (pp.ref ? `${ppLabel(pp)} : ${eur(pp.eur)}` : `${ppLabel(pp)} ${eur(pp.eur)}`);
// source d'un prix public : « Pokécardex, …, relevé le 28 nov. 2026 »
export function ppSource(pp) {
  if (!pp?.src?.name) return '';
  const d = pp.ref ? pp.date : pp.src.seen;
  return `${pp.src.name}${d ? `, relevé le ${dateFr(d)}` : ''}`;
}

// ---------- vignette, pastilles ----------
const ICON_OF = { event: 'calendar', promo: 'tag', set: 'series' };
export function leadHTML(e, { size = 'row' } = {}) {
  if (e.type === 'set') {
    const m = e.links.tcgdexSet ? catalog.metaSync(e.links.tcgdexSet) : null;
    if (m) return html`<span class="cal-lead cal-lead-set">${setLogoHTML(m, { size })}</span>`;
    return html`<span class="cal-lead">${icon('series')}</span>`;
  }
  const p = productOf(e);
  if (p?.img) return html`<span class="cal-lead cal-lead-img">${pimgHTML(p)}</span>`;
  if (ICON_OF[e.type]) return html`<span class="cal-lead">${icon(ICON_OF[e.type])}</span>`;
  return html`<span class="cal-lead">${pictoHTML(e.type)}</span>`;
}

// « Non confirmée » : pas sortie et date passée (fin d'une promotion comprise) ; pour une rumeur ou une annonce vue sur
// Cardmarket, dès que le jour annoncé est passé (promotion McDonald's en cours d'après une fuite : jamais « À venir »)
export function statusText(e, t = cal.today()) {
  if (e.status !== 'sorti') {
    const end = cal.bounds(e.date)[1];
    if (cal.isPast(e, t) || ((e.confidence === 'rumeur' || e.confidence === 'marketplace') && end && end < t)) return 'Non confirmée';
  }
  return STATUS_LABEL[e.status] || '';
}
export function badgesHTML(e) {
  const st = statusText(e);
  const cls = e.status === 'precommande' && st === STATUS_LABEL.precommande ? ' pre' : e.status === 'sorti' ? ' out' : '';
  return html`<i class="cal-st${cls}">${st}</i>${e.confidence !== 'officiel' ? html`<i class="cal-conf c-${e.confidence}">${CONF_LABEL[e.confidence]}</i>` : ''}`;
}

// ---------- agenda ----------
export function downloadIcs(e) {
  const url = `${location.href.split('#')[0]}#/sortie/${encodeURIComponent(e.id)}`;
  const text = cal.icsFor(e, { url });
  if (!text) { toast('Pas encore de date précise pour cette sortie'); return false; }
  const blob = new Blob([text], { type: 'text/calendar;charset=utf-8' });
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `cardex-${e.id}.ics` });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  toast('Fichier d’agenda téléchargé : ouvre-le pour ajouter la date');
  return true;
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* repli ci-dessous */ }
  try {
    const ta = Object.assign(document.createElement('textarea'), { value: text });
    ta.setAttribute('readonly', '');
    ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
    (document.querySelector('dialog[open]') || document.body).appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    return ok;
  } catch { return false; }
}

// « S'abonner » : lien webcal (iPhone, Mac), Google Agenda (Android), copier l'adresse
export function openSubscribe() {
  const u = cal.feedUrls();
  const body = html`<div class="group cal-sub">
<a class="row" href="${u.webcal}" data-sub="webcal"><span class="lead">${icon('calendar-plus')}</span><span class="body"><span class="t">Agenda de l’iPhone ou du Mac</span><span class="s"><span>Abonnement webcal</span></span></span>${icon('chevron-right', { cls: 'chev' })}</a>
<a class="row" href="${u.google}" target="_blank" rel="noopener noreferrer" data-sub="google"><span class="lead">${icon('calendar')}</span><span class="body"><span class="t">Google Agenda (Android)</span><span class="s"><span>S’ouvre dans Google Agenda</span></span></span>${icon('external', { cls: 'chev' })}</a>
<button type="button" class="row" data-sub="copy"><span class="lead">${icon('copy')}</span><span class="body"><span class="t">Copier l’adresse</span><span class="s"><span class="cal-url">${u.https}</span></span></span></button>
</div>
<p class="cal-subnote">Les sorties s’ajoutent à ton agenda et se mettent à jour toutes seules, environ une fois par jour. Les dates sont indicatives.</p>`;
  const s = openSheet({ title: 'S’abonner au calendrier', body });
  s.el.querySelector('[data-sub="copy"]').addEventListener('click', async () => {
    toast(await copyText(u.https) ? 'Adresse copiée' : 'Copie impossible : sélectionne l’adresse pour la copier');
  });
  return s;
}

// ligne d'une source (lien externe)
export function sourceRowHTML(s) {
  let host = '';
  try { host = new URL(s.url).hostname.replace(/^www\./, ''); } catch { /* adresse déjà vérifiée par calendar.js */ }
  const meta = [SRC_LABEL[s.kind] || '', host, s.seen ? `vu le ${dateFr(s.seen)}` : ''].filter(Boolean).join(' · ');
  return html`<a class="row" href="${s.url}" target="_blank" rel="noopener noreferrer"><span class="lead">${icon('external')}</span><span class="body"><span class="t">${s.title || host}</span><span class="s"><span>${meta}</span></span></span></a>`;
}

export const dot = raw('<i aria-hidden="true">·</i>');
