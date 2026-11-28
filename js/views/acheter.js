// Acheter (racine de l'onglet) : Sorties · Scellé · Envies (SPEC-ETAPE1 §3, sur le modèle de l'ancien Marché).
// Une section par sous-onglet, gardée dans le DOM : changer de sous-onglet ne redessine que ce qui a changé.
// Contrat d'une section (js/views/acheter/*.js) : { mount(box, ctx), show(r), resume?(r), hide?(),
// onChange?(events, visible), info() -> { title, body }, actions?() (au plus une action, ⓘ est ajouté), href?()
// (adresse du sous-onglet avec ses filtres), dot?() (point du sous-onglet) } ; ctx = { refreshTabs, refreshBar, signal }.
// Points : pastilles de main.js (setTabBadge('buy', clé, …)) de même clé que le sous-onglet, ou dot() de la section.
import { setBar } from '../core/appbar.js';
import { depth } from '../core/router.js';
import { infoSheet } from '../core/sheet.js';
import { paintTabs } from '../components/ptabs.js';
import { tabBadge } from '../main.js';
import sorties from './acheter/sorties.js';
import scelle from './acheter/scelle.js';
import envies from './acheter/envies.js';

const TAB = 'buy';
const SECS = { sorties, scelle, envies };
const LABELS = { sorties: 'Sorties', scelle: 'Scellé', envies: 'Envies' };
// texte du point pour les lecteurs d'écran (le même que celui de la pastille de l'onglet)
const DOT_LABEL = { sorties: 'nouvelle sortie annoncée', envies: 'une envie est dans ta fourchette' };
const ORDER = Object.keys(LABELS);
let el = null, sec = null, visible = false, lastR = null;

const hrefOf = k => SECS[k].href?.() || `#/acheter/${k}`;
const dotOf = k => { try { return tabBadge(TAB, k) || !!SECS[k].dot?.(); } catch { return false; } };

// onglets dessinés une fois, puis corrigés sur place (adresses, onglet courant, points)
function tabs() {
  if (!el) return;
  paintTabs(el.querySelector('.ptabs-slot'),
    ORDER.map(k => ({ key: k, href: hrefOf(k), label: LABELS[k], dot: dotOf(k), dotLabel: DOT_LABEL[k] })),
    sec || ORDER[0], 'Sections d’Acheter');
}

function bar(r) {
  const s = SECS[sec];
  const info = { icon: 'info', label: 'À propos de cet écran', onClick: () => { const i = s.info(); infoSheet(i.title, i.body); } };
  // racine ouverte par-dessus un autre écran (toast « Voir » d'une envie, page d'un deck) : ← pour y revenir
  const d = depth() - (history.state?.sheet ? 1 : 0);          // une feuille ouverte a sa propre entrée
  setBar({ title: 'Acheter', back: d > 0, signal: r.signal, actions: [...(s.actions?.() || []).slice(0, 1), info] });
}

// donné aux sections : redessiner les onglets (point) ou la barre d'app (état d'une action)
const ctx = {
  refreshTabs: () => tabs(),
  refreshBar: () => { if (visible && lastR && !lastR.signal.aborted) bar(lastR); },
  signal: () => lastR?.signal || null,
};

export default {
  mount(section) {
    el = section;
    el.classList.add('mk-view');
    el.innerHTML = `<div class="ptabs-slot"></div>${ORDER.map(k => `<div class="mk-sec" data-sec="${k}" hidden></div>`).join('')}`;
    for (const k of ORDER) SECS[k].mount(el.querySelector(`.mk-sec[data-sec="${k}"]`), ctx);
    document.addEventListener('cardex:badge', e => { if (!e.detail?.tab || e.detail.tab === TAB) tabs(); });
  },

  async show(r) {
    lastR = r;
    const k = SECS[r.m[1]] ? r.m[1] : ORDER[0];
    if (sec && sec !== k) SECS[sec].hide?.();
    sec = k;
    visible = true;
    bar(r);
    tabs();
    for (const box of el.querySelectorAll('.mk-sec')) box.hidden = box.dataset.sec !== k;
    await SECS[k].show(r);
  },

  // retour sur la vue gardée en cache (même adresse) : la section rattrape ce qui a changé pendant l'absence
  resume(r) {
    lastR = r;
    visible = true;
    bar(r);                     // la même adresse peut être la racine de l'onglet ou empilée (← ou pas)
    tabs();
    SECS[sec]?.resume?.(r);
  },

  hide() {
    visible = false;
    SECS[sec]?.hide?.();
  },

  onChange(events) {
    for (const [k, s] of Object.entries(SECS)) s.onChange?.(events, visible && k === sec);
  },
};
