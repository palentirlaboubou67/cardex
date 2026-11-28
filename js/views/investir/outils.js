// Investir › Outils : frais de vente, prix par booster, fiscalité (construits par INV, SPEC-ETAPE1 §6). Écran
// provisoire de la phase A : état vide « Bientôt disponible » (contrat des sections : js/views/investir.js).
import { html, setHTML } from '../../core/dom.js';
import { icon } from '../../core/icons.js';

// avertissement (texte exact de SPEC-ETAPE1 §1.8) : feuille ⓘ d'Investir (ajouté par js/views/investir.js) et bas
// de chaque outil (js/views/outil.js)
export const DISCLAIMER = 'Les cotes et évolutions affichées sont indicatives : elles viennent de ventes passées sur Cardmarket et ne '
  + 'préjugent pas des prix futurs. Les cartes et produits scellés ne sont pas des produits financiers : leur valeur peut '
  + 'baisser fortement et leur revente n\'est jamais garantie. Cardex ne donne aucun conseil en investissement ni '
  + 'recommandation d\'achat ou de vente ; les règles fiscales présentées sont générales, vérifie sur impots.gouv.fr ou '
  + 'auprès d\'un professionnel.';

let box = null;

export default {
  mount(el) { box = el; },
  show() {
    if (box.dataset.built) return;
    box.dataset.built = '1';
    setHTML(box, html`<div class="empty" data-content><span class="ic">${icon('calculator')}</span><b>Bientôt disponible</b><p>Les calculateurs de frais de vente et de prix par booster, et la fiche fiscalité, arrivent bientôt.</p></div>`);
  },
  info: () => ({
    title: 'Outils',
    body: ['Des calculateurs pour la revente : frais des plateformes et d’envoi, prix par booster d’un produit scellé, et les règles fiscales de la vente d’objets de collection.',
      'Ces outils arrivent bientôt.'],
  }),
};
