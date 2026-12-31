# DIAGNOSTIC COMPLET V10 & PLAN DE RÉALISATION V11 — *L'Abeille Voyageuse*

> **Date :** `2026-12-31`  
> **Master V10 analysé (préservé intact) :** `production/masters/L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V10_1080p30_Partage.mp4` (`556,185 s` / `9 min 16,19 s`, `292,46 Mo`, `1920×1080 @ 30/1` CFR, `20` chapitres MP4, `Peak -1,3 dBFS`).  
> **Planches d'audit visuel intégral inspectées :** `production/v11/audit/v10_full_part1.jpg` (`00:00–04:40`) et `production/v11/audit/v10_full_part2.jpg` (`04:40–09:16`).  
> **Références canoniques verrouillées :** `assets/actors/lili_pollen.png`, `lili_fly.png`, `lili_lantern.png` + `9` variantes rig HD validées.  
> **Ressources réelles mesurées :** `47,77 Go` RAM (`32,83 Go` libre), `1 090 Go` disque libre, `AMD Radeon RX 6700 XT` (`12 Go` VRAM dédiée GDDR6), `Node v22.12.0`, `HyperFrames 0.9.107`, `Playwright`, `FFmpeg`, **`8/8` plans MiniMax H3 non-turbo (20 étapes)** déjà produits dans `production/v9/comfy/outputs_minimax/`.

---

## 1. Diagnostic précis scène par scène de la V10 (timecodes réels)

| Chapitre / Scène | Timecode V10 | Gravité | Défauts observés sur images réelles | Cause probable | Correction V11 appliquée |
|---|---|---|---|---|---|
| **`sc_01`** Ouverture, Prairie & Ruches | `00:00–00:34` | **Haute** | Plan large fixe de `~20 s` (`00:14–00:28`) ; Lili fait un aller-retour type sprite coulissant (`00:21` dos figé). | Plan unique V8 sans changement d'échelle ni souffle végétal. | Découpage 3 plans motivés (ouverture aube → approche ruches → gros plan joyeux), vent multicouche + grains dorés + mouvement caméra doux. |
| **`sc_02`** Atelier & Porte | `00:34–00:58` | **Haute** | Lili reste posée quasiment au même endroit près de la table (`00:35–00:42`). | Plan fixe intérieur sans push-in émotionnel ni poussières de soleil. | Push-in doux sur la carte & le pot de miel, rayons d'aube vivants, transition motivée vers l'envol extérieur. |
| **`sc_03`** Collines Dorées | `00:58–01:20` | **Moyenne** | Glissement horizontal linéaire gauche→droite (`00:56–01:10`). | Travelling plat sans courbe ni profondeur d'air. | Travelling latéral dynamique multi-couches + pollen/herbes filantes au premier plan + nuages/brise douce. |
| **`sc_04`** Ancienne Fontaine | `01:20–01:42` | **Haute** | Caméra **figée 22 s** (`01:17–01:38`) ; Lili traverse horizontalement avec une pose quasi constante. | Décor fixe hérité de V8. | Alternance plan d'ensemble → push-in sur le filet d'eau scintillant → recul doux, reflets d'eau et brume fine animés. |
| **`sc_05–06`** **Les Coquelicots (PILOTE)** | `01:42–02:06.5` | **Critique / Priorité 2** | LTX-2 `768×448` plus mou que le `1080p` natif ; raccord macro `forage` légèrement heurté. | Source `768×448` upscalée lanczos simple ; transitions rapides sans vraie flexion continue. | **Refonte V11 hybride MiniMax H3 non-turbo (5 plans)** + **`v11_cel_restore`** (restauration d'encrage edge-aware + stabilisation temporelle) + POV plongeant + lip-sync FR parisien `1080p` natif (`S09`). |
| **`sc_07`** Tulipes Ballerines | `02:06.5–02:34.5` | **Haute** | **Plan large figé 28 s** (`02:06–02:27`), Lili quasi immobile à gauche. | Absence totale de contre-champ/recadrage sur les tulipes. | Découpage 3 échelles (large → rapproché tulipes dansantes → réaction joyeuse), pétales flottants et vent déphasé. |
| **`sc_08`** Marguerites Timides | `02:34.5–02:58.5` | **Haute** | **Plan figé 24 s** (`02:34–02:55`), Lili centrée sans respiration de caméra. | Plan unique sans variation de cadrage. | Push-in chaleureux sur les marguerites, recadrage dialogue, balancement doux et poussière solaire. |
| **`sc_09`** Roses Confiture | `02:58.5–03:20.5` | **Moyenne** | Bon gros plan à `03:16`, mais `03:02–03:09` stagne dans le même plan large. | Première moitié trop statique. | Ouverture en panoramique lent vers le pot de confiture → gros plan macro préservé → recul doux vers l'horizon tournesol. |
| **`sc_10`** Vieux Tournesol | `03:20.5–03:52.5` | **Haute** | **32 s** sur un cadrage quasi identique (`03:23–03:44`), changement brutal d'échelle du tournesol. | Saut d'échelle non motivé. | Approche progressive (respectueuse contre-plongée douce) → plan d'écoute rapproché → respiration finale. |
| **`sc_11`** Cascade & Carte | `03:52.5–04:14.5` | **Haute** | Décor cascade **figé 22 s** (`03:51–04:05`), eau trop statique. | Absence d'animation d'embruns/scintillements. | Reflets & embruns subtils animés, arc-en-ciel doux vivant, mouvement latéral/vertical motivé de la caméra. |
| **`sc_12`** Pique-Nique | `04:14.5–04:40.5` | **Haute** | **Plan table figé 26 s** (`04:12–04:33`). | Aucun mouvement d'appareil ni vie atmosphérique. | Découpage doux 3 plans (ensemble → gros plan convivial lapin/Lili/miel → élargissement), poussières dorées et brise. |
| **`sc_13`** **La Fleur Rose Fatiguée (PILOTE)** | `04:40.5–05:05.1` | **Critique / Priorité 1** | **Téléportation à `04:47`** (Lili soudain collée à la fleur) + **fondu lumineux artificiel à `04:54–05:01`** au lieu d'un vrai redressement organique de la tige. | Coupe sèche vers `ltx2_tired_approach` + transition masque/glow `botanical_v10.py`. | **Refonte complète V11 (7 plans continus A–G)** utilisant **`minimax_tired_approach` → `minimax_tired_listen` → `minimax_tired_awaken`** (vrai redressement organique de la tige & épanouissement des pétales sous pluie d'or !) + **`v11_cel_restore`** + lip-sync FR parisien `1080p` natif + scène **Three.js r186** (`threejs/lili_stage_v11.html`). |
| **`sc_14`** Réveil des Marguerites | `05:05.1–05:29.1` | **Haute** | **24 s** quasi fixes (`05:08–05:22`), saut de taille sur les marguerites. | Coupes sèches sans respiration caméra. | Travelling latéral lent + push-in tendre + poussière de pollen or chaud. |
| **`sc_15`** Papillon Violet Perdu | `05:29.1–05:57.1` | **Haute** | **28 s** figés (`05:29–05:43`), Lili immobile à gauche face au papillon. | Plan large unique. | Alternance plan d'ensemble étang → plan rapproché émotionnel → ouverture dorée du crépuscule, reflets d'eau vivants. |
| **`sc_16`** Coucher de Soleil & Miel | `05:57.1–06:23.4` | **Haute** | **26 s** figés (`05:57–06:18`) sur le coucher de soleil rose. | Aucune respiration de caméra ni particules crépusculaires. | Très lent push-in poétique vers la goutte de miel, rayons d'or respirants, poussières ambrées lentes. |
| **`sc_17`** Secret des Coquelicots | `06:23.4–06:55.4` | **Moyenne** | Répétition visuelle proche de `sc_05–06`, arc-en-ciel trop fixe (`06:25–06:46`). | Manque de différenciation chromatique et rythmique. | Panoramique contemplatif lent, scintillements or chaud, variation d'échelle en fin de séquence. |
| **`sc_18`** Nuit Étoilée & Lanterne | `06:55.4–07:34.2` | **Haute** | `07:14` dos figé + **`07:21` médaillons ronds flottants rigides** style diaporama. | Superposition statique héritée de V8. | Halo lanterne chaud vivant, ciel étoilé scintillant, respiration caméra nocturne douce et fondu atmosphérique soigné. |
| **`sc_19`** Quatre Saisons | `07:34.2–08:10.2` | **Moyenne** | Bonne variété saisonnière (`07:35–07:56`), mais particules & caméra un peu rigides. | Manque de dynamique saisonnière (pétales/vent/feuilles/neige). | Particules dédiées par saison (pétales roses printemps, embruns été, feuilles ambrées automne, flocons doux hiver) + drift caméra fluide. |
| **`sc_20`** Épilogue & Morale | `08:10.2–08:48.2` | **Haute** | **38 s** sur le même plan de prairie (`08:10–08:38`) ! | Aucun recul de conclusion ni dynamique de fin. | Push-in chaleureux → très lent **pull-back poétique** sur les ruches dorées + nuages/brise/poussières d'or. |
| **`credits_final`** Générique | `08:48.2–09:16.2` | **Faible** | Propre et lisible ; légers reflets statiques. | — | Ciel étoilé subtilement vivant + encodage `bt709` haute précision. |

---

## 2. Comparaison V8 / V9 / V10 / MiniMax H3 (choix des meilleures sources)

- **MiniMax H3 non-turbo (20 étapes, `672×384@24`, 8 plans déjà rendus)** surpasse nettement `LTX-2 19B Distilled` sur :
  1. **La continuité spatiale & physique** (`minimax_tired_approach` → `minimax_tired_listen` → `minimax_tired_awaken` : **zéro téléportation**, **vrai redressement organique continu de la tige** et épanouissement des pétales sous pluie d'or !).
  2. **L'acting facial & corporel de Lili** (`minimax_poppy_react` : clignement doux → yeux plissés → « Oh ! » émerveillé ; `minimax_tired_listen` : hochement empathique ; `minimax_poppy_takeoff` : crouch → clap d'ailes → pétale détaché).
  3. **La parallaxe réelle** (`minimax_poppy_fly` : coquelicots souriants défilant en avant-plan).
  4. **L'identité canonique** (100 % conforme à `lili_pollen.png` / `lili_fly.png` sur les 8 plans).
- **Point faible des sources MiniMax H3 :** résolution native `672×384` (vs `1920×1080` pour le rig). **Solution V11 :** pipeline `v11_cel_restore` (upscaling Lanczos 2× + filtrage bilatéral doux des aplats aquarelle + accentuation d'encrage **masquée uniquement sur les contours sombres de l'animation 2D** + stabilisation temporelle légère + harmonisation colorimétrique `bt709`).
- **Scène interactive & 2.5D Three.js r186 (`/threejs-animation`) :** `production/v11/threejs/lili_stage_v11.html` démontre le moteur multiplan 2.5D temps réel conforme à `threejs-animation` (`THREE.Timer`, `AnimationMixer`, `InterpolateSmooth`/`Bezier`, `makeClipAdditive`, overrides procéduraux *après* `mixer.update()`, morph targets pétales/tige et particules pollen).

---

## 3. Livrables V11 prévus (`abeille-voyageuse/production/masters/` & `v11/`)

- `Pilote_Fleur_Fatiguee_V11_1080p30.mp4` (7 plans continus A–G, ~`24,2 s`)
- `Pilote_Coquelicots_V11_1080p30.mp4` (8 plans poétiques, ~`26,8 s`)
- `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_Master_1080p30.mp4` (`CRF 15`, haute qualité)
- `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_1080p30_Partage.mp4` (`CRF 21`, partage optimisé)
- `Rapport_QA_V11.md`, `Comparatif_V10_V11.md`, vidéos comparatives synchronisées V10/V11 & planches avant/après.
