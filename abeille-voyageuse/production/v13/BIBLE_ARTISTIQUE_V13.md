# BIBLE ARTISTIQUE — *L'ABEILLE VOYAGEUSE* V13

> **Statut :** Document de référence artistique verrouillé (Jalon M0)  
> **Esthétique cible :** Animation japonaise traditionnelle 2D (celluloïd dessiné à la main + décors gouache et aquarelle)  
> **Références canoniques exclusives de Lili :** `assets/actors/lili_pollen.png`, `assets/actors/lili_fly.png`, `assets/actors/lili_lantern.png`  
> **Périmètre :** Production autonome V13 sous `abeille-voyageuse/production/v13/`

---

## 1. Philosophie & Rupture Esthétique V13 (R2, R4)

La V13 abandonne intégralement l'esthétique des versions V1–V12 (rendu de livre illustré numérique, aspect figurine/mascotte 3D, reflets plastiques, yeux brillants génériques de jeu mobile, dégradés numériques trop lisses, halos lumineux omniprésents, saturation excessive, contours vectoriels noirs uniformes, et simple translation d'un PNG figé sur un fond).

### 1.1 Principes directeurs de l'image V13
1. **Encrage organique à variation d'épaisseur (Linework Cel)** :
   - Trait principal en encre sépia/brun chaud (`#2E1E16` à `#3D281D`), jamais noir pur `#000000` uniforme.
   - Épaisseur modulée selon la pression et la courbure (traits légèrement plus appuyés dans les zones d'ombre et à la base des volumes, plus fins sur les arêtes éclairées, les cils et les nervures).
   - Détourage parfaitement propre sans frange blanche (`white_fringe_px = 0`).
2. **Aplats & Ombrages Celluloïd Dessinés** :
   - Couleurs en **aplats mats harmonieux** (pas de dégradés radiaux plastiques sur les personnages).
   - **1 à 2 niveaux d'ombre cel dessinés** à la main en cohérence avec la direction lumineuse réelle de la scène (ex. ombre douce sous le bord du chapeau de paille, sous la collerette et sur la face opposée au soleil).
   - Reflets discrets et naturels dans les yeux (un éclat sobre intégré au dessin, sans pastilles géantes plastiques).
3. **Décors Peints à la Gouache et à l'Aquarelle** :
   - Touches picturales souples, lavis aquarelle pour les ciels et lointains, gouache plus structurée au premier plan, grain subtil de papier pressé à froid.
   - **Profondeur atmosphérique véritable** : contrastes et saturation décroissants vers l'horizon (lointains bleutés le matin, dorés au couchant, indigo feutré la nuit).
   - **Séparation multiplan en 4 couches alignées** (`sky.png`, `far.png`, `mid.png`, `fg.png`) : l'avant-plan botanique (tiges, herbes, pétales) possède une parallaxe réelle par rapport au plan d'action et aux lointains.
4. **Cadrage Macroscopique à Hauteur d'Abeille** :
   - Les coquelicots, tulipes, marguerites, roses et herbes sont monumentaux à l'échelle de Lili : tiges architecturales, pétales souples qui fléchissent sous son poids, brins d'herbe qui encadrent l'objectif en premier plan flou.
5. **Originalité identitaire** :
   - Assimiler la sensibilité du cinéma d'animation japonais traditionnel (gestes quotidiens, respiration/silences *Ma*, physique du vol, vent dans la végétation, lumière naturelle) pour construire une œuvre **100 % originale**, sans jamais copier scènes, personnages, compositions ou musiques d'œuvres tierces.

---

## 2. Identité Canonique Stricte de Lili (R3)

Lili est une **véritable petite abeille chibi stylisée**, ronde et expressive — **en aucun cas** une petite fille humaine déguisée.

### 2.1 Anatomie & Attributs Verrouillés
| Attribut | Spécification canonique V13 (dessin cel 2D) | Référence |
|---|---|---|
| **Proportions** | Silhouette chibi ronde en ~2 têtes de haut (ratio tête / abdomen ≈ `1.15 : 1`), volume constant entre les plans. | `lili_pollen.png`, `lili_fly.png` |
| **Pelure & Rayures** | Tête et corps jaune miel chaud mat (`#F0C04A` / `#F6C84C`) avec 2 à 3 larges rayures brun velours (`#3A261B`), pattes courtes arrondies brun foncé. | `lili_fly.png` |
| **Collerette** | Collerette duveteuse crème (`#F2E6CB`) aux pointes dessinées souples encadrant le cou (sans texture photo). | `lili_pollen.png` |
| **Visage & Yeux** | Grands yeux brun-noir expressifs à iris chaud discret et petit reflet blanc sobre, joues rosées (`#E8969E`) en aplat doux + fins traits obliques, sourcils fins mobiles, bouche dessinée pour les phonèmes français. | `lili_pollen.png`, `lili_lantern.png` |
| **Antennes** | Deux antennes fines courbées brun-noir terminées par une goutte/boule arrondie, traversant le bord avant du chapeau et réagissant avec retard (*follow-through*). | `lili_fly.png` |
| **Chapeau** | Chapeau de paille tressé doré (`#D8A95C`) à ruban corail-rose et **fleur rose à 5 pétales (`#E3859F`) + deux feuilles vert tendre fixées sur le côté droit du chapeau** (vue de face/3-4 : côté gauche de l'image quand Lili regarde vers la droite — ne jamais symétriser par simple miroir). | `lili_pollen.png`, `lili_fly.png`, `lili_lantern.png` |
| **Ailes** | Deux paires d'ailes translucides opalescentes (`#DCEBF7`, `alpha 0.60–0.80`) à fines nervures brunes/bleutées dessinées, animées en phases géométriques distinctes (battement rapide, plané, freinage, repos plié). | `lili_fly.png` |
| **Sac à dos** | Petit sac à dos en cuir marron (`#784C2C`) à sangles et boucle laiton porté sur le dos en toutes scènes de voyage. | `lili_pollen.png`, `lili_fly.png` |
| **Accessoires contextuels** | **Panier de pollen tressé** (`S02`, `S06`, `S13`, `S14`, `S20`, `S21`), **carte froissée** (`S02`, `S11`, `S19`), **pot de miel** (`S02`, `S12`, `S17`, `S19`), **lanterne laiton** (`S19`), **bonnet bleu en laine tricotée & écharpe** (`S20` plan neige d'hiver uniquement). | `lili_pollen.png`, `lili_lantern.png` |

### 2.2 Interdictions Absolues (Motif de rejet immédiat)
- **Zéro cheveu humain** (même suggéré en mèches sous le chapeau).
- **Zéro oreille humaine**.
- **Zéro transformation en petite fille déguisée** : le terme `"honeybee girl"` est **strictement banni** de tout prompt ComfyUI ou script de génération.
- **Zéro rendu 3D / plastique / figurine / gomme lisse**.
- **Zéro simple translation d'un PNG figé sur un décor** : chaque plan redessine les poses, ailes, membres, volume et ombres cel.
- **Règle unique du bonnet d'hiver (`S20`)** : le chapeau de paille à fleur rose est conservé dans tout le film sauf sur le seul plan hivernal enneigé de `S20` (`Les Aventures aux Quatre Saisons`), où Lili porte son bonnet bleu en laine et son écharpe assortie, avant de retrouver immédiatement son chapeau de paille fleuri sur le plan suivant.

### 2.3 Spécification de la Model Sheet de Lili (`M1`)
- **6 vues canoniques :** Face (`front`), Dos (`back`, yeux non visibles, sac à dos + ailes + chapeau), Profil gauche (`profile_l`), Profil droit (`profile_r`), Trois-quarts gauche (`three_quarter_l`), Trois-quarts droit (`three_quarter_r`).
- **9+ poses d'action clés :** Vol rapide (ailes haut/milieu/bas), Vol stationnaire, Approche & freinage d'atterrissage, Contact & amorti sur pétale, Repos assis/ailes pliées, Manipulation du panier (prise, portée, versement), Lecture de carte, Dégustation pot de miel, Sommeil pelotonné, Port de lanterne, Tenue hiver (bonnet bleu).
- **7 expressions :** Joie rayonnante, Surprise/Émerveillement, Tristesse/Empathie, Inquiétude, Tendresse, Fou rire, Sérénité/Sommeil.
- **8 visèmes français métropolitains :**
  - `M_B_P` : lèvres pincées/fermées (`m, b, p`).
  - `A` : bouche franchement ouverte ovale-arrondie (`a, â, an`).
  - `E_I` : ouverture horizontale souriante (`é, è, i, y`).
  - `O` : ouverture ronde moyenne (`o, au, eau, on`).
  - `U_OU` : petite moue projetée (`u, ou`).
  - `F_V` : léger pincement lèvre inférieure (`f, v`).
  - `L_N_T` : bouche semi-ouverte langue/dents discrètes (`l, n, t, d, s, z, r`).
  - `REST` : sourire calme ou neutre fermé.

---

## 3. Palette Chromatique Officielle V13

Couleurs désaturées avec justesse picturale (éviter les primaires fluo numériques ; privilégier la chaleur gouache/aquarelle) :

| Domaine | Couleur | Hex | Usage |
|---|---|---|---|
| **Encrage** | Sépia Foncé / Brun Chaud | `#2E1E16` / `#3D281D` | Tous contours cel (épaisseur variable) |
| **Lili** | Jaune Miel Mat | `#F0C04A` | Pelage (aplat principal) |
| **Lili** | Ombre Miel Ocre | `#D49830` | Ombre celluloïd sur pelage |
| **Lili** | Brun Velours | `#3A261B` | Rayures, antennes, pattes |
| **Lili** | Crème Duvet | `#F2E6CB` | Collerette |
| **Lili** | Paille Dorée | `#D8A95C` | Chapeau de paille |
| **Lili** | Rose Églantine | `#E3859F` | Fleur du chapeau, joues |
| **Lili** | Cuir Noisette | `#784C2C` | Sac à dos et sangles |
| **Lili** | Opale Céleste | `#DCEBF7` | Ailes translucides nervurées |
| **Décors** | Azur Aquarelle | `#86B6D9` | Ciel de jour limpide |
| **Décors** | Vert Sauge / Mousse | `#6E9C53` / `#496F3C` | Prairies, collines, tiges |
| **Décors** | Rouge Coquelicot Gouache | `#C93E34` | Coquelicots (aplat + ombre `#942620`) |
| **Décors** | Or Pollen | `#F2D26B` | Particules de pollen organiques |
| **Décors** | Ambre / Corail Soir | `#E49558` / `#BA5C5E` | Coucher de soleil (`S16`–`S17`) |
| **Décors** | Indigo Velours Nuit | `#222F57` | Nuit étoilée (`S19`) & générique (`S23`) |
| **Décors** | Lueur Lanterne | `#F6C968` | Lumière directionnelle physique (`S19`) |
| **Décors** | Papier Crème Froid | `#F3EBD8` | Grain papier aquarelle & générique |

---

## 4. Distribution Secondaire, Échelles & Construction (`M1`)

Toutes les échelles sont normalisées par rapport à **Lili = `1.00`** :

| Personnage / Élément | Échelle vs Lili | Traits de construction & règles graphiques |
|---|---:|---|
| **Abeille amie** (`abeille_amie`) | `0.62` | Petite abeille ouvrière à rayures douces, sans chapeau ni sac, yeux ronds amicaux (`S01`, `S02`, `S21`). |
| **Abeilles de la ruche** (`hive_bees`) | `0.55–0.65` | Groupe d'abeilles compagnes animées indépendamment autour des ruches (`S01`, `S21`). |
| **Papillon orange** (`papillon_orange`) | `0.58` | Ailes orangées ocellées en aplat gouache, battement fluide asymétrique (`S01`, `S04`). |
| **Papillon violet perdu** (`papillon_violet`) | `0.78` | Ailes mauve-lilas nervurées, expression larmoyante au début puis souriante (`S15`). |
| **Papillons de la prairie** (`meadow_butterflies`) | `0.50–0.70` | Nuée multicolore pastel dans la vallée retrouvée (`S15`). |
| **Coquelicots** (`coquelicots`) | `1.80–2.40` | Grandes corolles rouge vermillon gouache à cœur sombre ; pétales souples qui fléchissent et rebondissent au contact de Lili (`S05`, `S06`, `S16`). |
| **Tulipes ballerines** (`tulipes`, ×3) | `1.60–2.00` | 3 silhouettes/couleurs distinctes (rose, jaune d'or, corail) : la conteuse élancée, la rieuse espiègle inclinée, la petite sautillante (`S07`). |
| **Marguerites timides** (`marguerites`, ×2) | `1.50–1.90` | Couronne de pétales blanc cassé, cœur jaune doux, rougissement progressif dessiné (`S08`). |
| **Roses confiture** (`roses`) | `1.80–2.20` | Corolles superposées en volutes roses/carmin perlées de rosée près du bocal *Confiture de roses* (`S09`). |
| **Vieux Tournesol** (`vieux_tournesol`) | `4.50` | Géant paternel, large couronne de pétales dorés, **lunettes rondes en laiton, moustache blanche épaisse, feuille utilisée comme main** (`S10`). |
| **Fleur rose fatiguée** (`fleur_rose_fatiguee`) | `1.80` | 3 états géométriques continus : tige courbée/pétales affaissés → redressement intermédiaire → épanouissement tonique (`S13`). |
| **Marguerite fanée & Prairie** (`marguerite_fanee`) | `1.70` | Marguerite blanche affaissée puis redressée, entourée de fleurs s'éveillant en vague décalée (`S14`). |
| **Lapin** (`lapin`) | `1.50` | Pelage crème-taupe, longues oreilles articulées à inertie souple, museau fin (`S12`). |
| **Oiseau bleu** (`oiseau_bleu`) | `0.90` | Petit passereau bleu ciel à ventre crème, sautillements vifs sur 2s (`S03`, `S12`). |
| **Poussin** (`poussin`) | `0.75` | Boule duveteuse jaune pâle, petit bec expressif, ailes courtes battantes (`S12`). |
| **Coccinelle** (`coccinelle`) | `0.30` | Carapace rouge gouache à points sépia, pattes articulées fines (`S12`, `S16`). |
| **Écureuil** (`ecureuil`) | `1.40` | Pelage roux noisette, queue touffue en panache animée en onde souple (`S20` automne). |
| **Bonhomme de neige** (`winter_snowman`) | `2.60` | Accessoire de scène hivernale : deux boules de neige texturées gouache, écharpe rouge, nez carotte, sourire en cailloux (`S20` hiver). |

---

## 5. Les 12 Principes d'Animation & Cadence Hybride (R4)

Le rendu final est **strictement `1920×1080`, `30/1 FPS CFR`**, sans interpolation optique déformante ni simple glissement de PNG :

1. **Cadences de dessin selon le type de mouvement :**
   - **`On-1s` (30 dessins/s)** : vols rapides à travers l'écran, battements d'ailes rapides, caméra multiplan, particules physiques (pétales au vent, gouttelettes d'eau, flocons).
   - **`On-2s` (15 dessins/s, 2 expositions/dessin)** : jeu d'acteur principal, gestes de pattes, atterrissage/amorti, danse des tulipes, redressement de la fleur fatiguée, dialogue et visèmes labiaux.
   - **`On-3s` (10 dessins/s, 3 expositions/dessin)** : poses contemplatives calmes (`S17` coucher de soleil, `S18` repos, `S19` contemplation nocturne, respiration lente).
2. **Application systématique des 12 principes :**
   - **Anticipation** : léger affaissement avant tout envol, redressement des antennes avant une réplique.
   - **Squash & Stretch** : compression maîtrisée de l'abdomen au contact d'un pétale (`±3–5 %`), allongement léger dans l'élan.
   - **Arcs & Inertie (*Follow-through / Overlapping*)** : vols en courbes S et paraboles naturelles ; retard souple des antennes, du ruban/fleur du chapeau, des oreilles du lapin, de la queue de l'écureuil et du balancement pendulaire de la lanterne.
   - **Accélération / Décélération (*Slow-in / Slow-out*)** : espacement resserré aux extrêmes de pose, ample au cœur de l'action.
   - **Actions secondaires** : clignements nets dessinés (`2f` fermeture / `2f` tenu / `3f` ouverture), respiration thoracique, ondulation déphasée des tiges dans le vent, flexion du pétale sous le poids de Lili puis rebond au redécollage.
   - **Solidité du dessin** : contrôle objectif anti-translation (`1 - IoU_corps_recale >= 0.035` et déplacement contour `>= 3.0 px` RMS entre poses clés).

---

## 6. Arc Lumineux & Chromatique des 23 Scènes

1. **Aube & Matin Frais (`S01`–`S04`)** : lumière rasante rosée-dorée dissipant la brume bleutée (`S01`), rayons obliques chauds dans la maison-ruche (`S02`), plein azur cristallin sur collines et fontaine (`S03`–`S04`).
2. **Zénith & Éveil Sensoriel (`S05`–`S10`)** : contre-jour chaud à travers les pétales rouges des coquelicots (`S05`–`S06`), fraîcheur pastel/vive des tulipes, marguerites et roses perlées (`S07`–`S09`), soleil doré enveloppant le Vieux Tournesol (`S10`).
3. **Après-midi Dorée & Compassion (`S11`–`S15`)** : brume irisée de la cascade (`S11`), chaleur conviviale du goûter (`S12`), lumière adoucie puis éclat doré organique lors du don de pollen (`S13`–`S14`), lueur ambrée douce guidant le papillon (`S15`).
4. **Crépuscule, Contemplation & Sommeil (`S16`–`S18`)** : éclaircie arc-en-ciel dorée (`S16`), ciel ambre et corail silencieux au coucher de soleil (`S17`), extinction douce vers la pénombre apaisée (`S18`).
5. **Nuit Étoilée & Lanterne Physique (`S19`)** : indigo nocturne profond, clair de lune nacré, luciole motivant le réveil, **lumière directionnelle chaude physique de la lanterne** éclairant le visage de Lili et les pétales proches (aucune surimpression opaque ni médaillon plat).
6. **Cycle des Saisons, Retour & Générique (`S20`–`S23`)** : rose cerisier (printemps) → turquoise solaire (été) → cuivre/ocre (automne) → bleu neigeux doux + bonnet bleu (hiver) → crépuscule coquelicots (`S20`), retour doré chaleureux à la ruche (`S21`), cœur de pollen dans le soleil couchant (`S22`), nuit étoilée et parchemin crème aquarellé du générique (`S23`).
