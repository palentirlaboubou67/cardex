// Outil « Prix par booster » (#/outil/booster?serie=<id>, SPEC-ETAPE1 §6) : une extension → ses produits
// internationaux (l === 'int') dont le nombre de boosters est connu, avec la cote (tendance Cardmarket), le nombre de
// boosters, le prix par booster et le multiple du prix constaté en magasin pour ce type de produit
// (data/refs/prix.json, prixRefs().kinds[refKey(p)].constate ; aucun pour les demi-displays). Triés par prix par
// booster. Dernière extension choisie : prefs.toolInputs.booster.
import { html, raw, setHTML } from '../../core/dom.js';
import { eur, num, dateFr, nbsp } from '../../core/format.js';
import { icon } from '../../core/icons.js';
import { setParams } from '../../core/router.js';
import { MESSAGES } from '../../core/net.js';
import * as catalog from '../../data/catalog.js';
import * as sealed from '../../data/sealed.js';
import { perBooster } from '../../features/invest.js';
import { pimgHTML, ready as ptileReady } from '../ptile.js';

let box = null, C = null, sets = null, refsP = null, serie = '';
const x2 = v => nbsp(v.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));

// extensions qui ont au moins un produit international avec un nombre de boosters et une cote
function setsWithData(db, cat) {
  const by = new Map();
  for (const p of db.products) {
    if (p.l !== 'int' || !p.sid || p.k === 'case' || perBooster(p) == null) continue;
    by.set(p.sid, (by.get(p.sid) || 0) + 1);
  }
  const out = [];
  for (const s of cat.sets) if (by.has(s.id)) out.push({ id: s.id, name: s.name, bloc: s.bloc, date: s.date, n: by.get(s.id) });
  const blocs = new Map(cat.blocs.map(b => [b.id, b.name]));
  return { list: out, blocs };
}

function productsOf(db, sid) {
  return db.products.filter(p => p.sid === sid && p.l === 'int' && p.k !== 'case' && perBooster(p) != null)
    .map(p => ({ p, per: perBooster(p) })).sort((a, b) => a.per - b.per || a.p.eur - b.p.eur);
}

function pickerHTML() {
  const groups = new Map();
  for (const s of sets.list) { if (!groups.has(s.bloc)) groups.set(s.bloc, []); groups.get(s.bloc).push(s); }
  return html`<label class="field tl-set">Extension<select name="serie">${[...groups].map(([b, list]) => html`<optgroup label="${sets.blocs.get(b) || b}">${
    list.map(s => html`<option value="${s.id}"${s.id === serie ? raw(' selected') : ''}>${s.name}</option>`)}</optgroup>`)}</select></label>`;
}

function rowHTML({ p, per }, refs) {
  const k = sealed.refKey(p);
  const ref = refs?.kinds?.[k]?.constate || null;
  const mult = ref ? p.eur / ref.eur : null;
  // nom sans l'extension (déjà choisie) : « Mini Tin – 151 (Mew) » → « Mini Tin (Mew) »
  const { type, name } = sealed.split(p);
  const rest = name.replace(p.set, '').replace(/^[\s–-]+|[\s–-]+$/g, '').trim();
  const kind = rest ? `${type} ${rest}` : type;
  const refTxt = ref ? `${ref.approx ? 'environ ' : ''}${eur(ref.eur)}` : '';
  const label = [p.fr, `${num(p.nb)} boosters`, `cote ${eur(p.eur)}`, `${eur(per)} par booster`, mult != null ? `${x2(mult)} fois le prix constaté (${refTxt})` : ''].filter(Boolean).join(', ');
  return html`<a class="row mk-prow tl-brow" href="#/produit/${p.id}" aria-label="${label}"><span class="sq">${pimgHTML(p)}</span><span class="body"><span class="t">${kind}</span><span class="s"><span>${num(p.nb)} booster${p.nb > 1 ? 's' : ''} · cote ${eur(p.eur)}</span></span>${
    mult != null ? html`<span class="s mk-note"><span>×${x2(mult)} le prix constaté (${refTxt})</span></span>` : ''}</span><span class="end"><span class="price">${eur(per)}</span><span class="tl-unit">par booster</span></span></a>`;
}

// sources des prix constatés réellement utilisés par la liste (SPEC-ETAPE1 §1.8 : chaque chiffre dit sa date et sa
// source) ; un type peut venir d'une autre source que les autres (display : boutique spécialisée)
const KIND_PL = { booster: 'boosters', tripack: 'tripacks', bundle: 'bundles', etb: 'Coffrets Dresseur d’élite', box: 'displays', halfbox: 'demi-displays' };
function refsCaption(rows, refs) {
  const by = new Map();
  for (const { p } of rows) {
    const k = sealed.refKey(p), c = refs?.kinds?.[k]?.constate;
    if (!c) continue;
    const key = `${c.src?.name}|${c.where}|${c.date}|${c.basisName}`;
    if (!by.has(key)) by.set(key, { c, kinds: [] });
    const g = by.get(key);
    const l = KIND_PL[k] || k;
    if (!g.kinds.includes(l)) g.kinds.push(l);
  }
  const list = a => (a.length > 1 ? `${a.slice(0, -1).join(', ')} et ${a[a.length - 1]}` : a[0]);
  return [...by.values()].map(({ c, kinds }) => `Prix constaté des ${list(kinds)}${c.basisName ? ` pour ${c.basisName}` : ''}, relevé le ${dateFr(c.date)} : ${c.where || 'en magasin'} (source : ${c.src?.name || 'non précisée'}). `).join('');
}

async function list() {
  const db = sealed.loaded();
  const out = box.querySelector('.tl-blist');
  const rows = productsOf(db, serie);
  const s = sets.list.find(x => x.id === serie);
  let refs = null;
  try { refs = await (refsP ??= sealed.prixRefs()); } catch { refsP = null; }
  if (!out.isConnected) return;
  if (!rows.length) {
    setHTML(out, html`<div class="empty"><span class="ic">${icon('box')}</span><b>Aucun produit comparable</b><p>Aucun produit de cette extension n’a de nombre de boosters connu.</p></div>`);
    return;
  }
  setHTML(out, html`<p class="tl-bsum">${s?.name || ''} · ${rows.length} produit${rows.length > 1 ? 's' : ''}, du moins cher au plus cher par booster</p>
<div class="group mk-list tl-blist-g">${rows.map(r => rowHTML(r, refs))}</div>
<p class="caption">${refsCaption(rows, refs)}Cotes Cardmarket (tendance) du ${dateFr(db.priceDate)}, produits internationaux seulement ; le multiple compare la cote au prix constaté du même type de produit (connu pour les boosters, tripacks, bundles, Coffrets Dresseur d’élite et displays).</p>`);
}

function choose(id) {
  if (id === serie || !sets.list.some(s => s.id === id)) return;
  serie = id;
  setParams({ serie: id });
  C.save({ serie: id });
  list();
}

export default {
  title: 'Prix par booster',
  info: () => [
    'Pour chaque produit d’une extension : sa cote Cardmarket (tendance) divisée par le nombre de boosters qu’il contient (display 36, demi-display 18, Coffret Dresseur d’élite 9, bundle 6, tripack 3…).',
    'Seuls les produits internationaux dont le nombre de boosters est connu sont comparés ; les cartons et les produits japonais sont écartés.',
    '« × le prix constaté » : la cote divisée par le prix relevé en magasin pour le même type de produit lors de la dernière sortie (data/refs/prix.json). Un demi-display n’a pas de prix constaté : il n’est vendu qu’en boutique spécialisée.',
    'Le prix par booster ne dit rien du contenu : les cartes promo, les accessoires et les cartes à l’intérieur changent d’un produit à l’autre.',
  ],
  async render(b, ctx) {
    box = b;
    C = ctx;
    setHTML(box, html`<div class="tl-bpick"></div><div class="tl-blist" data-content><div class="group">${Array.from({ length: 5 }, () => html`<span class="row sk-row"><span class="sk-a"></span><span class="body"><span class="sk-t"></span><span class="sk-s"></span></span></span>`)}</div></div>`);
    let db, cat;
    try { [db, cat] = await Promise.all([sealed.load(), catalog.sets(), ptileReady()]); }
    catch (e) {
      if (ctx.signal.aborted) return;
      setHTML(box, html`<div class="empty" data-content><span class="ic">${icon('wifi-off')}</span><b>Catalogue indisponible</b><p>${MESSAGES[e.kind] || 'Connexion impossible'}. Les produits s’afficheront dès que la connexion reviendra.</p><button type="button" class="btn" data-again>Réessayer</button></div>`);
      return;
    }
    if (ctx.signal.aborted) return;
    sets = setsWithData(db, cat);
    if (!sets.list.length) {
      setHTML(box, html`<div class="empty" data-content><span class="ic">${icon('box')}</span><b>Aucun produit comparable</b><p>Le catalogue n’a pas encore de produits avec un nombre de boosters connu.</p></div>`);
      return;
    }
    const want = ctx.r.q.get('serie') || ctx.inputs().serie;
    serie = sets.list.some(s => s.id === want) ? want : sets.list[0].id;
    // extension par défaut (dernière choisie, sinon la plus récente) : l'adresse ne change qu'au choix de la personne
    if (ctx.r.q.get('serie') && ctx.r.q.get('serie') !== serie) setParams({ serie: null });
    setHTML(box.querySelector('.tl-bpick'), pickerHTML());
    box.querySelector('select[name="serie"]').addEventListener('change', e => choose(e.target.value));
    await list();
  },
};
