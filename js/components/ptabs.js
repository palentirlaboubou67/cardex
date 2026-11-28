// Onglets principaux (rangée soulignée sous la barre d'app) : dessinés une fois, puis corrigés sur place (le lien qui a
// le focus clavier n'est jamais remplacé) ; l'onglet courant est ramené à l'écran quand la rangée défile (320 px).
//   paintTabs(slot, items, current, label) ; items = [{ key, href, label, dot?, dotLabel? }], current = key affichée
// La rangée de l'onglet Collection (Cartes · Pokédex · Doubles · Succès · Decks) est partagée par les vues collection
// et decks : collectionTabs(slot, current). rememberHref(key, href) : adresse d'une section quand on y revient par la
// rangée (Decks garde sa période, sa saison, sa recherche et ses filtres).
import { primaryTabs } from '../core/appbar.js';
import { html, setHTML } from '../core/dom.js';

export function paintTabs(slot, items, current, label = 'Sections') {
  if (!slot) return;
  const nav = slot.querySelector('.ptabs');
  if (!nav) {
    setHTML(slot, primaryTabs(items, items.find(it => it.key === current)?.href, label));
    slot.querySelectorAll('.ptabs a').forEach((a, i) => { a.dataset.sec = items[i].key; });
  } else {
    for (const a of nav.querySelectorAll('a[data-sec]')) {
      const it = items.find(x => x.key === a.dataset.sec);
      if (!it) continue;
      if (a.getAttribute('href') !== it.href) a.setAttribute('href', it.href);
      if (it.key === current) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
      const d = a.querySelector('.dot');
      if (it.dot && !d) a.insertAdjacentHTML('beforeend', String(html`<i class="dot" aria-hidden="true"></i><span class="sr">, ${it.dotLabel || 'nouveau'}</span>`));
      else if (!it.dot && d) { a.querySelector('.sr')?.remove(); d.remove(); }
    }
  }
  if (items[0]?.key !== current) reveal(slot);
}

// onglet courant hors de la partie visible de la rangée : défilement de la rangée (mesuré à l'image suivante, avec le
// reste du rendu)
function reveal(slot) {
  requestAnimationFrame(() => {
    const nav = slot.querySelector('.ptabs');
    const a = nav?.querySelector('[aria-current="page"]');
    if (!a || nav.scrollWidth <= nav.clientWidth + 1) return;
    const l = a.offsetLeft, r = l + a.offsetWidth;
    if (l < nav.scrollLeft) nav.scrollLeft = Math.max(0, l - 12);
    else if (r > nav.scrollLeft + nav.clientWidth) nav.scrollLeft = r - nav.clientWidth + 12;
  });
}

export const COLLECTION = [['cartes', 'Cartes'], ['pokedex', 'Pokédex'], ['doubles', 'Doubles'], ['succes', 'Succès'], ['decks', 'Decks']];
const hrefs = new Map();
export function rememberHref(key, href) { if (href) hrefs.set(key, href); else hrefs.delete(key); }
export const collectionHref = key => hrefs.get(key) || `#/collection/${key}`;

export function collectionTabs(slot, current) {
  paintTabs(slot, COLLECTION.map(([key, label]) => ({ key, label, href: collectionHref(key) })), current, 'Sections de la collection');
}
