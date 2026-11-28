// Un outil d'Investir (#/outil/frais | booster | fiscalite) : calculateurs construits par INV (SPEC-ETAPE1 §6).
// Écran provisoire de la phase A : état vide « Bientôt disponible » (« Outil introuvable » pour un id inconnu),
// avertissement en bas (SPEC-ETAPE1 §1.8).
import { setBar } from '../core/appbar.js';
import { html, setHTML, delegate } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { infoSheet } from '../core/sheet.js';
import { param, back } from '../core/router.js';
import { DISCLAIMER } from './investir/outils.js';

const TOOLS = { frais: 'Frais de vente', booster: 'Prix par booster', fiscalite: 'Fiscalité' };
let el = null;

export default {
  mount(section) {
    el = section;
    // « Voir les outils » d'un outil introuvable : comme ←, vers la liste (parent posé par un lien profond)
    delegate(el, 'click', '[data-back]', () => back());
  },
  async show(r) {
    const id = param(r);
    // id inconnu (ancien lien, faute de frappe ; « constructor » n'est pas un outil) : « introuvable » et un chemin
    // vers la liste, comme Carte ou Produit
    const known = Object.prototype.hasOwnProperty.call(TOOLS, id);
    const title = known ? TOOLS[id] : 'Outil introuvable';
    const intro = known ? 'Cet outil arrive bientôt.' : 'Cet outil n’existe pas. Les outils d’Investir : frais de vente, prix par booster et fiscalité.';
    setBar({ title, back: true, signal: r.signal,
      actions: [{ icon: 'info', label: 'À propos de cet écran', onClick: () => infoSheet(title, [intro, DISCLAIMER]) }] });
    const box = known
      ? html`<b>Bientôt disponible</b><p>Ce calculateur arrive bientôt.</p>`
      : html`<b>Outil introuvable</b><p>Cet outil n’existe pas.</p><button type="button" class="btn" data-back>Voir les outils</button>`;
    setHTML(el, html`<div class="empty" data-content><span class="ic">${icon('calculator')}</span>${box}</div><p class="caption tl-disc">${DISCLAIMER}</p>`);
  },
  hide() {},
  onChange() {},
};
