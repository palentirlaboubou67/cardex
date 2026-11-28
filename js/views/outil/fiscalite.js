// Outil « Fiscalité » (#/outil/fiscalite, SPEC-ETAPE1 §6) : prix de vente, prix d'achat (ou « inconnu »), dates,
// nature (objet de collection ou bien meuble, avec ⓘ) → seuil d'exonération, taxe forfaitaire ou plus-values avec
// abattement (taxCompare), puis le compteur DAC7 par plateforme tiré du journal des ventes (dac7). Liens vers les pages
// officielles. Paramètres et sources : data/invest/refs.json ; dernières saisies : prefs.toolInputs.fiscalite.
import { html, raw, setHTML } from '../../core/dom.js';
import { eur, num, plural, dateFr } from '../../core/format.js';
import { icon } from '../../core/icons.js';
import { infoSheet } from '../../core/sheet.js';
import * as col from '../../state/collection.js';
import { taxCompare, dac7, val, todayLocal } from '../../features/invest.js';
import { parseEur } from '../../features/sell.js';
import { PLATFORM_LABEL, UNVERIFIED } from '../investir/refs.js';

let box = null, C = null, year = null;
const pctTxt = v => `${num(v)} %`;
// paramètre non vérifié (ou absent : fichier des paramètres manquant, valeur par défaut) : « taux indicatif, à vérifier »
const chk = p => (!p || p.verified === false ? html` <span class="tl-check">(${UNVERIFIED})</span>` : '');

// taux de l'impôt sur la plus-value marqué « taux indicatif, à vérifier » tant que refs.json ne le dit pas vérifié (§4.3)
const collectionInfo = R => [
  'Un objet de collection est un objet recherché pour sa rareté, son ancienneté, son état ou sa valeur. Pour une carte, c’est une question de fait : une carte rare, ancienne ou gradée peut en être un, une carte courante ou un produit scellé encore vendu en magasin est plutôt un bien meuble ordinaire.',
  'Objet de collection vendu plus de 5 000 € : taxe forfaitaire de 6 % du prix, plus 0,5 % de CRDS, payée dans le mois de la vente (formulaire 2091). Si tu peux prouver la date et le prix d’achat, tu peux choisir à la place le régime des plus-values (formulaire 2092).',
  `Bien meuble ordinaire vendu plus de 5 000 € : impôt sur la plus-value (${pctTxt(val(R?.tax?.plusValues?.ir) ?? 19)}${R?.tax?.plusValues?.ir?.verified ? '' : `, ${UNVERIFIED}`}, plus les prélèvements sociaux), avec un abattement de 5 % par année de détention au-delà de la 2e. Une perte n’est pas déductible.`,
  'Le seuil de 5 000 € s’apprécie objet par objet, ou pour un lot vendu ensemble à la même personne. Cardex ne tranche pas ton cas : en cas de doute, vérifie sur impots.gouv.fr ou auprès d’un professionnel.',
];

function formHTML(I) {
  const today = todayLocal();
  const nat = I.nature === 'meuble' ? 'meuble' : 'collection';
  return html`<form class="form tl-form" novalidate>
<div class="two"><label class="field">Prix de vente<input name="price" type="text" inputmode="decimal" autocomplete="off" placeholder="ex. 6 000,00" value="${I.price || ''}"></label>
<label class="field">Prix d’achat<input name="cost" type="text" inputmode="decimal" autocomplete="off" placeholder="ex. 1 200,00" value="${I.unknown ? '' : I.cost || ''}"${I.unknown ? raw(' disabled') : ''}></label></div>
<label class="tl-checkrow"><input type="checkbox" name="unknown"${I.unknown ? raw(' checked') : ''}><span>Prix d’achat inconnu ou sans preuve</span></label>
<div class="two"><label class="field">Acheté le<input name="since" type="date" max="${today}" value="${I.since || ''}"></label>
<label class="field">Vendu le<input name="at" type="date" value="${I.at || today}"></label></div>
<fieldset class="tl-nature"><legend>Nature du bien <button type="button" class="ibtn sm tl-info" data-coll aria-label="Qu’est-ce qu’un objet de collection ?">${icon('info')}</button></legend>
<div class="seg block" role="radiogroup" aria-label="Nature du bien"><button type="button" role="radio" data-nat="collection" aria-checked="${nat === 'collection' ? 'true' : 'false'}">Objet de collection</button><button type="button" role="radio" data-nat="meuble" aria-checked="${nat === 'meuble' ? 'true' : 'false'}">Bien meuble ordinaire</button></div>
<input type="hidden" name="nature" value="${nat}"></fieldset>
<p class="mk-ferr tl-err" role="alert" hidden></p>
</form>
<div class="tl-out" aria-live="polite"></div>
<div class="tl-dac7"></div>
<div class="tl-links"></div>`;
}

function read(f) {
  const E = f.elements;
  return { price: E.price.value.trim(), cost: E.cost.value.trim(), unknown: E.unknown.checked, since: E.since.value, at: E.at.value, nature: E.nature.value };
}

function compute() {
  const R = C.R, T = R.tax || {};
  const f = box.querySelector('form');
  const I = read(f);
  C.save(I);
  const E = f.elements;
  E.cost.disabled = I.unknown;
  const err = box.querySelector('.tl-err');
  const price = parseEur(I.price, null);
  const cost = I.unknown ? null : parseEur(I.cost, null);
  const bad = [];
  if (Number.isNaN(price)) bad.push('le prix de vente');
  if (Number.isNaN(cost)) bad.push('le prix d’achat');
  if (I.since && I.at && I.since > I.at) bad.push('les dates (achat après la vente)');
  const inv = (el, bad) => (bad ? el.setAttribute('aria-invalid', 'true') : el.removeAttribute('aria-invalid'));
  inv(E.price, Number.isNaN(price));
  inv(E.cost, Number.isNaN(cost));
  inv(E.since, !!(I.since && I.at && I.since > I.at));
  err.hidden = !bad.length;
  err.textContent = bad.length ? `Vérifie ${bad.join(', ')}.` : '';
  const out = box.querySelector('.tl-out');
  if (price == null || bad.length) {
    setHTML(out, html`<div class="summary tl-sum"><span class="hero num muted">—</span><span class="meta full">Indique le prix de vente pour voir les règles qui s’appliquent.</span></div>`);
    return;
  }
  const t = taxCompare({ price, cost, since: I.since || null, at: I.at || null, nature: I.nature }, R);
  const fr = T.forfait || {}, pv = T.plusValues || {};
  const pvTxt = html`${pctTxt(val(pv.ir) ?? 19)}${chk(pv.ir)} + ${pctTxt(val(pv.ps) ?? 17.2)} de prélèvements sociaux${chk(pv.ps)}`;
  const abatt = t.years == null ? 'durée de détention inconnue : pas d’abattement compté'
    : `${plural(t.years, 'année pleine', 'années pleines')} de détention, abattement de ${pctTxt(Math.round(t.abattement * 100))}`;
  let body;
  if (t.exempt) {
    body = html`<div class="summary tl-sum"><span class="hero num">${eur(0)}</span><span class="meta full">Pas d’impôt : prix de vente de ${eur(t.threshold)} ou moins${chk(T.threshold)}</span></div>
<p class="tl-p">Le seuil s’apprécie objet par objet, ou pour un lot vendu ensemble à la même personne.</p>`;
  } else if (I.nature === 'collection') {
    const both = t.plusValues != null;
    const low = both ? (t.plusValues < t.forfait ? 'pv' : t.plusValues > t.forfait ? 'forfait' : '') : 'forfait';
    body = html`<div class="group tl-lines">
<div class="row tl-res${low === 'forfait' ? ' low' : ''}"><span class="body"><span class="t">Taxe forfaitaire</span><span class="s"><span>${pctTxt(val(fr.rate) ?? 6)}${chk(fr.rate)} du prix + ${pctTxt(val(fr.crds) ?? 0.5)} de CRDS${chk(fr.crds)}</span></span></span><span class="end"><span class="price">${eur(t.forfait)}</span></span></div>
<div class="row tl-res${low === 'pv' ? ' low' : ''}"><span class="body"><span class="t">Sur option : régime des plus-values</span><span class="s tl-wrap"><span>${both ? html`Gain ${eur(t.gain)} · ${abatt} · ${pvTxt}` : 'Prix d’achat inconnu : seule la taxe forfaitaire s’applique'}</span></span></span><span class="end"><span class="price">${both ? eur(t.plusValues) : '—'}</span></span></div>
</div>
<p class="tl-p">${both && low ? `Le montant le plus bas ici : ${low === 'pv' ? 'le régime des plus-values' : 'la taxe forfaitaire'}. ` : ''}Le régime des plus-values demande de prouver la date et le prix d’achat (factures, relevés).</p>`;
  } else {
    body = html`<div class="group tl-lines">
<div class="row tl-res"><span class="body"><span class="t">Impôt sur la plus-value</span><span class="s tl-wrap"><span>${t.gain != null ? html`Gain ${eur(t.gain)} · ${abatt} · ${pvTxt}` : 'Prix d’achat inconnu : le gain ne peut pas être calculé'}</span></span></span><span class="end"><span class="price">${t.plusValues != null ? eur(t.plusValues) : '—'}</span></span></div>
</div>
${t.gain != null && t.gain <= 0 ? html`<p class="tl-p">Pas de gain : rien à payer, et la perte n’est pas déductible.</p>` : ''}`;
  }
  setHTML(out, html`<div class="sect">Résultat</div>${body}`);
}

function dac7HTML() {
  const R = C.R, D = R.dac7 || {};
  const sales = col.salesAll();
  const years = [...new Set(sales.map(s => s.at.slice(0, 4)))].sort().reverse();
  const cur = todayLocal().slice(0, 4);
  if (!years.includes(cur)) years.unshift(cur);
  year = years.includes(year) ? year : cur;
  const res = dac7(sales, year, R);
  const maxC = val(D.count) ?? 30, maxA = val(D.amount) ?? 2000;
  const bar = (v, max) => html`<span class="progress"><i style="width:${Math.min(100, (v / max) * 100).toFixed(1)}%"></i></span>`;
  const rows = Object.entries(res).map(([p, o]) => html`<div class="row tl-drow${o.reached ? ' on' : ''}"><span class="body"><span class="t">${PLATFORM_LABEL[p] || p}${o.reached ? html`<span class="tl-reached">seuil atteint</span>` : ''}</span>
<span class="s tl-dbars"><span class="prog"><span class="lbl">${plural(o.count, 'vente', 'ventes')}</span>${bar(o.count, maxC)}<span class="pc">${num(maxC)}</span></span></span>
<span class="s tl-dbars"><span class="prog"><span class="lbl">${eur(o.total)}</span>${bar(o.total, maxA)}<span class="pc">${eur(maxA).replace(',00', '')}</span></span></span></span></div>`);
  return html`<div class="sect"><span class="grow">Compteur DAC7</span></div>
${years.length > 1 ? html`<div class="tl-seg"><div class="seg" role="group" aria-label="Année">${years.slice(0, 3).map(y => html`<button type="button" data-year="${y}" aria-pressed="${y === year ? 'true' : 'false'}">${y}</button>`)}</div></div>` : ''}
<div class="group tl-dac">${rows}</div>
<p class="caption">Une plateforme transmet au fisc les ventes d’un vendeur qui fait ${num(maxC)} ventes ou plus, ou reçoit plus de ${eur(maxA)} dans l’année${D.verified ? '' : ` (${UNVERIFIED})`}. Être déclaré ne veut pas dire être imposé. Compté depuis ton journal des ventes (${plural(sales.length, 'vente', 'ventes')}), montant reçu moins les frais de la plateforme ; les ventes en main propre ne passent par aucune plateforme.</p>`;
}

function linksHTML() {
  const L = C.R.links || [];
  if (!L.length) return '';
  return html`<div class="sect">Pages officielles</div><div class="group">${L.map(l => html`<a class="row" href="${l.url}" target="_blank" rel="noopener noreferrer"><span class="lead">${icon('external')}</span><span class="body"><span class="t">${l.label}</span><span class="s"><span>${l.sub}</span></span></span></a>`)}</div>
<p class="caption tl-src">${C.R.updated ? `Taux et seuils relevés le ${dateFr(C.R.updated)} sur ces pages (Légifrance, BOFiP, impots.gouv.fr, economie.gouv.fr).` : ''}</p>`;
}

function paintDac7() { setHTML(box.querySelector('.tl-dac7'), dac7HTML()); }

export default {
  title: 'Fiscalité',
  info: R => {
    const ps = R?.tax?.plusValues?.ps;
    return [
      'Les règles générales de la vente d’un bien par un particulier en France. Elles ne remplacent pas l’avis d’un professionnel.',
      ...collectionInfo(R),
      `Prélèvements sociaux sur la plus-value : ${ps ? `${num(ps.value)} %` : '17,2 %'}. ${ps?.note || ''}`,
      'Vendre souvent des produits achetés pour être revendus peut devenir une activité commerciale (revenus BIC), avec d’autres règles.',
    ];
  },
  async render(b, ctx) {
    box = b;
    C = ctx;
    setHTML(box, formHTML(ctx.inputs()));
    const f = box.querySelector('form');
    f.addEventListener('input', () => compute());
    f.addEventListener('change', () => compute());
    f.addEventListener('submit', e => e.preventDefault());
    box.addEventListener('click', e => {
      const n = e.target.closest('[data-nat]');
      if (n) {
        f.elements.nature.value = n.dataset.nat;
        for (const x of box.querySelectorAll('[data-nat]')) x.setAttribute('aria-checked', x === n ? 'true' : 'false');
        compute();
        return;
      }
      if (e.target.closest('[data-coll]')) { infoSheet('Objet de collection', collectionInfo(C.R)); return; }
      const y = e.target.closest('[data-year]');
      if (y) { year = y.dataset.year; paintDac7(); }
    });
    compute();
    paintDac7();
    setHTML(box.querySelector('.tl-links'), linksHTML());
  },
  onChange(events) { if (box?.isConnected && events.some(e => e.type === 'sales' || e.type === 'reload')) paintDac7(); },
};
