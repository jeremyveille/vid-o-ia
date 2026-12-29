# BIBLE ARTISTIQUE — L’ABEILLE VOYAGEUSE (Lili & Son Univers)

> **Version :** 2.0 (Édition Long-Métrage Cinématographique 1080p30)  
> **Source canonique :** `l'Abeille Voyageuse....pdf` (15 pages, texte intégral et inédit, illustrations de Jérémy V., couverture de P. SWILLE.V, Anjou Édition)  
> **Date de mise à jour :** 21/12/2026  
> **Statut ATOM :** Non accessible / absent de l'environnement local (voir `production/rapports/AUDIT_INITIAL_ET_ATOM.md`).

---

## 1. Identité canonique immuable de Lili

Lili est une **véritable petite abeille stylisée** (proportions chibi rondes et attachantes) — **jamais** une enfant humaine déguisée.

### Caractéristiques obligatoires (100 % verrouillées)
| Élément | Description canonique | Source visuelle validée |
|---|---|---|
| **Silhouette & Proportions** | Corps rond ovale en ~2 têtes (ratio tête/abdomen ≈ 1.15 : 1), petites pattes rondes brunes/noires, silhouette douce et rebondie. | `assets/actors/lili_pollen.png`, `lili_fly.png`, `lili_lantern.png` |
| **Pelure & Rayures** | Tête et corps jaune miel chaud rayé de bandes brun-noir veloutées (2 à 3 larges rayures sur l'abdomen). | HD 1536×1536 RGBA (`assets/pilot_ch06/lili_pollen_hd_talk.png`, `assets/anime_2d/lili_fly_hd_talk.png`, `lili_lantern_hd_talk.png`) |
| **Collerette** | Collerette duveteuse crème/ivoire souple encadrant le cou. | Idem |
| **Visage & Expressions** | Grands yeux noirs brillants à double reflet blanc chaleureux, joues légèrement rosées, sourcil fin expressif, petit sourire arrondi très attendrissant. | Éditions pixel-locked (`closed`, `talk`, `blink`) avec `hat_max_diff = 0.000000` |
| **Antennes** | Deux antennes fines courbées brun foncé terminées par une petite boule arrondie, animées en retard (*follow-through*). | Idem |
| **Chapeau** | Chapeau de paille tressé doré à ruban/fleur rose poudré (marguerite/églantine rose sur le côté droit), avec deux petites fentes pour les antennes. | **Jamais supprimé** sauf justification hivernale explicite (Scène 21 hiver : bonnet bleu de laine de la BD p. 13). |
| **Ailes** | Deux ailes translucides opalescentes/bleutées nervurées, à bord léger crème, battant de manière indépendante en cycles multi-phases. | Battement indépendant synthétisé en 6 phases (12–15 Hz en vol actif, 9–10 Hz en vol calme/nocturne). |
| **Sac à dos** | Petit sac à dos de voyage marron cuir à boucle dorée/laiton et pochette avant. | Permanent sur toutes les scènes de voyage. |
| **Accessoires contextuels** | **Panier de pollen tressé** (butinage, Scènes 09, 15, 16), **carte froissée** (Scènes 04, 14, 20), **pot de miel doré** (Scènes 04, 14, 18, 20), **lanterne dorée chaude** (Scènes 20, 22 nuit). | Préservés strictement selon la continuité narrative. |

### Interdictions absolues (motif de rejet immédiat)
- Transformer Lili en fillette/enfant humaine déguisée en abeille (ne jamais utiliser `"honeybee girl"` dans un prompt IA).
- Ajouter des cheveux humains ou des oreilles humaines.
- Modifier arbitrairement le rapport tête/corps ou la forme des yeux entre deux plans.
- Faire disparaître le chapeau fleuri, le sac à dos marron ou les antennes sans raison narrative.
- Réutiliser les 4 variantes rejetées (déjà supprimées définitivement de `assets/pilot_ch06/`).

---

## 2. Palette chromatique officielle

Extraite des 15 pages du PDF et des sprites/décors Ghibli validés :

| Rôle | Nom | Hex indicatif | Usage |
|---|---|---|---|
| **Lili — Corps** | Jaune Miel Chaud | `#F6C84C` | Tête, abdomen, reflets chauds |
| **Lili — Rayures** | Brun Velours | `#342318` | Rayures, antennes, contours encrés doux |
| **Lili — Collerette** | Crème Duvet | `#F4E9CF` | Collerette duveteuse |
| **Lili — Chapeau** | Paille Dorée | `#DFB062` | Chapeau de paille tressé |
| **Lili — Fleur** | Rose Pétale | `#EA8CA8` | Fleur du chapeau, joues |
| **Lili — Sac** | Cuir Noisette | `#7B4E2D` | Sac à dos et sangles |
| **Lili — Ailes** | Opale Céleste | `#DCEBF7` | Ailes translucides (alpha 0.65–0.85) |
| **Pollen Magique** | Or Scintillant | `#FFE373` | Particules de pollen, traînée de vol, halos |
| **Coquelicots** | Rouge Coquelicot | `#D93B30` | Champ de coquelicots (pp. 5, 6, 11) |
| **Ciel Printemps** | Bleu Azur Doux | `#7EB8E2` | Scènes de jour, prairies |
| **Prairies** | Vert Tendre / Mousse | `#6EA64B` / `#4A7C3A` | Herbes multiplans, collines |
| **Coucher de soleil** | Ambre & Corail | `#F29F58` / `#C95D63` | Scènes 18, 19 |
| **Nuit étoilée** | Indigo Velours | `#1F2D59` | Scène 20, générique de fin |
| **Lanterne** | Lueur Miel | `#FFD066` | Halo radial doux (Scène 20, 22) |

---

## 3. Distribution secondaire & échelles relatives (référence Lili = 1.00)

| Personnage | Échelle relative vs Lili | Sprite / Référence existante | Trait de caractère |
|---|---:|---|---|
| **Lili** | `1.00` | `lili_pollen`, `lili_fly`, `lili_lantern` | Curieuse, tendre, émerveillée, généreuse |
| **Abeille amie (ruche)** | `0.62` | `assets/actors/bee_friend.png` (+ HD `bee_friend_hd.png`) | Joyeuse, complice |
| **Papillon orange** | `0.58` | `assets/actors/butterfly_orange.png` (+ HD) | Joueur, aérien |
| **Papillon violet perdu** | `0.78` | `assets/actors/butterfly_purple.png` (+ HD + `edit_closed`) | Timide, reconnaissant |
| **Coquelicot parlant** | `1.8–2.4` (corolle) | `ghibli_bg_03.png` / `_open.png` | Rieur, fragile, poétique |
| **Vieux Tournesol** | `4.2–5.0` (tête) | `ghibli_bg_05.png` / `_open.png` | Sage, paternel, lunettes rondes & moustache blanche |
| **Tulipes rigolotes** | `1.6–2.0` | À générer (ComfyUI Turbo / PDF p. 7) | Espiègles, multicolores |
| **Marguerites timides** | `1.5–1.9` | `assets/pilot_ch06/shot3_flowers_*`, `shot4_thanks_*` | Douces, reconnaissantes |
| **Roses confiture** | `1.8–2.2` | À générer (ComfyUI Turbo / PDF p. 8) | Élégantes, parfumées |
| **Lapin / Coccinelle / Oiseau bleu / Écureuil** | `1.5 / 0.3 / 0.9 / 1.4` | PDF pp. 2, 8, 13 (à générer pour scènes 14 & 21) | Amis de la prairie |

---

## 4. Direction artistique inspirée de l'animation japonaise traditionnelle (identitaire et originale)

- **Décors peints à la gouache / aquarelle** : traits doux, pas de contours numériques noirs durs, nuages volumineux lumineux, atmosphère stratifiée (perspective aérienne chaude/froide).
- **Système multiplan à 7 couches de profondeur** :
  1. Premier plan flou (herbes, pétales ou silhouettes de coquelicots à parallaxe rapide `1.35×–1.60×`).
  2. Plan des personnages (net, contraste doux, ombres portées légères ou halos de rétroéclairage).
  3. Plan intermédiaire (fleurs secondaires, ruisseaux à reflets animés, insectes).
  4. Arrière-plan principal (prairies, collines, ruches, fontaine).
  5. Paysage lointain (vallons brumeux, montagnes douces, lueur horizon).
  6. Ciel (nuages dérivants, étoiles scintillantes, étoiles filantes, arc-en-ciel).
  7. Effets atmosphériques (rayons solaires doux *god rays*, pluie de pollen doré, pétales dérivants, lucioles, léger grain 35 mm organique `bt709`).
- **Rythme et respiration** : laisser respirer les paysages (moments de silence contemplatif de 1,5 à 3 s), éviter les coupes nerveuses ou les zooms linéaires mécaniques.

---

## 5. Les 12 principes de l'animation appliqués à Lili

1. **Squash & Stretch** : légère compression/étirement lors des impulsions de décollage, freinages et rebonds joyeux (`±2.5 % à ±4 %`).
2. **Anticipation** : léger recul/baisse avant un décollage ou un bond d'émerveillement ; redressement des antennes avant une réplique.
3. **Mise en scène (*Staging*)** : règle des tiers, silhouette claire de Lili sur fond contrasté/bokeh, aucune collision de sprites (corrigeant le défaut historique Ch01).
4. **En continu & Pose à pose** : poses clés expressives sur 2 ou 3 images (*on 2s/3s*, 15/10 fps perceptif) pour les expressions/lip-sync, trajectoires de vol continues en 30 fps.
5. **Continuité & Chevauchement (*Follow-through*)** : retard léger des antennes, du chapeau et des ailes par rapport à l'inclinaison du corps.
6. **Accélération / Décélération (*Slow-in / Slow-out*)** : courbes `smootherstep` et splines cubiques naturelles sur chaque déplacement et mouvement de caméra.
7. **Trajectoires en arcs** : vols en courbes S et boucles souples, jamais en lignes droites mécaniques.
8. **Actions secondaires** : clignements d'yeux irréguliers, respiration thoracique, battements d'ailes à 6 phases, traînée de pollen, ondulation des tiges.
9. **Rythme & Timing** : respiration calme pour les instants poétiques (coquelicots, coucher de soleil, nuit étoilée), rythme vif et léger pour les envols et rires des tulipes.
10. **Exagération maîtrisée** : ouverture des yeux dans l'émerveillement (*Wow !*), inclinaison curieuse lors de la découverte du parfum.
11. **Solidité du dessin** : pixel-locking des zones immuables (`hat_max_diff = 0.000000`), zéro déformation de visage entre plans.
12. **Attractivité (*Appeal*)** : rondeur chaleureuse, palette lumineuse, regard bienveillant et curieux.

---

## 6. Spécifications de référence visuelle produites

- Planche de référence canonique générée : `production/bible_artistique/model_sheet_lili_canonique.png` (assemblée depuis les vrais sprites HD validés : états `fly`, `pollen`, `lantern`, cycle lip-sync `closed/talk/blink`, distribution secondaire et nuancier officiel).
- Pour les vues manquantes à produire lors de l'extension (vue de dos complète, 3/4 arrière, profil pur, expressions extrêmes rire/tristesse/étonnement, poses de butinage posé et décollage) : utiliser exclusivement `qwen_image_2.1_turbo_int8_convrot` en image-to-image / edit **conditionné** sur `lili_canonical_sq_ref.png` ou les 3 sprites officiels.
