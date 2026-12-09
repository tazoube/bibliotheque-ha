# Bibliothèque pour Home Assistant

Intégration Home Assistant pour gérer une collection de livres papier, en particulier les BD et les mangas.

- **Séries → éditions → tomes.** Une série peut avoir plusieurs éditions (originale, réédition, intégrale, perfect…). Les tomes manquants sont calculés pour chaque édition.
- **Intégrales.** Un livre peut contenir les tomes 1 à 3 d'une autre édition : ces tomes comptent alors comme possédés.
- **Ajout par ISBN.** Tu tapes l'ISBN, ou tu scannes le code-barres avec l'application Home Assistant du téléphone. Le livre est cherché d'abord à la **BnF**, puis sur **Open Library** si la BnF ne le trouve pas.
- **Ajout manuel.** Tu cherches avec quelques mots du titre, de la série ou de l'auteur. Les fautes et les mots manquants ou en trop sont tolérés. Tu peux aussi tout saisir à la main.
- **Classement.** Personne (à qui appartient la série) → type (BD, manga…) → univers (ex. Dragon Ball regroupe Dragon Ball, DBZ et DBS) → série. Chaque série a un univers : par défaut, c'est le nom de la série.
- **Emplacements (facultatifs).** Chaque série est rangée dans une pièce et sur une étagère, et tous ses tomes suivent. Un tome peut être déplacé vers une autre série depuis sa fiche.
- **Envies.** Une liste de tomes à acheter, qui est aussi une liste de tâches HA (`todo.bibliotheque_envies`). Quand tu coches un tome, il passe dans la collection.
- Les données restent dans Home Assistant (`.storage/bibliotheque`). Il n'y a pas de compte à créer.

## Installation (Marketplace / HACS)

1. Marketplace → ⋮ → Dépôts personnalisés : ajoute `https://github.com/tazoube/bibliotheque-ha`, catégorie **Intégration**.
2. Installe **Bibliothèque**, puis redémarre Home Assistant.
3. Paramètres → Appareils et services → Ajouter une intégration → **Bibliothèque**.

Un panneau **Bibliothèque** apparaît alors dans la barre latérale.

## Clé Google Books (facultative)

La BnF ne connaît pas les livres belges (dépôt légal à la KBR), ni certaines éditions étrangères, et elle peut être injoignable. Avec une clé d'API Google Books gratuite, la recherche devient : BnF → Google Books → Open Library.

1. Sur https://console.cloud.google.com, crée un projet (ou prends-en un existant).
2. « API et services » → « Bibliothèque » → active **Books API**.
3. « API et services » → « Identifiants » → « Créer des identifiants » → **Clé API**. Tu peux la restreindre à « Books API ».
4. Dans Home Assistant : Paramètres → Appareils et services → Bibliothèque → **Configurer**, colle la clé.

## Ce qui est créé

| Entité | Contenu |
|---|---|
| `sensor.bibliotheque_livres` | nombre de livres possédés (attributs : derniers ajouts, par personne) |
| `sensor.bibliotheque_series` | nombre de séries |
| `sensor.bibliotheque_tomes_manquants` | tomes manquants (attribut `detail` : série → tomes) |
| `sensor.bibliotheque_envies` | nombre d'envies |
| `todo.bibliotheque_envies` | liste des tomes à acheter |

Il y a aussi un service, `bibliotheque.ajouter_isbn` (`isbn`, `statut`, `type`), qui ajoute un livre à partir de son ISBN.

Et une carte de tableau de bord :

```yaml
type: custom:bibliotheque-card
title: Bibliothèque
derniers: 6   # couvertures des derniers ajouts (0 = masqué)
envies: 5     # envies listées (0 = masqué)
```

## Couvertures

La couverture est cherchée automatiquement à partir de l'ISBN : Google Books, puis Open Library (le service d'images de la BnF n'est pas accessible). L'image trouvée est copiée dans `/config/www/bibliotheque/couvertures/` et servie localement. Dans la fiche d'un tome :
- **Rechercher la couverture** relance la recherche ;
- **Mauvaise image** refuse l'image (elle ne sera plus jamais utilisée) et cherche ailleurs ;
- **📷 Photo** prend la couverture en photo avec le téléphone (ou choisit une image). Elle est réduite à 700 px et enregistrée dans HA ;
- **🗂 Image déjà dans HA** choisit une image du dossier `/config/www/bibliotheque/couvertures` (on peut y déposer des fichiers par Samba).

« Rechercher la couverture » dit si une image a été trouvée et sur quel site.

Tu peux aussi coller l'adresse d'une image.

## Si la BnF ne répond pas

Quand la BnF refuse la connexion, l'intégration la met en pause 15 minutes et utilise Open Library en attendant, sans insister à chaque livre.

## Scan du code-barres

Le scan passe par le lecteur intégré à l'application **Home Assistant** (Android / iOS) : il fonctionne même si Home Assistant est en http. Sur un ordinateur, il faut taper l'ISBN.

## Tests

```
python3 -m unittest discover tests
```

### Compléter les tomes vides

Un tome créé avec « Je l'ai » ou « Envie » n'a qu'un numéro.
- Dans le tome : **🔎 Compléter depuis internet** liste les tirages trouvés (titre, année, éditeur, ISBN) ; on choisit le sien et seuls les champs vides sont remplis.
- Sur la série : **🔎 Compléter les tomes vides** remplit d'un coup titre, auteurs, année et couverture, sans poser d'ISBN (on ne sait pas quel tirage on possède). Quand on scanne ensuite le livre, son ISBN complète le tome existant au lieu de créer un doublon.

### Envies

L'onglet **Envies** montre les **collections en envie** (case « Collection en envie » dans Modifier la série ; cochée d'office pour une série créée par une envie) puis les **tomes en envie regroupés par série**, avec ✓ (acheté) et ✕. Filtres par personne et par type. Sur une édition, **+ Manquants en envie** ajoute d'un coup tous les tomes manquants.

### Carte « Séries » par personne

```yaml
type: custom:bibliotheque-series-card
personne: Nathan      # vide = tout le monde
type: manga           # facultatif : bd, manga, comics, roman, autre
taille: 96            # largeur mini d'une vignette (px)
```
Chaque série : couverture, tomes possédés / parus (barre verte), nombre de manquants (orange), ★ si collection en envie. Un toucher ouvre la série dans le panneau.
