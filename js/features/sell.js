// « J'ai vendu » (SPEC-ETAPE1 §5.2) : feuille de saisie d'une vente, partagée par la fiche produit (ACH) et le
// portefeuille (INV).
//   openSellSheet({ kind: 'sealed' | 'card', ref, name, maxQty, unitCost, finish? }) → Promise<id de la vente | null>
//   (null : feuille fermée sans vente, ou entrée invalide). Jamais de rejet.
// Scellé : col.sellSealed (quantité possédée baissée, coût des exemplaires vendus et date d'achat reportés sur la vente,
// une seule écriture). Carte : la vente est ajoutée au journal (col.saleAdd) et la quantité de la finition baisse
// (col.setQty), dans la même microtâche. Toast « Vente enregistrée » avec « Annuler » (tout est remis comme avant).
// La quantité est bornée à ce qui est possédé au moment de l'enregistrement (maxQty peut dater) ; les erreurs du
// stockage (RangeError, TypeError) sont affichées dans la feuille, jamais levées.
import { html, raw } from '../core/dom.js';
import { eur, eurDelta, pct, num } from '../core/format.js';
import { openSheet } from '../core/sheet.js';
import { toast } from '../core/toast.js';
import * as col from '../state/collection.js';
import * as prefs from '../state/prefs.js';
import { fee, todayLocal } from './invest.js';
import { refs, feeRule, feeVerified, PLATFORM_LABEL, UNVERIFIED } from '../views/investir/refs.js';

const FIELD_MSG = {
  qty: 'Indique une quantité valide.', price: 'Indique un prix de vente valide (ex. 180,00).', fees: 'Indique des frais valides, ou laisse vide.',
  ship: 'Indique un coût d’envoi valide, ou laisse vide.', at: 'Indique une date de vente valide.',
};

// « 12,50 » → 12.5 ; '' → def ; invalide → NaN
export function parseEur(s, def = null) {
  const t = String(s ?? '').replace(/[\s  €]/g, '').replace(',', '.');
  if (t === '') return def;
  if (!/^\d+(\.\d{0,2})?$/.test(t)) return NaN;
  const n = Number(t);
  return Number.isFinite(n) && n < 1e7 ? n : NaN;
}
const cents = v => (v == null ? '' : (Math.round(v * 100) / 100).toFixed(2).replace('.', ','));

function owned(kind, ref, finish) {
  if (kind === 'sealed') return col.sealedGet(ref)?.qty || 0;
  return col.qtyOf(ref, finish) || 0;
}

// styles de la feuille (css/views/investir.css) : aussi sur la fiche produit, qui ne charge pas cette feuille
function ensureCss() {
  const href = 'css/views/investir.css';
  if (document.querySelector(`link[rel="stylesheet"][href="${href}"]`)) return;
  document.head.appendChild(Object.assign(document.createElement('link'), { rel: 'stylesheet', href }));
}

export function openSellSheet({ kind, ref, name = '', maxQty, unitCost = null, finish = null } = {}) {
  // entrée de l'appelant
  const bad = kind !== 'sealed' && kind !== 'card' ? 'kind'
    : ref == null || ref === '' ? 'ref'
    : kind === 'card' && !col.FINISHES.includes(finish) ? 'finish'
    : maxQty != null && !(Number.isInteger(maxQty) && maxQty >= 1) ? 'maxQty' : '';
  if (bad) { console.warn(`openSellSheet : entrée invalide (${bad})`); return Promise.resolve(null); }
  const have = owned(kind, ref, finish);
  if (!have) {
    toast(kind === 'sealed' ? 'Ce produit n’est plus dans ton scellé' : 'Cette carte n’est plus dans ta collection');
    return Promise.resolve(null);
  }
  const max = Math.min(maxQty ?? have, have);
  const unit = typeof unitCost === 'number' && Number.isFinite(unitCost) && unitCost >= 0 ? unitCost : null;
  const last = prefs.get('toolInputs', {})?.sell || {};
  const plat0 = col.PLATFORMS.includes(last.platform) ? last.platform : 'cardmarket';
  const today = todayLocal();
  let R = null;

  ensureCss();
  return new Promise(resolve => {
    let saleId = null;
    const body = html`<form class="form mk-oform sl-form" novalidate>
<p class="sl-what"><b>${name || 'Produit'}</b><span>${[`Tu en as ${num(have)}`, unit != null ? `acheté ${eur(unit)} l’unité` : 'prix d’achat non renseigné'].join(' · ')}</span></p>
<div class="two"><label class="field">Quantité vendue<input name="qty" type="number" inputmode="numeric" min="1" max="${max}" step="1" value="1" required aria-describedby="sl-qmax"></label>
<label class="field">Prix de vente total<input name="price" type="text" inputmode="decimal" autocomplete="off" placeholder="ex. 180,00" required aria-describedby="sl-phint"></label></div>
<p class="mk-fhint sl-hint" id="sl-qmax">${max > 1 ? `De 1 à ${num(max)}.` : 'Un seul exemplaire.'}</p>
<p class="mk-fhint sl-hint" id="sl-phint">Ce que l’acheteur a payé pour les articles, sans les frais de port qu’il t’a réglés.</p>
<label class="field">Plateforme<select name="platform">${col.PLATFORMS.map(p => html`<option value="${p}"${p === plat0 ? raw(' selected') : ''}>${PLATFORM_LABEL[p] || p}</option>`)}</select></label>
<div class="two"><label class="field">Frais de la plateforme<input name="fees" type="text" inputmode="decimal" autocomplete="off" placeholder="0,00" aria-describedby="sl-fhint"></label>
<label class="field">Envoi payé par toi<input name="ship" type="text" inputmode="decimal" autocomplete="off" placeholder="0,00"></label></div>
<p class="mk-fhint sl-hint" id="sl-fhint"></p>
<label class="field">Vendu le<input name="at" type="date" value="${today}" max="${today}" required></label>
<p class="sl-sum" aria-live="polite"></p>
<p class="mk-ferr sl-err" role="alert" hidden></p>
<button type="submit" class="btn primary block">Enregistrer la vente</button>
</form>`;
    const s = openSheet({ title: 'J’ai vendu', body, onClose: () => resolve(saleId) });
    const form = s.el.querySelector('form');
    const F = form.elements;
    const err = form.querySelector('.sl-err'), sum = form.querySelector('.sl-sum'), fh = form.querySelector('#sl-fhint');
    let feesTouched = false;

    const fail = (msg, input) => {
      err.textContent = msg;
      err.hidden = false;
      if (input) { input.setAttribute('aria-invalid', 'true'); input.focus(); }
    };
    // frais estimés d'après la règle de la plateforme (tant que la personne n'a pas tapé les siens)
    const estimate = () => {
      const p = F.platform.value, price = parseEur(F.price.value);
      const rule = R ? feeRule(R, p) : null;
      const f = R?.fees?.[p];
      fh.textContent = !R ? '' : f
        ? `${f.note || (rule && rule.pct ? `${PLATFORM_LABEL[p]} : ${num(rule.pct)} % du prix des articles` : `${PLATFORM_LABEL[p]} : pas de commission pour le vendeur`)}${feeVerified(R, p) ? '' : ` (${UNVERIFIED})`}.`
        : '';
      if (!feesTouched) F.fees.value = rule && Number.isFinite(price) && price != null && (rule.pct || rule.fixed) ? cents(fee(price, rule)) : '';
    };
    const summary = () => {
      const qty = Number(F.qty.value), price = parseEur(F.price.value), fees = parseEur(F.fees.value, 0), ship = parseEur(F.ship.value, 0);
      if (!Number.isInteger(qty) || qty < 1 || !Number.isFinite(price) || price == null || !Number.isFinite(fees) || !Number.isFinite(ship)) { sum.textContent = ''; return; }
      const net = price - fees - ship;
      const cost = unit != null && qty <= max ? unit * qty : null;
      sum.textContent = [`Net reçu ${eur(net)}`, cost != null ? `évolution ${eurDelta(net - cost)}${cost > 0 ? ` (${pct(((net - cost) / cost) * 100)})` : ''}` : ''].filter(Boolean).join(' · ');
    };
    refs().then(r => { R = r; if (form.isConnected) { estimate(); summary(); } }).catch(() => {});

    form.addEventListener('input', e => {
      e.target.removeAttribute?.('aria-invalid');
      err.hidden = true;
      if (e.target === F.fees) feesTouched = F.fees.value.trim() !== '';
      if (e.target === F.price || e.target === F.platform) estimate();
      summary();
    });
    form.addEventListener('change', e => { if (e.target === F.platform) { estimate(); summary(); } });

    form.addEventListener('submit', async e => {
      e.preventDefault();
      // vente déjà enregistrée (double appui, Entrée répétée pendant la fermeture) : une seule vente par feuille
      if (saleId != null) return;
      for (const i of form.querySelectorAll('[aria-invalid]')) i.removeAttribute('aria-invalid');
      err.hidden = true;
      const qty = Number(F.qty.value);
      const now = owned(kind, ref, finish);
      const lim = Math.min(max, now);
      if (!Number.isInteger(qty) || qty < 1) return fail('Indique une quantité entière, au moins 1.', F.qty);
      if (qty > lim) return fail(lim > 0 ? `Tu n’en as que ${num(lim)}.` : 'Tu n’en as plus.', F.qty);
      const price = parseEur(F.price.value);
      if (price == null || !Number.isFinite(price)) return fail(FIELD_MSG.price, F.price);
      const fees = parseEur(F.fees.value, 0);
      if (!Number.isFinite(fees)) return fail(FIELD_MSG.fees, F.fees);
      const ship = parseEur(F.ship.value, 0);
      if (!Number.isFinite(ship)) return fail(FIELD_MSG.ship, F.ship);
      const at = F.at.value;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(at) || at > today || at < '1990-01-01') return fail(at > today ? 'La date de vente ne peut pas être dans le futur.' : FIELD_MSG.at, F.at);
      const platform = col.PLATFORMS.includes(F.platform.value) ? F.platform.value : 'autre';
      let undo = null;
      try {
        if (kind === 'sealed') {
          const prev = { ...col.sealedGet(ref) };
          saleId = col.sellSealed(ref, { qty, price, fees, ship, platform, at, name });
          undo = () => { col.saleDel(saleId); col.sealedSet(ref, prev); };
        } else {
          const rec = col.get(ref);
          const before = col.qtyOf(ref, finish);
          saleId = col.saleAdd({ kind: 'card', ref, finish, name, qty, price, fees, ship, platform, at, cost: unit != null ? Math.round(unit * qty * 100) / 100 : null });
          col.setQty(rec, finish, before - qty);
          undo = () => { col.saleDel(saleId); col.setQty(rec, finish, before); };
        }
      } catch (x) {
        saleId = null;
        const field = /\((\w+)\)/.exec(x?.message || '')?.[1];
        return fail(FIELD_MSG[field] || (x instanceof RangeError ? x.message : 'La vente n’a pas pu être enregistrée.'), F[field] || null);
      }
      try { prefs.set('toolInputs', { ...(prefs.get('toolInputs', {}) || {}), sell: { platform } }); } catch { /* préférence seulement */ }
      const id = saleId;
      await s.close();
      toast(qty > 1 ? `Vente de ${num(qty)} exemplaires enregistrée` : 'Vente enregistrée', {
        action: 'Annuler', onAction: () => { try { undo(); } catch (x) { console.error(x); } },
      });
      return id;
    });
  });
}
