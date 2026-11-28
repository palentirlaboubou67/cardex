// Outil « Frais de vente » (#/outil/frais, SPEC-ETAPE1 §6) : prix, plateforme, envoi (tarifs La Poste de l'année
// choisie), port payé par l'acheteur, emballage → net reçu et part du prix qui part en frais. Commission de chaque
// plateforme et tarifs postaux : data/invest/refs.json (source et vérification affichées). Dernières saisies :
// prefs.toolInputs.frais.
import { html, raw, setHTML } from '../../core/dom.js';
import { eur, num, pct, dateFr } from '../../core/format.js';
import * as col from '../../state/collection.js';
import { fee, todayLocal } from '../../features/invest.js';
import { parseEur } from '../../features/sell.js';
import { feeRule, feeVerified, postageAt, PLATFORM_LABEL, UNVERIFIED } from '../investir/refs.js';

const cents = v => (v == null || v === '' ? '' : String(v));
let box = null, C = null;

function tableOf(R, id) {
  const T = R.postage?.tables || [];
  return T.find(t => t.id === id) || postageAt(R, todayLocal()) || null;
}

function shipOptions(t, cur) {
  const groups = new Map();
  for (const r of t?.rows || []) { if (!groups.has(r.group)) groups.set(r.group, []); groups.get(r.group).push(r); }
  const opt = (v, l) => html`<option value="${v}"${v === cur ? raw(' selected') : ''}>${l}</option>`;
  return html`${opt('none', 'Pas d’envoi (main propre)')}${[...groups].map(([g, rows]) => html`<optgroup label="${g || 'Envoi'}">${rows.map(r => opt(r.id, `${r.label} · ${eur(r.eur)}${r.verified ? '' : ' *'}`))}</optgroup>`)}${opt('custom', 'Autre montant')}`;
}

function form(R, I) {
  const T = R.postage?.tables || [];
  const tId = T.some(t => t.id === I.table) ? I.table : postageAt(R, todayLocal())?.id || '';
  const plat = col.PLATFORMS.includes(I.platform) ? I.platform : 'cardmarket';
  return html`<form class="form tl-form" novalidate>
<div class="two"><label class="field">Prix de vente<input name="price" type="text" inputmode="decimal" autocomplete="off" placeholder="ex. 60,00" value="${cents(I.price)}"></label>
<label class="field">Plateforme<select name="platform">${col.PLATFORMS.map(p => html`<option value="${p}"${p === plat ? raw(' selected') : ''}>${PLATFORM_LABEL[p]}</option>`)}</select></label></div>
<label class="field tl-pct" ${plat === 'autre' ? '' : raw('hidden')}>Commission de la plateforme (% du prix)<input name="pct" type="text" inputmode="decimal" autocomplete="off" placeholder="ex. 5" value="${cents(I.pct)}"></label>
<p class="mk-fhint tl-fee"></p>
${T.length > 1 ? html`<div class="tl-seg"><span class="tl-lbl" id="tl-tarifs">Tarifs La Poste</span><div class="seg" role="group" aria-labelledby="tl-tarifs">${T.map(t => html`<button type="button" data-table="${t.id}" aria-pressed="${t.id === tId ? 'true' : 'false'}">${t.id}</button>`)}</div></div>` : ''}
<label class="field">Envoi payé par toi<select name="ship">${shipOptions(tableOf(R, tId), I.ship || 'ls100')}</select></label>
<label class="field tl-shipc" ${I.ship === 'custom' ? '' : raw('hidden')}>Coût de l’envoi<input name="shipc" type="text" inputmode="decimal" autocomplete="off" placeholder="ex. 4,50" value="${cents(I.shipc)}"></label>
<div class="two"><label class="field">Port payé par l’acheteur<input name="buyer" type="text" inputmode="decimal" autocomplete="off" placeholder="0,00" value="${cents(I.buyer)}"></label>
<label class="field">Emballage<input name="pack" type="text" inputmode="decimal" autocomplete="off" placeholder="ex. 0,80" value="${cents(I.pack)}"></label></div>
<p class="mk-ferr tl-err" role="alert" hidden></p>
<input type="hidden" name="table" value="${tId}">
</form>
<div class="tl-out" aria-live="polite"></div>
<p class="caption tl-src"></p>`;
}

function read(f) {
  const E = f.elements;
  return { price: E.price.value.trim(), platform: E.platform.value, pct: E.pct.value.trim(), table: E.table.value, ship: E.ship.value, shipc: E.shipc.value.trim(), buyer: E.buyer.value.trim(), pack: E.pack.value.trim() };
}

function compute() {
  const R = C.R;
  const f = box.querySelector('form');
  const I = read(f);
  C.save(I);
  const E = f.elements;
  E.pct.closest('label').hidden = I.platform !== 'autre';
  E.shipc.closest('label').hidden = I.ship !== 'custom';
  const err = box.querySelector('.tl-err');
  const bad = [];
  const price = parseEur(I.price, null), buyer = parseEur(I.buyer, 0), pack = parseEur(I.pack, 0), shipc = parseEur(I.shipc, 0);
  const pctV = I.pct === '' ? 0 : Number(I.pct.replace(',', '.'));
  for (const [v, n, el] of [[price, 'le prix', E.price], [buyer, 'le port payé par l’acheteur', E.buyer], [pack, 'l’emballage', E.pack], [shipc, 'le coût de l’envoi', E.shipc]]) {
    if (Number.isNaN(v)) { bad.push(n); el.setAttribute('aria-invalid', 'true'); } else el.removeAttribute('aria-invalid');
  }
  if (I.platform === 'autre' && !(Number.isFinite(pctV) && pctV >= 0 && pctV < 100)) { bad.push('la commission'); E.pct.setAttribute('aria-invalid', 'true'); } else E.pct.removeAttribute('aria-invalid');
  err.hidden = !bad.length;
  err.textContent = bad.length ? `Vérifie ${bad.join(', ')} (ex. 12,50).` : '';
  // commission : règle de la plateforme
  const rule = I.platform === 'autre' ? { pct: Number.isFinite(pctV) ? pctV : 0, fixed: 0, min: 0 } : feeRule(R, I.platform) || { pct: 0, fixed: 0, min: 0 };
  const F = R.fees?.[I.platform];
  box.querySelector('.tl-fee').textContent = I.platform === 'autre' ? 'Indique la commission de la plateforme.'
    : `${F?.note || `${PLATFORM_LABEL[I.platform]} : ${num(rule.pct)} % du prix`}${feeVerified(R, I.platform) ? '' : ` (${UNVERIFIED})`}.`;
  const t = tableOf(R, I.table);
  const row = t?.rows.find(r => r.id === I.ship) || null;
  const ship = I.ship === 'none' ? 0 : I.ship === 'custom' ? (Number.isNaN(shipc) ? 0 : shipc) : row?.eur ?? 0;
  const out = box.querySelector('.tl-out');
  if (price == null || bad.length) {
    setHTML(out, html`<div class="summary tl-sum"><span class="hero num muted">—</span><span class="meta full">Indique un prix de vente pour voir ce qu’il te reste.</span></div>`);
  } else {
    const commission = fee(price, rule);
    const net = Math.round((price + buyer - commission - ship - pack) * 100) / 100;
    const costs = commission + ship + pack - buyer;
    const share = price > 0 ? (costs / price) * 100 : null;
    const tracked = R.fees?.cardmarket?.trackedOver;
    const warn = I.platform === 'cardmarket' && tracked && price > tracked.value && I.ship !== 'none' && row && !row.tracked
      ? html`<p class="tl-warn">Au-dessus de ${eur(tracked.value)}, Cardmarket demande un envoi suivi${tracked.verified ? '' : ` (${UNVERIFIED})`}.</p>` : '';
    setHTML(out, html`<div class="summary tl-sum"><span class="hero num">${eur(net)}</span><span class="meta full">Net reçu${share != null ? html` · <b>${pct(share).replace('+', '')}</b> du prix part en frais` : ''}</span></div>
<div class="group tl-lines">
<div class="row dl"><span class="k">Prix de vente</span><span class="v num">${eur(price)}</span></div>
${buyer ? html`<div class="row dl"><span class="k">Port payé par l’acheteur</span><span class="v num">+ ${eur(buyer)}</span></div>` : ''}
<div class="row dl"><span class="k">Commission</span><span class="v num">− ${eur(commission)}</span></div>
<div class="row dl"><span class="k">Envoi</span><span class="v num">− ${eur(ship)}${row && I.ship !== 'none' && I.ship !== 'custom' ? html`<small>${row.label}, tarif ${t.id}${row.verified ? '' : ` (${UNVERIFIED})`}</small>` : ''}</span></div>
${pack ? html`<div class="row dl"><span class="k">Emballage</span><span class="v num">− ${eur(pack)}</span></div>` : ''}
<div class="row dl tl-total"><span class="k">Net reçu</span><span class="v num">${eur(net)}</span></div>
</div>${warn}`);
  }
  const src = [F?.pct?.src && I.platform !== 'autre' ? `Commission : ${new URL(F.pct.src).hostname}` : '', t ? `envoi : La Poste, ${t.label.toLowerCase()} (en vigueur à partir du ${dateFr(t.from)})` : '', R.updated ? `vérifié le ${dateFr(R.updated)}` : ''].filter(Boolean);
  box.querySelector('.tl-src').textContent = src.length ? `${src.join(' · ')}. * tarif repris d’une source secondaire.` : '';
}

export default {
  title: 'Frais de vente',
  info: R => [
    'Ce qu’il te reste d’une vente : prix, plus le port payé par l’acheteur, moins la commission de la plateforme, l’envoi et l’emballage.',
    // chaque valeur non vérifiée de refs.json porte « taux indicatif, à vérifier » (SPEC-ETAPE1 §4.3)
    (() => {
      const mark = ok => (ok ? '' : ` (${UNVERIFIED})`);
      const cm = R?.fees?.cardmarket, tr = cm?.trackedOver;
      return `Commissions des vendeurs particuliers : Cardmarket ${num(feeRule(R, 'cardmarket')?.pct ?? 5)} % du prix des articles${mark(feeVerified(R, 'cardmarket'))} ; eBay${mark(feeVerified(R, 'ebay'))}, Vinted${mark(feeVerified(R, 'vinted'))} et Leboncoin${mark(feeVerified(R, 'leboncoin'))} ne prennent rien au vendeur particulier (l’acheteur paie des frais de service). Sur Cardmarket, l’envoi suivi est demandé au-dessus de ${eur(tr?.value ?? 25).replace(',00', '')}${mark(tr?.verified)}.`;
    })(),
    `Tarifs La Poste au guichet, vers la France : ${(R?.postage?.tables || []).map(t => `${t.id} (à partir du ${dateFr(t.from)})`).join(', ') || 'non chargés'}. Les tarifs 2027 s’appliquent à partir du 1er janvier 2027.`,
    'La part du prix qui part en frais compte la commission, l’envoi et l’emballage, moins le port payé par l’acheteur.',
  ],
  async render(b, ctx) {
    box = b;
    C = ctx;
    setHTML(box, form(ctx.R, ctx.inputs()));
    const f = box.querySelector('form');
    f.addEventListener('input', () => compute());
    f.addEventListener('change', () => compute());
    f.addEventListener('submit', e => e.preventDefault());
    box.addEventListener('click', e => {
      const b2 = e.target.closest('[data-table]');
      if (!b2) return;
      const E = f.elements;
      E.table.value = b2.dataset.table;
      for (const x of box.querySelectorAll('[data-table]')) x.setAttribute('aria-pressed', x === b2 ? 'true' : 'false');
      const cur = E.ship.value;
      setHTML(E.ship, shipOptions(tableOf(ctx.R, b2.dataset.table), cur));
      compute();
    });
    compute();
  },
};
