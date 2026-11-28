// Investir › Outils : la liste des calculateurs (SPEC-ETAPE1 §6) — frais de vente, prix par booster, fiscalité. Chaque
// outil s'ouvre sur sa page (#/outil/<id>, js/views/outil.js). Avertissement en bas (SPEC-ETAPE1 §1.8).
// Contrat des sections : js/views/investir.js.
import { html, setHTML } from '../../core/dom.js';
import { icon } from '../../core/icons.js';
import { DISCLAIMER } from '../../features/invest.js';

// gardé pour les anciens imports (js/views/outil.js et investir.js l'importaient d'ici en phase A)
export { DISCLAIMER };

export const TOOLS = [
  { id: 'frais', icon: 'receipt', title: 'Frais de vente', sub: 'Ce qui te reste après la commission et l’envoi, selon la plateforme' },
  { id: 'booster', icon: 'box', title: 'Prix par booster', sub: 'Les produits d’une extension, rangés par prix par booster' },
  { id: 'fiscalite', icon: 'percent', title: 'Fiscalité', sub: 'Seuil de 5 000 €, taxe forfaitaire ou plus-values, compteur DAC7' },
];

let box = null;

export default {
  mount(el) { box = el; },
  show() {
    if (box.dataset.built) return;
    box.dataset.built = '1';
    setHTML(box, html`<div class="sect iv-first">Calculateurs</div>
<div class="group iv-tools" data-content>${TOOLS.map(t => html`<a class="row" href="#/outil/${t.id}"><span class="lead">${icon(t.icon)}</span><span class="body"><span class="t">${t.title}</span><span class="s"><span>${t.sub}</span></span></span>${icon('chevron-right', { cls: 'chev' })}</a>`)}</div>
<p class="caption iv-note">Les calculs se font sur ton appareil, avec les tarifs et les règles indiqués dans chaque outil. Rien n’est envoyé.</p>
<p class="caption tl-disc">${DISCLAIMER}</p>`);
  },
  info: () => ({
    title: 'Outils',
    body: ['Des calculateurs pour la revente : frais des plateformes et d’envoi, prix par booster d’un produit scellé, et les règles fiscales de la vente d’objets de collection en France.',
      'Chaque outil garde tes dernières saisies sur cet appareil. Un taux qui n’a pas pu être vérifié sur une source officielle porte la mention « taux indicatif, à vérifier ».'],
  }),
};
