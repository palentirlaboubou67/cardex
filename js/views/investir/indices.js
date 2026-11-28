// Investir › Indices : indice du scellé par ère (construit par INV, SPEC-ETAPE1 §6), avec les pistes venues
// d'Acheter › Scellé. Écran provisoire de la phase A : état vide « Bientôt disponible » ; les pistes sont encore dans
// Acheter › Scellé, le bouton y mène (contrat des sections : js/views/investir.js).
import { html, setHTML } from '../../core/dom.js';
import { icon } from '../../core/icons.js';

let box = null;

export default {
  mount(el) { box = el; },
  show() {
    if (box.dataset.built) return;
    box.dataset.built = '1';
    setHTML(box, html`<div class="empty" data-content><span class="ic">${icon('chart')}</span><b>Bientôt disponible</b><p>L’indice du scellé par ère arrive bientôt. Les pistes du scellé sont pour l’instant dans Acheter.</p><a class="btn" href="#/acheter/scelle?vue=pistes">Voir les pistes</a></div>`);
  },
  info: () => ({
    title: 'Indices',
    body: ['L’indice du scellé suit l’évolution de la cote des produits scellés de chaque ère (Écarlate et Violet, Épée et Bouclier…), d’après l’historique que Cardex enregistre chaque jour.',
      'Cet écran arrive bientôt.'],
  }),
};
