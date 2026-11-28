# Cardex

Appli web installable sur téléphone pour scanner ses cartes Pokémon et suivre sa collection, avec les cotes du marché
français (Cardmarket, en euros), le calendrier des sorties et des outils pour suivre son scellé.

En ligne : **https://palentirlaboubou67.github.io/cardex/**. L'ouvrir sur le téléphone puis « Ajouter à l'écran d'accueil ».

## Les cinq onglets

- **Collection** : cartes possédées (filtres, tris, finitions), Pokédex et page de chaque Pokémon, doubles et liste
  d'échange, 18 succès, courbe de la valeur, et **Decks** : decks de la méta actuelle et des saisons passées depuis
  l'ère XY (Limitless TCG), prix et cartes manquantes. Réglages (thème, sauvegarde) dans le menu ⋯.
- **Séries** : toutes les séries par bloc, avec leur logo et la progression ; recherche de cartes et de séries.
  Dans une série : grille, liste à cocher ou classeur (9 par page), master set (Poké Ball, Master Ball…), valeur de la
  série, tri par prix. Chaque carte a sa fiche : cotes par finition, quantités, alerte prix, « Acheter cette carte »
  (liens Cardmarket, eBay, Vinted, Leboncoin).
- **Scanner** : la caméra reconnaît la carte à son image (empreintes calculées sur l'appareil, sans serveur) ; la
  lecture du numéro (Tesseract) sert seulement en secours. L'ajout se fait toujours d'un geste, avec « Annuler ».
  On peut aussi importer une photo.
- **Acheter** :
  - **Sorties** : le calendrier des sorties en France (extensions, coffrets, avant-premières, ventes spéciales), par
    mois, avec le statut (à venir, précommandes, disponible), la fiabilité de l'information et ses sources. Chaque
    sortie a sa fiche (produits, prix public indicatif, offres Cardmarket, « Suivre », « Ajouter à mon agenda »).
    Un point sur l'onglet signale une nouvelle sortie annoncée.
  - **Scellé** : le catalogue des produits scellés Cardmarket avec leur historique, « dès X € · toutes langues » et
    « Où acheter » (liens de recherche vers les boutiques, sans affiliation : Cardex ne lit aucune boutique).
  - **Envies** : cartes voulues avec une fourchette de prix et une alerte.
- **Investir** : Portefeuille (valeur du scellé, évolution, évolution annualisée après un an, comparaison au Livret A
  et à l'inflation, valeur nette après frais, journal des ventes, produits suivis avec un objectif de prix), Indices
  (indice du scellé par ère, et les pistes, qui ne sont pas des conseils), Cotes (hausses et baisses de la collection)
  et Outils (frais de vente, prix par booster, fiscalité avec le compteur DAC7).

Une flèche ← en haut à gauche ramène à l'écran précédent sur toutes les sous-pages ; le bouton retour d'Android aussi.
La collection reste sur l'appareil (avec export/import d'un fichier `.json`, ventes et suivis compris). L'appli marche
hors ligne.

### S'abonner au calendrier

Dans Acheter › Sorties, le bouton « S'abonner » (en haut) propose :
- sur iPhone : le lien `webcal://palentirlaboubou67.github.io/cardex/calendar.ics` (l'agenda s'abonne et se met à jour seul) ;
- sur Android : Google Agenda (abonnement par l'adresse ; Google rafraîchit les agendas abonnés lentement, souvent en
  12 à 24 h) ;
- « Copier l'adresse » pour un autre agenda.

Seules les sorties dont le jour est connu entrent dans l'agenda.

### Avertissement (Investir)

Il apparaît dans chaque feuille ⓘ d'Investir et en bas de chaque outil :

> Les cotes et évolutions affichées sont indicatives : elles viennent de ventes passées sur Cardmarket et ne préjugent
> pas des prix futurs. Les cartes et produits scellés ne sont pas des produits financiers : leur valeur peut baisser
> fortement et leur revente n’est jamais garantie. Cardex ne donne aucun conseil en investissement ni recommandation
> d’achat ou de vente ; les règles fiscales présentées sont générales, vérifie sur impots.gouv.fr ou auprès d’un
> professionnel.

Un taux qui n'a pas pu être vérifié sur une source officielle porte la mention « taux indicatif, à vérifier ».

## Données

- Cartes et séries : [TCGdex](https://tcgdex.dev) en français. Quand l'illustration française manque, l'anglaise est
  utilisée (pastille « EN »), puis la même illustration d'une réimpression (« ≈ »). Logos des séries hébergés ici.
- Cotes : fichiers publics de Cardmarket (price guide et catalogue), lus deux fois par jour au plus. Cardex n'est pas
  affilié à Cardmarket. « Dès X € » est l'offre la moins chère, toutes langues et tous états confondus.
- Tout est construit par `.github/workflows/site.yml` (« Données et mise en ligne ») : cotes chaque jour à 04:15 et
  10:15 UTC, calendrier des sorties juste après, catalogue et base du scanner le lundi, puis publication sur GitHub
  Pages (source « GitHub Actions »). Les fichiers de cotes ne sont pas versionnés : ils n'existent que dans le site
  publié.
- Constructeurs (bibliothèque standard de Python, lancés par le même workflow) :
  - `tools/build_market.py` : cotes, catalogue du scellé (nombre de boosters `nb`, date d'arrivée `fs`), historique
    quotidien du scellé (`data/market/histx/`, prix moyen et plus bas, gardé 400 jours) et indice par ère
    (`data/market/index.json`) ;
  - `tools/build_calendar.py` : calendrier des sorties (`data/calendar.json`, `calendar.ics`). Il lit le fil RSS des
    communiqués officiels (une requête par passage planifié) et le catalogue Cardmarket déjà en cache, jamais une
    boutique. `--offline` : sans réseau. Codes de sortie : 0 écrit ou rien à changer, 2 source cassée (fichiers gardés).
- Fichiers tenus à la main : `data/calendar/manual.json` (sorties vérifiées, corrections, entrées masquées),
  `data/shops.json` (boutiques et leur lien de recherche), `data/invest/refs.json` (Livret A, inflation INSEE, frais,
  tarifs La Poste, règles fiscales, chacun avec sa source et « vérifié » ou non), `data/refs/prix.json` (prix public
  indicatif et prix constaté par type de produit). `data/calendar/auto.json` est l'état des détecteurs, écrit par le
  constructeur.
- Decks : `tools/build_decks.py`, chaque lundi (`.github/workflows/decks.yml`).

## Lancer sur le PC

Double-clic sur `lancer.bat` (il faut Python), puis ouvrir http://localhost:8000. Les cotes n'apparaissent en local
qu'après `python -P tools/build_market.py` (qui télécharge les fichiers Cardmarket du jour) ; ensuite
`python -P tools/build_market.py --offline` et `python -P tools/build_calendar.py --offline` refont les fichiers
depuis le cache, sans réseau.

## Pour les développeurs

Appli statique sans étape de build (modules JavaScript). Le contrat de l'architecture est dans `docs/refonte/SPEC.md` ;
l'état et les tests sont dans `docs/refonte/WAVE1.md`, `WAVE2.md` et `QA.md`. La v3 (calendrier, Acheter, Investir) :
`docs/v3/PLAN.md`, `docs/v3/SPEC-ETAPE1.md` et le bilan de l'étape 1, `docs/v3/ÉTAPE1.md`. Tests : `tools/tests/*.py`
(dont `calendar_test.py`, `invest_test.py`, `ach_test.py`, `store_v3_test.py`), `tools/shots.py`,
`tools/scan_bench.py`, `tools/market/test_market.py` (Python 3.12 avec Playwright, lancer avec `python -P`).

## Conseils de scan

Carte bien éclairée, sans reflet, qui remplit le cadre. Dans un étui rigide ou un boîtier gradé, le scan marche moins
bien : sors la carte, ou cherche-la par son nom.
