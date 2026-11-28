// Calculs d'Investir (SPEC-ETAPE1 §5.2) : fonctions pures, sans accès au réseau ni au stockage, testées par
// tools/tests/invest_test.py. Les paramètres (taux du Livret A, indice des prix, frais, fiscalité) viennent de
// data/invest/refs.json (lu par js/views/investir/refs.js) et sont passés en argument.
// Dates 'YYYY-MM-DD' (lues à midi UTC : pas de décalage d'heure d'été) ; montants en euros ; taux renvoyés en
// fraction (0,1 = 10 %).
//
//   xirr(flows)                        taux annuel qui annule la valeur actuelle des flux [{ d, v }] (v < 0 : achat,
//                                      v > 0 : vente ou valeur du jour) ; null sans solution
//   annualized(value, cost, days)      (value / cost)^(365 / days) − 1 ; null si une entrée est invalide
//   livretA(flows, rates, until)       solde d'un Livret A qui aurait reçu les mêmes flux (v < 0 : versement, v > 0 :
//                                      retrait), intérêts par quinzaine, capitalisés au 31 décembre ; rates = [{ from, pct }]
//   deflate(value, cpiFrom, cpiTo)     value × cpiTo / cpiFrom : euros du mois de cpiFrom en euros du mois de cpiTo
//   netResale(value, feeRule, ship)    value − frais de la plateforme − envoi ; feeRule = { pct, fixed?, min? }
//   perBooster(product)                prix par booster (eur / nb) ; null si l'un manque
//   taxCompare({ price, cost, since, at, nature }, refs) → { exempt, forfait, plusValues, abattement, gain, years, … }
//   dac7(sales, year, refs)            par plateforme { count, total, reached }
//   DISCLAIMER                         avertissement exact (SPEC-ETAPE1 §1.8, apostrophes typographiques)

export const DISCLAIMER = 'Les cotes et évolutions affichées sont indicatives : elles viennent de ventes passées sur Cardmarket et ne '
  + 'préjugent pas des prix futurs. Les cartes et produits scellés ne sont pas des produits financiers : leur valeur peut '
  + 'baisser fortement et leur revente n’est jamais garantie. Cardex ne donne aucun conseil en investissement ni '
  + 'recommandation d’achat ou de vente ; les règles fiscales présentées sont générales, vérifie sur impots.gouv.fr ou '
  + 'auprès d’un professionnel.';

// ---------- dates ----------
const DAY = 86400000;
const DAY_RE = /^\d{4}-\d{2}-\d{2}$/;
const fin = v => typeof v === 'number' && Number.isFinite(v);
// 'YYYY-MM-DD' → ms (midi UTC) ; null si la date n'existe pas
export function dayMs(s) {
  if (typeof s !== 'string' || !DAY_RE.test(s)) return null;
  const t = Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10), 12);
  return new Date(t).toISOString().slice(0, 10) === s ? t : null;
}
const iso = t => new Date(t).toISOString().slice(0, 10);
// jours entre deux dates (b − a)
export const days = (a, b) => { const x = dayMs(a), y = dayMs(b); return x == null || y == null ? null : Math.round((y - x) / DAY); };
// années pleines de détention entre deux dates (anniversaires passés)
export function fullYears(a, b) {
  if (dayMs(a) == null || dayMs(b) == null || b < a) return null;
  let y = +b.slice(0, 4) - +a.slice(0, 4);
  if (b.slice(5) < a.slice(5)) y--;
  return Math.max(0, y);
}
const round2 = v => Math.round(v * 100) / 100;

// valeur d'un paramètre de refs.json : { value, src, verified } ou un nombre
export const val = x => (fin(x) ? x : x && typeof x === 'object' && fin(x.value) ? x.value : null);

// ---------- TRI (taux annuel interne, méthode XIRR) ----------
// flows : [{ d: 'YYYY-MM-DD', v: euros }] ; au moins un flux négatif et un positif. Résolution : Newton, puis
// dichotomie sur ]−100 %, +∞[ si Newton ne converge pas. → fraction (0,1 = 10 % par an) ou null.
export function xirr(flows) {
  const F = (Array.isArray(flows) ? flows : []).map(f => ({ t: dayMs(f?.d), v: f?.v })).filter(f => f.t != null && fin(f.v) && f.v !== 0);
  if (!F.some(f => f.v < 0) || !F.some(f => f.v > 0)) return null;
  const t0 = Math.min(...F.map(f => f.t));
  const Y = F.map(f => ({ y: (f.t - t0) / (365 * DAY), v: f.v }));
  const npv = r => Y.reduce((s, f) => s + f.v / (1 + r) ** f.y, 0);
  const dnpv = r => Y.reduce((s, f) => s - (f.y * f.v) / (1 + r) ** (f.y + 1), 0);
  const tol = 1e-9 * Y.reduce((s, x) => s + Math.abs(x.v), 0);
  let r = 0.1;
  for (let i = 0; i < 80; i++) {
    const f = npv(r), d = dnpv(r);
    if (!fin(f) || !fin(d) || d === 0) break;
    const n = r - f / d;
    if (!fin(n) || n <= -1) break;
    if (Math.abs(n - r) < 1e-12) { if (Math.abs(npv(n)) <= tol) return n; break; }
    r = n;
  }
  // dichotomie : un intervalle où la valeur actuelle change de signe
  let lo = -0.999999, hi = 1, flo = npv(lo), fhi = npv(hi);
  for (let i = 0; i < 60 && fin(fhi) && Math.sign(flo) === Math.sign(fhi); i++) { hi *= 2; fhi = npv(hi); }
  if (!fin(flo) || !fin(fhi) || Math.sign(flo) === Math.sign(fhi)) return null;
  for (let i = 0; i < 200; i++) {
    const m = (lo + hi) / 2, fm = npv(m);
    if (Math.sign(fm) === Math.sign(flo)) { lo = m; flo = fm; } else hi = m;
    if (hi - lo < 1e-12) break;
  }
  return (lo + hi) / 2;
}

// évolution annualisée : (value / cost)^(365 / days) − 1 → fraction ; null si cost ≤ 0, value < 0 ou days ≤ 0
export function annualized(value, cost, days) {
  if (!fin(value) || !fin(cost) || !fin(days) || cost <= 0 || value < 0 || days <= 0) return null;
  return (value / cost) ** (365 / days) - 1;
}

// ---------- Livret A ----------
// Règles (service-public.fr F2365) : intérêts calculés par quinzaine (du 1er au 15, du 16 à la fin du mois) ; un
// versement rapporte à partir du 1er ou du 16 qui suit ; un retrait cesse de rapporter au début de la quinzaine où il
// est fait ; les intérêts de l'année sont ajoutés au solde le 31 décembre. Taux annuel / 24 par quinzaine.
// flows : [{ d, v }] (v < 0 : argent versé, v > 0 : argent retiré, même convention que xirr) ;
// rates : [{ from: 'YYYY-MM-DD', pct: 1.7 }] (taux en vigueur à partir de from) ; until : date de lecture du solde.
// → solde au centime (intérêts des quinzaines terminées compris), ou null si une date précède le premier taux.
const qStart = t => { const d = new Date(t); return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() >= 16 ? 16 : 1, 12); };
const qNext = t => { const d = new Date(t); return d.getUTCDate() >= 16 ? Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1, 12) : Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 16, 12); };
export function livretA(flows, rates, until) {
  const end = dayMs(until);
  const R = (Array.isArray(rates) ? rates : []).map(r => ({ t: dayMs(r?.from), p: val(r?.pct) }))
    .filter(r => r.t != null && r.p != null).sort((a, b) => a.t - b.t);
  if (end == null || !R.length) return null;
  const moves = [];
  for (const f of Array.isArray(flows) ? flows : []) {
    const t = dayMs(f?.d);
    if (t == null || !fin(f?.v) || f.v === 0 || t > end) continue;
    if (t < R[0].t) return null;
    // versement : quinzaine suivante ; retrait : début de la quinzaine du retrait
    moves.push({ t: f.v < 0 ? qNext(t) : qStart(t), a: -f.v });
  }
  if (!moves.length) return 0;
  moves.sort((a, b) => a.t - b.t);
  const stop = qStart(end);               // lecture au jour `until` : comme un retrait de tout le solde
  let bal = 0, acc = 0, i = 0, ri = 0;
  let q = moves[0].t;
  while (q < stop) {
    while (i < moves.length && moves[i].t <= q) bal += moves[i++].a;
    while (ri + 1 < R.length && R[ri + 1].t <= q) ri++;
    acc += (Math.max(0, bal) * R[ri].p) / 100 / 24;
    const n = qNext(q);
    if (new Date(n).getUTCFullYear() !== new Date(q).getUTCFullYear()) { bal += acc; acc = 0; }   // 31 décembre
    q = n;
  }
  // mouvements de la quinzaine en cours, et versements trop récents pour rapporter (leur quinzaine de départ tombe
  // après `until`) : comptés sans intérêts — tous les flux gardés sont datés au plus tard de `until`
  while (i < moves.length) bal += moves[i++].a;
  return round2(bal + acc);
}

// ---------- inflation ----------
// value × cpiTo / cpiFrom : un montant en euros du mois de cpiFrom, exprimé en euros du mois de cpiTo.
// (deflate(valeurDuJour, ipcDuJour, ipcAchat) donne la valeur du jour en euros du mois d'achat.)
export function deflate(value, cpiFrom, cpiTo) {
  if (!fin(value) || !fin(cpiFrom) || !fin(cpiTo) || cpiFrom <= 0 || cpiTo <= 0) return null;
  return (value * cpiTo) / cpiFrom;
}

// ---------- revente ----------
// feeRule = { pct (% du prix), fixed? (€ par vente), min? (€ au moins) } ou null (aucun frais) ; ship = envoi payé
// par le vendeur. → montant net (peut être négatif)
export function fee(value, feeRule) {
  if (!fin(value)) return null;
  if (!feeRule) return 0;
  const pct = val(feeRule.pct) ?? 0, fixed = val(feeRule.fixed) ?? 0, min = val(feeRule.min) ?? 0;
  return round2(Math.max(min, (value * pct) / 100 + fixed));
}
export function netResale(value, feeRule, ship = 0) {
  if (!fin(value)) return null;
  const s = fin(ship) ? ship : 0;
  return round2(value - fee(value, feeRule) - s);
}

// prix par booster d'un produit scellé ({ eur, nb } de js/data/sealed.js) ; null sans prix ou sans nombre de boosters
export function perBooster(product) {
  const eur = product?.eur, nb = product?.nb;
  return fin(eur) && eur > 0 && Number.isInteger(nb) && nb > 0 ? eur / nb : null;
}

// ---------- fiscalité (France, particulier) ----------
// refs = data/invest/refs.json (ou { tax: … }) ; tax = { threshold, forfait: { rate, crds }, plusValues: { ir, ps },
// abattement: { perYear, after } } (valeurs { value, src, verified } ou nombres).
// nature 'collection' : taxe forfaitaire (6 % + CRDS 0,5 % du prix), ou sur option le régime des plus-values si le
// prix d'achat est connu ; nature 'meuble' : régime des plus-values seulement. Exonération si prix ≤ seuil (5 000 €).
// Plus-values : (prix − coût) × (1 − abattement) × (impôt + prélèvements sociaux) ; abattement de 5 % par année pleine
// au-delà de la 2e (100 % après 22 ans) ; une moins-value n'est pas imposée (ni déductible).
// → { exempt, forfait (€ | null), plusValues (€ | null), abattement (fraction), gain (€ | null), years (| null),
//     threshold, forfaitRate (%), pvRate (%) }
export function taxCompare({ price, cost = null, since = null, at = null, nature = 'collection' } = {}, refs = {}) {
  const T = refs?.tax || refs || {};
  const threshold = val(T.threshold) ?? 5000;
  const fRate = (val(T.forfait?.rate) ?? 6) + (val(T.forfait?.crds) ?? 0.5);
  const pvRate = (val(T.plusValues?.ir) ?? 19) + (val(T.plusValues?.ps) ?? 17.2);
  const per = val(T.abattement?.perYear) ?? 5, after = val(T.abattement?.after) ?? 2;
  const out = { exempt: false, forfait: null, plusValues: null, abattement: 0, gain: null, years: null, threshold, forfaitRate: fRate, pvRate };
  if (!fin(price) || price < 0) return out;
  const years = since && at ? fullYears(since, at) : null;
  out.years = years;
  out.abattement = years == null ? 0 : Math.min(1, Math.max(0, years - after) * per / 100);
  out.gain = fin(cost) && cost >= 0 ? round2(price - cost) : null;
  if (price <= threshold) {
    out.exempt = true;
    out.forfait = nature === 'collection' ? 0 : null;
    out.plusValues = out.gain == null ? null : 0;
    return out;
  }
  if (nature === 'collection') out.forfait = round2((price * fRate) / 100);
  if (out.gain != null) out.plusValues = out.gain <= 0 ? 0 : round2((out.gain * (1 - out.abattement) * pvRate) / 100);
  return out;
}

// ---------- DAC7 ----------
// Une plateforme déclare au fisc un vendeur qui a fait au moins 30 ventes, ou reçu plus de 2 000 €, dans l'année
// (BOFiP). refs.dac7 = { count, amount, platforms: [ids] }. Une vente du journal = une transaction ; montant = prix
// reçu moins les frais retenus par la plateforme (« contrepartie » de la directive). Les ventes en main propre ou
// « autre » ne passent par aucune plateforme : elles ne sont pas comptées.
// → { cardmarket: { count, total, reached }, ebay: …, … } (une clé par plateforme de refs.dac7.platforms)
export function dac7(sales, year, refs = {}) {
  const D = refs?.dac7 || refs || {};
  const maxCount = val(D.count) ?? 30, maxAmount = val(D.amount) ?? 2000;
  const platforms = Array.isArray(D.platforms) ? D.platforms : ['cardmarket', 'ebay', 'vinted', 'leboncoin'];
  const y = String(year);
  const out = {};
  for (const p of platforms) out[p] = { count: 0, total: 0, reached: false };
  for (const s of Array.isArray(sales) ? sales : []) {
    if (!s || !out[s.platform] || typeof s.at !== 'string' || s.at.slice(0, 4) !== y || !fin(s.price)) continue;
    const o = out[s.platform];
    o.count++;
    o.total += s.price - (fin(s.fees) ? s.fees : 0);
  }
  for (const o of Object.values(out)) { o.total = round2(o.total); o.reached = o.count >= maxCount || o.total > maxAmount; }
  return out;
}

// date du jour (heure locale) 'YYYY-MM-DD' ; pour les vues (pas les calculs)
export const todayLocal = () => { const t = new Date(); return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')}`; };
export { iso as isoDay };
