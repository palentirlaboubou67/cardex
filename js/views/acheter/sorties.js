// Acheter › Sorties : calendrier des sorties (construit par CAL, SPEC-ETAPE1 §6). Écran provisoire de la phase A :
// état vide « Bientôt disponible » (contrat des sections : js/views/acheter.js).
import { html, setHTML } from '../../core/dom.js';
import { icon } from '../../core/icons.js';

let box = null;

export default {
  mount(el) { box = el; },
  show() {
    if (box.dataset.built) return;
    box.dataset.built = '1';
    setHTML(box, html`<div class="empty" data-content><span class="ic">${icon('calendar')}</span><b>Bientôt disponible</b><p>Le calendrier des prochaines sorties (extensions, coffrets, avant-premières) arrive bientôt.</p></div>`);
  },
  info: () => ({
    title: 'Sorties',
    body: ['Le calendrier des prochaines sorties du JCC Pokémon en France : extensions, coffrets et avant-premières, avec leur date et leur source.',
      'Cet écran arrive bientôt.'],
  }),
};
