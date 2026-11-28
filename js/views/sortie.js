// Fiche d'une sortie (#/sortie/:id) : dates, produits, prix public, sources (construite par CAL, SPEC-ETAPE1 §6).
// Écran provisoire de la phase A : état vide « Bientôt disponible ».
import { setBar } from '../core/appbar.js';
import { html, setHTML } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { infoSheet } from '../core/sheet.js';

let el = null;
const INFO = ['La fiche d’une sortie : date de sortie et des avant-premières, produits, prix public quand une source le donne, et les sources de chaque information.',
  'Cette fiche arrive bientôt.'];

export default {
  mount(section) { el = section; },
  async show(r) {
    setBar({ title: 'Sortie', back: true, signal: r.signal,
      actions: [{ icon: 'info', label: 'À propos de cet écran', onClick: () => infoSheet('Sortie', INFO) }] });
    if (el.dataset.built) return;
    el.dataset.built = '1';
    setHTML(el, html`<div class="empty" data-content><span class="ic">${icon('calendar')}</span><b>Bientôt disponible</b><p>La fiche de cette sortie arrive bientôt.</p></div>`);
  },
  hide() {},
  onChange() {},
};
