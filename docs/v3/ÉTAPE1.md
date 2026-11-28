# Cardex v3, étape 1 : bilan

Date : 28/11/2026. Rédigé par INT (intégration et recette).
Le contrat est dans `SPEC-ETAPE1.md`. Les rapports des agents sont dans `progress/`.

## Verdict

**Publiable.** Aucun problème bloquant. Tous les tests passent. Il reste des vérifications à faire à la main (plus bas).
Les nouveaux fichiers doivent tous partir dans le même commit (voir « Avant de publier »).

## Ce que l'étape 1 ajoute, écran par écran

### Les onglets
- Les cinq onglets sont : Collection, Séries, Scanner, Acheter, Investir.
- L'onglet Marché disparaît. Son contenu est réparti entre Acheter et Investir.
- L'onglet Decks disparaît. Les decks sont dans Collection, après Succès.
- Les anciennes adresses mènent aux nouvelles. Les anciens favoris et les anciennes notifications marchent.

### Acheter › Sorties
- Le calendrier des sorties en France : extensions, coffrets, avant-premières, ventes spéciales.
- Une ligne en haut donne la prochaine sortie (aujourd'hui : Poings Fluides, le 6 février 2027).
- Les sorties sont rangées par mois. Celles sans date sont à la fin, sous « Date à venir ».
- Chaque ligne donne le statut : à venir, précommandes ou disponible.
- Quand l'information n'est pas officielle, la ligne le dit : rumeur, annonce d'un revendeur, vu sur Cardmarket.
- Des filtres : Tout, Extensions, Coffrets, Événements. Un bouton montre les sorties passées.
- Le bouton « S'abonner » ajoute le calendrier à l'agenda du téléphone (iPhone, Google Agenda, ou l'adresse à copier).
- Un point sur l'onglet Acheter signale une nouvelle sortie annoncée. Il s'éteint quand on ouvre Sorties.

### Fiche d'une sortie
- Les dates (sortie, avant-premières), le statut, la fiabilité, les sources.
- Les produits de l'extension, avec leur prix public indicatif quand une source le donne.
- Sinon, le prix public indicatif de Règne Delta pour le même type de produit, avec son nom et sa source.
- Les premières offres des vendeurs Cardmarket, avec leur date.
- « Suivre » (le point s'allume aussi pour les précommandes et les changements de date de cette sortie).
- « Ajouter à mon agenda » (seulement quand le jour est connu).

### Acheter › Scellé
- Le catalogue du scellé, sans les pistes (elles sont dans Investir › Indices).
- Chaque produit montre « dès X € · toutes langues ».
- Un produit pas encore sorti montre « À venir » et sa date.

### Fiche d'un produit
- « Où acheter » : des liens de recherche vers les boutiques, rangés par groupe, et vers Cardmarket.
- Cardex ne lit aucune boutique. Les liens ouvrent un nouvel onglet. Il n'y a aucune affiliation.
- « Suivre » avec un objectif de prix et une note.
- « J'ai vendu » quand on possède le produit. La vente entre dans le journal du portefeuille.
- « X € par booster », avec un lien vers l'outil Prix par booster.
- La date de sortie quand le produit n'est pas encore sorti.
- Un produit du calendrier absent du catalogue a une fiche courte (nom, date, prix de précommande, liens).

### Fiche d'une carte
- Le prix le plus bas est écrit « En vente dès X € · toutes langues, tous états ».
- « Acheter cette carte » ouvre des liens : Cardmarket (offres en français en bon état, et toutes les offres),
  eBay, Vinted et Leboncoin.

### Acheter › Envies
- Comme avant. Le prix de l'alerte dit « toutes langues, tous états ». La notification aussi.

### Investir › Portefeuille
- La valeur du scellé, ce que tu as payé, l'évolution en euros et en pourcentage.
- L'évolution annualisée, après un an de détention seulement.
- Ce que seraient devenues les mêmes sommes sur un Livret A.
- Ce que tu as payé, en euros d'aujourd'hui (inflation INSEE).
- La valeur nette après les frais de revente.
- La valeur des cartes de la collection.
- La liste des produits, avec « J'ai vendu » et « Modifier le lot ».
- Le journal des ventes, avec les totaux par année.
- Les produits suivis : objectif, « cote sous ton objectif », plus bas depuis, évolution sur 7 jours.

### Investir › Indices
- Un indice du scellé par ère (base 100), avec sa courbe.
- Trois vues : tous les produits, les displays, les coffrets Dresseur d'élite.
- Un tableau de toutes les ères.
- Les pistes, venues de l'ancien Scellé. Ce sont des pistes, pas des conseils.

### Investir › Cotes
- Comme avant. Le mot « Évolution » remplace « Rendement » et « plus-value ».

### Investir › Outils
- **Frais de vente** : prix, plateforme, envoi La Poste (tarifs 2026 et 2027), emballage → net reçu et part des frais.
- **Prix par booster** : les produits d'une extension, rangés par prix par booster, comparés au prix constaté en magasin.
- **Fiscalité** : seuil de 5 000 €, taxe forfaitaire ou régime des plus-values, et le compteur DAC7 par plateforme.
- L'avertissement est en bas de chaque outil et dans chaque feuille ⓘ d'Investir.
- Un taux qui n'a pas été vérifié sur une source officielle porte la mention « taux indicatif, à vérifier ».

### Données et robot
- Le robot (GitHub Actions) refait le calendrier chaque jour, juste après les cotes.
- Il lit le fil des communiqués officiels (une requête) et le catalogue Cardmarket déjà téléchargé pour les cotes.
- Il garde chaque jour le prix moyen et le plus bas de chaque produit scellé (`data/market/histx/`).
- Il refait chaque jour l'indice par ère (`data/market/index.json`).
- `calendar.ics` est publié avec le site : c'est l'adresse de l'abonnement.

## Résultats des tests

Lancés par INT les 28 et 29/11/2026, ports 8830 à 8839, après toutes les corrections.

| Test | Résultat |
|---|---|
| `tools/tests/router_test.py` | 215/215 |
| `tools/tests/store_test.py` | 16/16 |
| `tools/tests/store_v3_test.py` | 14/14 |
| `tools/tests/data_test.py` | 21/21 |
| `tools/tests/sw_test.py` | 12/12 |
| `tools/tests/wave1_test.py` | 18/18 |
| `tools/tests/calendar_test.py` | 17/17 |
| `tools/tests/invest_test.py` | 15/15 |
| `tools/tests/ach_test.py` | 12/12 |
| `tools/market/test_market.py` | tout passe (186 vérifications) |
| `python -P tools/build_calendar.py --offline` | code 0, aucun fichier écrit, aucune connexion réseau |
| `python -P tools/build_market.py --offline` | code 0, aucune connexion réseau ; `hist/`, `histx/`, `index.json` et `sealed.json` identiques. Le passage hors ligne ramène `meta.json` au guide en cache du 26/11 : remis tel quel, `git diff data/` vide. |
| `python -P tools/release.py` puis `--check`, sur une copie du site comme en CI | à jour (SHELL 105 fichiers ; manifest 722 fichiers au lieu de 1 051, sans `histx/` ni `data/calendar/`). Dans le dépôt, `sw.js` reste en mode `dev`, comme avant : le robot le tamponne au déploiement. |
| `tools/shots.py`, toutes les étapes, 320, 390, 768 et 1280 px, clair et sombre | 2 × 1 060 captures, 0 problème ; après les deux dernières corrections, Investir et calendrier refaits : 2 × 444 captures, 0 problème |
| Sonde INT : 28 adresses × 4 largeurs × 2 thèmes | 0 erreur, 0 débordement, ← partout où il faut |
| Sonde INT : Retour garde la position | 7/7 par passe, 8 passes |
| Sonde INT : rechargement garde l'adresse et les filtres | 8/8 par passe, 8 passes |
| Journal des requêtes (appli) | 0 requête vers une boutique ou une source ; hôtes vus : TCGdex (api, assets), tcgplayer-cdn (photos), cdn.jsdelivr.net (images) |
| Hors ligne avec le service worker (site tamponné comme en CI) | aucun plantage ; chaque nouvel écran montre son contenu gardé ou son état hors ligne avec « Réessayer » |
| Avertissement | texte exact (apostrophes typographiques) dans les 4 feuilles ⓘ d'Investir, en bas d'Outils et des 3 outils |
| Mots interdits (§1.8) | aucun dans le texte affiché ; « plus-value » reste seulement le nom légal du régime fiscal |

## Ce qui est vérifié, ce qui ne l'est pas

Vérifié :
- Les routes, les redirections, les anciennes piles de navigation, les badges.
- La collection v3 : ventes, suivis avec objectif, migration depuis la v2, import et export.
- Le calendrier : construction sans réseau, fichier d'agenda conforme, rien n'est perdu d'un passage à l'autre.
- Les calculs d'Investir sur des cas faits à la main (TRI, Livret A, inflation, frais, fiscalité, DAC7).
- Les liens « Où acheter » : sûrs, sans affiliation, aucune requête vers une boutique.
- Les écrans à 320, 390, 768 et 1280 px, en clair et en sombre.
- Le hors-ligne.

Pas vérifié :
- Le lien Cardmarket filtré (français, bon état) : jamais ouvert, car Cardmarket bloque les contrôles automatiques.
- Les liens de recherche des boutiques : 3 motifs lus sur la page d'accueil de la boutique, 10 jamais essayés.
- Certains taux de `data/invest/refs.json` (marqués `verified: false`, et « à vérifier » dans l'appli).
- Le premier passage du calendrier dans GitHub Actions (le workflow n'a pas encore tourné avec la nouvelle étape).
- L'abonnement d'agenda sur un vrai téléphone (il faut le site public).
- L'appli sur un vrai téléphone.

## PLAN §7 : état aujourd'hui

| Point | État |
|---|---|
| Fiscalité : prélèvements sociaux 17,2 % ou 18,6 % | **à vérifier.** INV a lu le texte (CSS L136-8, IV) et retient 17,2 %. L'appli l'affiche comme vérifié, avec l'explication. BOFiP bloque les robots : à confirmer par un professionnel ou sur impots.gouv.fr. |
| Commission Cardmarket des vendeurs particuliers (5 %) | **à vérifier.** help.cardmarket.com bloque la lecture automatique. L'appli dit « taux indicatif, à vérifier ». Même chose pour l'envoi suivi au-dessus de 25 €. |
| Tarifs PSA Europe et PCA | non concerné par l'étape 1 (le calculateur de gradation vient plus tard). |
| Lien Cardmarket filtré (français, bon état) | **à vérifier.** Jamais ouvert. Le lien simple reste à côté. |
| Temps de calcul des notifications chez Cloudflare | non concerné (étape 2). |
| Conditions de réutilisation des fichiers Cardmarket | **à vérifier** avant l'ouverture au public. Pas bloquant pour les proches. |

## Limites connues

- « Où acheter » donne des liens, jamais de prix ni de stock. C'est voulu : Poké Stock viendra à l'étape 3.
- « Dès X € » mélange toutes les langues et tous les états. L'appli le dit à chaque fois.
- L'indice du scellé est creux avant septembre 2026 : un relevé en décembre 2024, un en juin 2026, puis chaque jour.
- Le TRI ne compte pas les ventes. Le Livret A ne tient pas compte du plafond.
- Les taux du Livret A d'avant 2023 sont de mémoire (marqués à vérifier).
- Les produits de Poings Fluides ne sont pas encore dans le catalogue du scellé. Ils ont une fiche courte.
- Les entrées « Vu sur Cardmarket » sans date ne passent jamais à « sorti ». Elles restent sous « Date à venir ».
  Il faut les masquer à la main dans `data/calendar/manual.json` (décision à prendre : règle d'expiration ou non).
- Le coffret Pokémon Day 2027, vu sur Cardmarket mais annoncé seulement aux États-Unis, est masqué
  (`{"id":"cm-923874","hidden":true}` dans `manual.json`, décision du 29/11). Retirer la ligne s'il est annoncé en France.
- « Annuler » après « Ne plus suivre » remet le suivi avec la date du jour, pas sa date d'origine.
- Google Agenda met souvent 12 à 24 h à rafraîchir un agenda abonné.
- L'historique quotidien du scellé (`histx`) grossit d'environ 34 Ko par jour (environ 14 Mo au bout de 400 jours).
- Juste après la mise à jour, une ancienne pile Decks demande un Retour de plus pour quitter l'appli.

## Avant de publier

- Commiter ensemble tous les nouveaux fichiers : `data/calendar.json`, `data/calendar/` (`manual.json`, `auto.json`),
  `calendar.ics`, `data/shops.json`, `data/invest/`, `tools/calendar/`, `tools/build_calendar.py`, les nouveaux
  modules JS et CSS, les nouveaux tests et fichiers d'étapes. Le workflow fait `git add` sur `data/calendar` : le
  dossier doit exister.
- Après le premier passage du robot, regarder le résumé de l'étape « Calendrier des sorties » dans GitHub Actions.

## À vérifier sur ton téléphone

1. Les cinq onglets : Collection, Séries, Scanner, Acheter, Investir. Decks est dans Collection.
2. Acheter › Sorties : la liste, les filtres, une fiche de sortie, « Suivre ».
3. « S'abonner » : l'agenda du téléphone ajoute bien le calendrier Cardex, avec Poings Fluides le 6 février 2027.
4. « Ajouter à mon agenda » sur une fiche de sortie.
5. Une fiche produit : « Où acheter » ouvre la bonne recherche dans quelques boutiques (une par groupe).
6. Une fiche carte : « Acheter cette carte », puis « Offres en français, Near Mint ou mieux » sur Cardmarket. Les filtres
   tiennent-ils ?
7. Investir › Portefeuille avec tes vrais produits : la valeur, « J'ai vendu », puis « Annuler ».
8. Les trois outils : les chiffres te semblent-ils justes ? L'avertissement est-il en bas ?
9. Une ancienne notification d'envie ou un ancien favori Marché : ils ouvrent le bon écran.
10. Mode avion : les écrans déjà vus restent lisibles, les autres disent « indisponible » avec « Réessayer ».
11. Les taux marqués « taux indicatif, à vérifier » : les confirmer, puis passer `verified` à `true` dans
    `data/invest/refs.json`.
