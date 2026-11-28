// Paramètres d'Investir tenus à la main (data/invest/refs.json, SPEC-ETAPE1 §4.3) : taux du Livret A, indice des prix
// de l'INSEE, frais des plateformes, tarifs de La Poste, fiscalité, seuils DAC7. Chaque valeur porte sa source (src)
// et verified (vérifiée sur une source officielle ou non : l'interface dit alors « taux indicatif, à vérifier »).
// refs() → document nettoyé | null (fichier absent : ancien déploiement) ; rejette hors ligne sans copie (NetError),
// l'appel suivant réessaie. Les labels des plateformes (col.PLATFORMS) sont ici.
import { data, NetError } from '../../core/net.js';
import { val } from '../../features/invest.js';

export const PLATFORM_LABEL = {
  cardmarket: 'Cardmarket', ebay: 'eBay', vinted: 'Vinted', leboncoin: 'Leboncoin', 'main-propre': 'En main propre', autre: 'Autre',
};
export const UNVERIFIED = 'taux indicatif, à vérifier';

const fin = v => typeof v === 'number' && Number.isFinite(v);
const url = u => (typeof u === 'string' && /^https:\/\//.test(u) ? u : '');
const str = s => (typeof s === 'string' ? s : '');
const day = s => (typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : null);
// paramètre : { value, src, verified, note? } (un nombre seul est accepté, non vérifié)
const param = x => (fin(x) ? { value: x, src: '', verified: false, note: '' }
  : x && typeof x === 'object' && fin(x.value) ? { value: x.value, src: url(x.src), verified: x.verified === true, note: str(x.note), label: str(x.label) } : null);

function prep(j) {
  if (!j || typeof j !== 'object') return null;
  const rates = (Array.isArray(j.livretA?.rates) ? j.livretA.rates : [])
    .filter(r => day(r?.from) && fin(r?.pct)).map(r => ({ from: r.from, pct: r.pct, src: url(r.src), verified: r.verified === true }))
    .sort((a, b) => (a.from < b.from ? -1 : 1));
  const cpiV = (Array.isArray(j.cpi?.values) ? j.cpi.values : [])
    .filter(r => typeof r?.m === 'string' && /^\d{4}-\d{2}$/.test(r.m) && fin(r.v) && r.v > 0)
    .map(r => ({ m: r.m, v: r.v, src: url(r.src) || url(j.cpi.src), verified: r.verified ?? j.cpi.verified === true, provisional: r.provisional === true }))
    .sort((a, b) => (a.m < b.m ? -1 : 1));
  const fees = {};
  for (const [k, f] of Object.entries(j.fees || {})) {
    if (!f || typeof f !== 'object') continue;
    fees[k] = { label: str(f.label), pct: param(f.pct), fixed: param(f.fixed), min: param(f.min), note: str(f.note), src: url(f.src), verified: f.verified === true,
      trackedOver: param(f.trackedOver) };
  }
  const tables = (Array.isArray(j.postage?.tables) ? j.postage.tables : []).filter(t => day(t?.from) && Array.isArray(t.rows)).map(t => ({
    id: str(t.id) || t.from.slice(0, 4), label: str(t.label) || t.from.slice(0, 4), from: t.from, to: day(t.to), src: url(t.src), verified: t.verified === true,
    rows: t.rows.filter(r => r && typeof r.id === 'string' && fin(r.eur)).map(r => ({
      id: r.id, label: str(r.label) || r.id, eur: r.eur, tracked: r.tracked === true, group: str(r.group), max: fin(r.max) ? r.max : null,
      src: url(r.src) || url(t.src), verified: r.verified ?? t.verified === true })),
  })).sort((a, b) => (a.from < b.from ? -1 : 1));
  const T = j.tax || {};
  const tax = {
    threshold: param(T.threshold),
    forfait: { rate: param(T.forfait?.rate), crds: param(T.forfait?.crds) },
    plusValues: { ir: param(T.plusValues?.ir), ps: param(T.plusValues?.ps) },
    abattement: { perYear: param(T.abattement?.perYear), after: param(T.abattement?.after) },
  };
  const D = j.dac7 || {};
  const dac7 = { count: param(D.count), amount: param(D.amount), platforms: Array.isArray(D.platforms) ? D.platforms.filter(p => PLATFORM_LABEL[p]) : [],
    src: url(D.src), verified: D.verified === true };
  const links = (Array.isArray(j.links) ? j.links : []).filter(l => url(l?.url) && str(l.label)).map(l => ({ id: str(l.id), label: l.label, url: l.url, sub: str(l.sub) }));
  return {
    v: j.v, updated: day(j.updated),
    livretA: { rates, src: url(j.livretA?.src), verified: rates.length > 0 && rates.every(r => r.verified) },
    cpi: { label: str(j.cpi?.label), base: str(j.cpi?.base), baseLabel: str(j.cpi?.baseLabel), src: url(j.cpi?.src), seen: day(j.cpi?.seen), values: cpiV, verified: j.cpi?.verified === true },
    fees, postage: { tables, src: url(j.postage?.src) }, tax, dac7, links,
  };
}

let P = null;
export function refs() {
  P ??= data('data/invest/refs.json').then(prep, e => {
    if (e instanceof NetError && e.kind === 'notfound') return null;
    throw e;
  }).catch(e => { P = null; throw e; });
  return P;
}
export function _reset() { P = null; }

// ---------- lectures ----------
// indice d'un mois 'YYYY-MM' ; le mois manque (pas encore publié) : le dernier publié avant lui ; avant la série : null
export function cpiAt(R, m) {
  const V = R?.cpi?.values || [];
  let best = null;
  for (const x of V) { if (x.m <= m) best = x; else break; }
  return best;
}
export const cpiLast = R => { const V = R?.cpi?.values || []; return V.length ? V[V.length - 1] : null; };

// règle de frais d'une plateforme pour invest.fee() / netResale() : { pct, fixed, min } (nombres) ou null
export function feeRule(R, platform) {
  const f = R?.fees?.[platform];
  if (!f) return null;
  return { pct: val(f.pct) ?? 0, fixed: val(f.fixed) ?? 0, min: val(f.min) ?? 0 };
}
// la règle est-elle vérifiée sur la page d'aide de la plateforme ?
export const feeVerified = (R, platform) => { const f = R?.fees?.[platform]; return !!f && (f.pct?.verified ?? f.verified) === true; };

// table des tarifs postaux en vigueur à une date (la dernière commencée), ou la première si la date la précède
export function postageAt(R, d) {
  const T = R?.postage?.tables || [];
  let best = T[0] || null;
  for (const t of T) if (t.from <= d) best = t;
  return best;
}

// libellé de vérification d'un paramètre ('' si vérifié)
export const checkText = p => (p && p.verified ? '' : UNVERIFIED);
