# RAPPORT D'AUDIT V6 — L'ABEILLE VOYAGEUSE

> **Date :** 27/12/2026  
> **Projet :** `C:\Users\jerem\vidéo ia\abeille-voyageuse`  
> **Master de référence audité :** `production/masters/L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6_Partage.mp4` (`336,81 Mo`, `568,933 s`, `17 068` images, `1920×1080`, `30/1 FPS` CFR, H.264 High `yuv420p` `bt709`, AAC LC `48 kHz` stéréo `194,9 kb/s`, `21` chapitres).  
> **Master pleine qualité local préservé intact :** `production/masters/L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6.mp4` (`1 786,96 Mo`, `568,933 s`, `17 068` images, AAC `257,7 kb/s`, `-16,0 LUFS`, `LRA 11,7 LU`, `TP -1,1 dBTP`).

---

## 1. État Git, Documentation & Outils Locaux Vérifiés

- **Git local (`main`, `origin/main` à jour) :** dernier commit `1218a0e` (`docs: record GitHub repository origin in PROJECT_STATE.md`). Fichiers modifiés/non suivis préservés intactes (`PROJECT_STATE.md`, `ghibli_checkpoint.json`, `render_ghibli_film_v3.py`, `production/`). **Aucun push, merge ou suppression effectué.**
- **Documentation lue :** `PROJECT_STATE.md`, `abeille-voyageuse/AGENTS.md`, `README.md`, `production/rapports/AUDIT_INITIAL_ET_ATOM.md`, `production/bible_artistique/BIBLE_ARTISTIQUE_LILI.md`. *(Aucun fichier `INSTRUCTIONS_PROJET.md` présent dans le dépôt ; `CLAUDE.md` est identique en taille à `AGENTS.md`).*
- **Outils disponibles et vérifiés localement :**
  - **FFmpeg / FFprobe** `9.0.1-full_build`
  - **Python** `3.12.10` (`.venv` avec `cv2`, `numpy`, `PIL` ; `scipy` absent du `.venv` principal)
  - **Node.js** `v22.12.0` / **npm** `11.5.2` (HyperFrames disponible dans `abeille-voyageuse/`)
  - **ComfyUI Desktop** (`http://127.0.0.1:8188`) : **arrêté / hors ligne** lors de l'audit (vérifié par requête locale sans réponse).
  - **ATOM interactif :** absent de l'environnement (méthodologie documentée `osszLHv_ayw` uniquement).
  - **Google Flow MCP / crédits cloud :** non sollicités (production 100 % locale sans dépense).
- **Actifs validés inventoriés :**
  - Références canoniques de Lili : `assets/actors/lili_pollen.png`, `assets/actors/lili_fly.png`, `assets/actors/lili_lantern.png`.
  - Variantes HD validées : `assets/pilot_ch06/lili_pollen_hd_talk.png`, `assets/anime_2d/lili_fly_hd_talk.png`, `lili_lantern_hd_talk.png`.
  - Bibliothèque de poses `production/pose_library/` : 10 orientations (`three_quarter_r`, `front`, `three_quarter_l`, `profile_r`, `profile_l`, `three_quarter_back_r`, `three_quarter_back_l`, `back`, `high_angle`, `low_angle`) + 9 variantes (`fly`, `hold_lantern`, `winter_bonnet`, `laugh`, `read_map`, `hug_poppy`, `landing_prep`, `forage_reach`, `sleep`).
    - **Anomalie alpha détectée :** `three_quarter_r/full_closed.png` et `three_quarter_r/full_blink.png` contiennent un carré opaque blanc `(128..895)` au centre du canevas `1024×1024` (bien que les coins soient transparents `0`), contrairement à `full_talk.png`, `profile_r/full_talk.png`, `three_quarter_l/full_talk.png`, `landing_prep.png`, `forage_reach.png` et `fly.png` qui sont détourés proprement.
  - Décors peints : 14 keyframes `ghibli_film/keyframes/` + 13 nouvelles planches `production/scenes/new_plates/` + cartes de profondeur `ghibli_film/depth_maps/`.
  - Acteurs secondaires : `bee_friend_hd.png`, `butterfly_orange_hd.png`, `butterfly_purple_hd_talk.png`, sprites `tulipes`, `marguerites`, `roses`, `fleur_rose`, `lapin`, `oiseau_bleu`, `poussin`, `ecureuil`, `coccinelle` (triplets `closed/talk/blink`).
  - Voix françaises locales : **50 fichiers WAV 48 kHz** dans `production/audio_v6/voices/` + 5 masters dans `tts-audio-suite-studio/outputs_abeille_voyageuse/` (`Qwen3-TTS 1.7B VoiceDesign` et `ChatterBox Official 23-Lang v3`).

---

## 2. Diagnostic quantitatif des 21 scènes V6

Mesures extraites directement depuis `L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6_Partage.mp4` (échantillonnage toutes les 6 images, `320×180`, voir `audit_v6_stats.json`) :

| Scène | Durée | Luma moy. | Sat. moy. | Diff (pas 6f) | Titre V6 |
|---|---:|---:|---:|---:|---|
| SC01 | 34,00 s | 0,538 | 0,451 | 4,09 | Ouverture, Prairie & Ruches de Lili |
| SC02 | 24,00 s | 0,467 | 0,499 | 3,88 | Préparation & Porte « À l'aventure ! » |
| SC03 | 22,00 s | 0,517 | 0,478 | 3,31 | Envol sur les Collines Dorées |
| SC04 | 22,00 s | 0,453 | 0,475 | 3,31 | Jardins Parfumés & Ancienne Fontaine |
| SC05 | 18,00 s | 0,534 | 0,520 | 8,27 | Découverte & Immersion Coquelicots (Pilote V6 P1–P4) |
| SC06 | 17,00 s | 0,540 | 0,517 | 4,60 | Rencontre, Butinage & Envol Coquelicots (Pilote V6 P5–P7) |
| SC07 | 28,00 s | 0,588 | 0,416 | 3,12 | Les Tulipes Ballerines Rigolotes |
| SC08 | 24,00 s | 0,592 | 0,495 | 2,32 | Les Marguerites Timides |
| SC09 | 22,00 s | 0,459 | 0,428 | 1,98 | Les Roses Confiture |
| SC10 | 32,00 s | 0,542 | 0,493 | 1,87 | La Sagesse du Vieux Tournesol |
| SC11 | 22,00 s | 0,395 | 0,394 | 2,29 | Belles Découvertes : Cascade & Carte |
| SC12 | 26,00 s | 0,600 | 0,506 | 2,36 | Nouveaux Amis & Pique-Nique |
| SC13 | 26,00 s | 0,576 | 0,369 | 2,07 | La Fleur Rose Fatiguée |
| SC14 | 24,00 s | 0,644 | 0,500 | 2,25 | Le Réveil des Marguerites |
| SC15 | 28,00 s | 0,547 | 0,533 | 3,43 | Le Papillon Violet Perdu |
| SC16 | 26,57 s | 0,457 | 0,531 | 2,23 | Coucher de Soleil & Goutte de Miel |
| SC17 | 32,00 s | 0,518 | 0,529 | 2,70 | Le Secret des Coquelicots |
| SC18 | 39,10 s | 0,323 | 0,627 | 2,86 | Nuit Étoilée, Lanterne & 3 Médaillons |
| SC19 | 36,00 s | 0,533 | 0,514 | 4,00 | Les Aventures aux Quatre Saisons |
| SC20 | 38,27 s | 0,558 | 0,525 | 2,15 | Épilogue & Morale Finale |
| SC21 | 28,00 s | 0,495 | 0,388 | 3,99 | Générique Officiel Cinématographique |

---

## 3. Défauts artistiques, techniques et narratifs constatés (inspection visuelle)

### A. Défauts systémiques majeurs (impactant presque tout le film)
1. **Rayons lumineux artificiels répétitifs (`draw_sunbeams` dans `multiplane_v6.py`)** : éventail radial rigide (`sin(angle * 16.0) ** 3`) plaqué sur la quasi-totalité des 21 scènes, y compris à l'intérieur de la ruche (`SC02`), devant les troncs d'arbres (`SC03`/`SC05`), sur la cascade (`SC11`) et dans la forêt d'automne (`SC19`). Aspect numérique artificiel et répétitif.
2. **Effet « autocollant posé sur une image »** : absence d'étalonnage lumineux contextuel sur Lili. Elle reste éclairée en plein jour jaune vif sur le coucher de soleil rouge (`SC16`), en pleine nuit étoilée (`SC18`), devant la cascade ombragée (`SC11`), dans l'atelier boisé (`SC02`) et sur le générique nocturne (`SC21`).
3. **Découpage 16 parties imparfait (`pose_library/*/parts/`)** : les découpes automatiques + inpainting Navier-Stokes sur image aplatie génèrent des coutures visibles, des bavures claires (`collar`, `leg_r`, `arm_l`) et des chevauchements artificiels lors des rotations de membres (`SC06 f=3861..3889`).
4. **Fleurs procédurales discordantes (`ArticulatedFlower` et `BendingPoppyFlower` dans `multiplane_v6.py`)** : corolles circulaires synthétiques et pétale rouge radial surdimensionné en `SC06`, tranchant brutalement avec la finesse peinte à la gouache des fonds Studio Ghibli.
5. **Lip-sync limité à un binaire ouvert/fermé** : `mouth_closed` / `mouth_talk` (plus `gasp` en SC05 et `laugh` en SC07), sans visèmes différenciés selon les phonèmes français (`O/U`, `A`, `E/I`, `M/B/P`).
6. **Répétition du fond sonore** : même boucle `bgm_meadow.mp3` sur les scènes 02 à 19, spatialisation stéréo faible, rares bruitages organiques fins synchronisés aux actions physiques.

### B. Défauts spécifiques constatés plan par plan (SC01 à SC21)
- **SC01** : contraste insuffisant du titre sur l'aube rayonnante ; Lili de dos (`85%`) flottant sans ancrage spatial clair près des ruches.
- **SC02** : Lili flotte devant la table en bois sans ombre de contact ni appui ; rayons blancs artificiels dans la fenêtre.
- **SC03** : réutilisation de la porte-arbre (`ghibli_bg_02`) après la sortie des ruches en fin de SC02.
- **SC04** : pas d'interaction physique crédible avec l'eau/les gouttelettes de la fontaine.
- **SC05 (audit séquentiel `strip_sc05_takeoff.jpg` & `strip_sc05_wonder.jpg`)** :
  - **Rupture de continuité majeure** : le Plan 1 retourne à la porte-arbre (`ghibli_opening_dawn.png`) *après* la fontaine (`SC04`).
  - **Plan 1 (`f=3090..3118`)** : translation linéaire de Lili devant un fond figé barré par des rayons blancs rigides.
  - **Plan 3 (`f=3360..3388`)** : quasi-immobilité du sprite (seule la bouche claque entre 2 états), encadré par deux fleurs procédurales plates disgracieuses sur un bokeh peint.
- **SC06 (audit séquentiel `strip_sc06_dialogue.jpg` & `strip_sc06_landing_harvest.jpg`)** :
  - **Plan 5 (`f=3624..3652`)** : plan fixe unique de 7 s sans champ-contrechamp ni plan de réaction ; pieds de Lili chevauchant maladroitement le coquelicot peint ; seulement 2 états de bouche.
  - **Plan 6 (`f=3861..3889`)** : **coquelicot procédural géant en dégradé radial** incohérent avec le décor ; étamine flottant comme un autocollant détaché à droite ; glissement des pattes lors de l'atterrissage ; saut vertical du fond et du papillon pendant le recadrage.
- **SC07** : les 4 tulipes sont un unique sprite rigide qui oscille d'un bloc au lieu d'une chorégraphie individuelle.
- **SC08** : sprite de tulipes collé à gauche et sprite de marguerites collé à droite sans intégration au sol.
- **SC09** : aucun gros plan sur Lili respirant le parfum des roses.
- **SC10** : 32 s en plan large quasi fixe sans champ-contrechamp cinématographique ni gros plans de réaction.
- **SC11** : scène sombre (`luma=0,395`), carte carrée rigide non manipulée, vue de dos figée sur la cascade.
- **SC12** : animaux du pique-nique oscillant sur des sinusoïdes indépendantes sans jeu de regard vers Lili.
- **SC13–SC14** : transitions « fanée → éveillée » par simple fondu enchaîné linéaire créant des images fantômes (double exposition des tiges/pétales).
- **SC15** : rupture brutale de lumière (coucher de soleil → midi plein → retour coucher de soleil en SC16).
- **SC16** : Lili plein-jour collée sur un coucher de soleil orangé ; transition brusque dos → 3/4R → face endormie.
- **SC17** : recyclage direct des plans `ghibli_bg_03` / `ghibli_bg_08` sans nouvelle mise en scène.
- **SC18** : éclairage nocturne inexistant sur Lili (jaune diurne éclatant en pleine nuit), 3 médaillons flottants à halos flous.
- **SC19** : coupes franches entre saisons sans transition organique ; Lili plein-jour en automne/hiver *(note positive : le bonnet bleu d'hiver canonique est très réussi)*.
- **SC20** : traînée en cœur composée de points jaunes flous sur des rayons blancs trop marqués.
- **SC21** : rectangle beige opaque rigide à gauche du ciel nocturne, texte débordant/rogné en haut (`85%`), Lili plein-jour gigantesque collée à droite.

---

## 4. Priorités de refonte V7 (démontrées d'abord sur le pilote SC05–SC06)

1. **Supprimer définitivement** les rayons lumineux radiaux artificiels et les fleurs procédurales circulaires plates.
2. **Respect absolu de la continuité** : SC05 P1 part des collines dorées et de la rivière (recadrage sans maison-arbre), enchaînant logiquement après SC04.
3. **Intégration lumineuse réelle** : adaptation de la balance chromatique de Lili à chaque décor, lumière de contour (*rim light*) directionnelle douce et rebond coloré des coquelicots, ombres de contact naturelles et **occultation de premier plan** par de vrais coquelicots extraits des planches peintes.
4. **Animation 2D plus vivante et propre** : utilisation exclusive des poses canoniques HD propres (suppression des coutures de découpe grossières), ailes animées de manière fluide sans fantôme, anticipation, arcs `C²`, volume constant, clignements opaques irréguliers et **visèmes français spectraux** (`closed`, `smile`, `E_I`, `A`, `O_U`, `gasp`).
5. **Réalisation cinématographique** : vrai **champ-contrechamp** sur le dialogue des coquelicots (`5a`/`5b`), **atterrissage et butinage sur le vrai coquelicot peint de `ghibli_bg_08.png`** avec déformation élastique localisée du pétale peint (zéro fleur synthétique !).
6. **Audio cinéma spatialisé** : conservation des voix locales validées, silences narratifs, spatialisation stéréo liée à la position horizontale de Lili, bruitages fins synchronisés (ailes, pétales, brise, carillon subtil), mastering `-16,0 LUFS / -1,0 dBTP`.
