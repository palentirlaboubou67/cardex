// Un outil d'Investir (#/outil/frais | booster | fiscalite, SPEC-ETAPE1 §6) : la page charge les paramètres
// (data/invest/refs.json : squelette pendant le chargement, état hors ligne avec « Réessayer »), puis confie le corps à
// l'outil (js/views/outil/<id>.js). Avertissement en bas de chaque outil (SPEC-ETAPE1 §1.8). Un id inconnu montre
// « Outil introuvable » et un chemin vers la liste.
// Contrat d'un outil : { title, info(R) → [paragraphes], render(body, ctx) (une fois par affichage, R chargé),
//   resume?(), hide?() } ; ctx = { R, r (route), signal, inputs() (dernières saisies, prefs.toolInputs[id]),
//   save(obj) (les garde) }.
import { setBar } from '../core/appbar.js';
import { html, setHTML, delegate } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { infoSheet } from '../core/sheet.js';
import { MESSAGES } from '../core/net.js';
import { param, back } from '../core/router.js';
import * as prefs from '../state/prefs.js';
import { DISCLAIMER } from '../features/invest.js';
import { refs } from './investir/refs.js';
import frais from './outil/frais.js';
import booster from './outil/booster.js';
import fiscalite from './outil/fiscalite.js';

const TOOLS = { frais, booster, fiscalite };
let el = null, cur = null, R = null, lastR = null;

const known = id => Object.prototype.hasOwnProperty.call(TOOLS, id);
const discHTML = () => html`<p class="caption tl-disc">${DISCLAIMER}</p>`;

function inputsOf(id) {
  const all = prefs.get('toolInputs', {});
  const v = all && typeof all === 'object' ? all[id] : null;
  return v && typeof v === 'object' ? v : {};
}
let saveT = 0;
function saveInputs(id, obj) {
  clearTimeout(saveT);
  saveT = setTimeout(() => {
    const all = prefs.get('toolInputs', {}) || {};
    prefs.set('toolInputs', { ...all, [id]: obj });
  }, 300);
}

function bar(r, id) {
  const T = known(id) ? TOOLS[id] : null;
  const title = T ? T.title : 'Outil introuvable';
  setBar({ title, back: true, signal: r.signal,
    actions: [{ icon: 'info', label: 'À propos de cet écran', onClick: () => {
      const body = T ? T.info(R) : ['Cet outil n’existe pas. Les outils d’Investir : frais de vente, prix par booster et fiscalité.'];
      infoSheet(title, [...body, html`<p class="iv-disc">${DISCLAIMER}</p>`]);
    } }] });
}

async function render(r, id) {
  const T = TOOLS[id];
  if (!R) {
    setHTML(el, html`<div class="tl-body" aria-busy="true" data-content><div class="tl-sk"><span class="sk mk-sk-title"></span><span class="sk tl-sk-field"></span><span class="sk tl-sk-field"></span><span class="sk tl-sk-field s"></span></div></div>${discHTML()}`);
    try { R = await refs(); }
    catch (e) {
      if (r.signal.aborted) return;
      setHTML(el, html`<div class="empty" data-content><span class="ic">${icon('wifi-off')}</span><b>Outil indisponible</b><p>${MESSAGES[e.kind] || 'Connexion impossible'}. Les tarifs et les règles de cet outil s’afficheront dès que la connexion reviendra.</p><button type="button" class="btn" data-again>Réessayer</button></div>${discHTML()}`);
      return;
    }
    if (r.signal.aborted) return;
    if (!R) {                     // fichier absent (ancien déploiement) : l'outil tourne avec les valeurs par défaut
      R = { missing: true, fees: {}, postage: { tables: [] }, tax: {}, dac7: {}, livretA: { rates: [] }, cpi: { values: [] }, links: [] };
    }
  }
  setHTML(el, html`<div class="tl-body tl-${id}"></div>${discHTML()}`);
  cur = T;
  await T.render(el.querySelector('.tl-body'), { R, r, signal: r.signal, inputs: () => inputsOf(id), save: obj => saveInputs(id, obj) });
}

export default {
  mount(section) {
    el = section;
    el.classList.add('tl-view');
    // « Voir les outils » d'un outil introuvable : comme ←, vers la liste (parent posé par un lien profond)
    delegate(el, 'click', '[data-back]', () => back());
    delegate(el, 'click', '[data-again]', () => { if (lastR) render(lastR, param(lastR)); });
  },
  async show(r) {
    lastR = r;
    cur?.hide?.();
    cur = null;
    const id = param(r);
    bar(r, id);
    if (!known(id)) {
      // id inconnu (ancien lien, faute de frappe ; « constructor » n'est pas un outil) : « introuvable » et un chemin
      // vers la liste, comme Carte ou Produit
      setHTML(el, html`<div class="empty" data-content><span class="ic">${icon('calculator')}</span><b>Outil introuvable</b><p>Cet outil n’existe pas.</p><button type="button" class="btn" data-back>Voir les outils</button></div>${discHTML()}`);
      return;
    }
    await render(r, id);
  },
  resume(r) { lastR = r; cur?.resume?.(); },
  hide() { cur?.hide?.(); },
  onChange(events) { cur?.onChange?.(events); },
};
