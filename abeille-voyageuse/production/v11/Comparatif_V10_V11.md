# COMPARATIF V10 vs V11 — *L'Abeille Voyageuse*

> **Date :** `2026-12-31`  
> **Comparaison directe :** `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V10_1080p30_Partage.mp4` (`292,46 Mo`, `556,19 s`) vs `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_1080p30_Partage.mp4` (`277,40 Mo`, `558,13 s`) & **`V11_Master`** (`714,55 Mo`, `CRF 15`).

---

## 1. Tableau Comparatif Global

| Critère | V10 (Précédente) | V11 (Nouvelle) | Gain concret pour le spectateur |
|---|---|---|---|
| **Pilote Coquelicots (`sc_05–06`)** | `LTX-2 19B` (`768×448`, unsharp global) | **5 plans `MiniMax H3 non-turbo 20 steps` + `v11_cel_restore` + POV + lip-sync `S09`** | Parallaxe réelle sur coquelicots souriants, clignement/« Oh ! » hyper expressif, vraie flexion pétale, récolte dorée, envol arc-en-ciel avec pétale détaché |
| **Pilote Fleur Fatiguée (`sc_13`)** | Coupe brusque (`04:47`) + masque/glow lumineux artificiel | **7 plans continus `A→G` avec `MiniMax H3 non-turbo` (`approach → listen → awaken`) + `v11_cel_restore` + lip-sync `S05`** | **Zéro téléportation**, vrai jeu d'écoute empathique, **vrai redressement organique continu de la tige et des pétales sous pluie d'or** |
| **Upscaling des plans IA** | Lanczos + unsharp global (`Laplacien 40,5`, léger halo) | **`v11_cel_restore`** (bilatéral doux + Lanczos 2 passes + Sobel ink-aware + anti-shimmer EMA, `Laplacien 40,8`) | Contours encrés nets façon cel 2D, ciels aquarelle lisses sans bruit ni scintillement |
| **18 autres scènes du film** | Nombreux plans larges figés `20–38 s` (`sc_01, 04, 07, 08, 10, 11, 12, 14, 15, 16, 20`) | **Passe `redirect_scenes_v11.py`** : mouvements Hermite C1 motivés, respiration caméra douce, pollen/brume/pétales/feuilles/neige/étoiles, halos & vignette | Fin des plans « morts » ; atmosphère vivante cohérente sur les `9 min 18 s` |
| **Scène 3D/2.5D interactive** | — | **`threejs/lili_stage_v11.html` (Three.js r186)** | Modèle organique temps réel (tige segmentée + morph targets pétales + pollen + `AnimationMixer`) |
| **Livraison Master + Partage** | Partage seul (`CRF 21`, `292,46 Mo`) | **Master `CRF 15` (`714,55 Mo`) + Partage `CRF 21` (`277,40 Mo`)** | Archivage haute qualité + partage léger prêt à diffuser |
| **Audio & Loudness** | `Peak -1,3 dBFS`, `LRA 9,7 LU` | **`-16,0 LUFS`, `TP -1,4 dBFS`, `LRA 7,0 LU`, `48 kHz fra`** | Normalisation globale EBU R128 2 passes sur tout le film |
| **Noirs / Gel** | `blk=0` / `frz<=1` (pilotes) | **`0` noir en cours de film** (seul le fondu final `557,77–558,03 s`), **`0` freeze > 2 s** | Intégrité technique vérifiée de bout en bout |

---

## 2. Journal des Plans Corrigés (timecodes V11 approximatifs)

| Chapitre V11 | Timecode V11 | Nature de la correction |
|---|---|---|
| `sc_01`–`sc_04` | `00:00–01:42` | Camera Hermite multi-clés, poussière dorée matinale / brume fontaine, respiration douce |
| **`sc_05–06`** | **`01:42–02:08.8`** | **Remplacement complet par `Pilote_Coquelicots_V11_1080p30.mp4`** (`8` plans, MiniMax H3 + `v11_cel_restore` + POV + lip-sync FR) |
| `sc_07`–`sc_12` | `02:08.8–04:42.8` | Push-ins émotionnels, travellings doux, pétales/brume cascade/pollen doré, rupture des plans fixes `22–32 s` |
| **`sc_13`** | **`04:42.8–05:07.0`** | **Remplacement complet par `Pilote_Fleur_Fatiguee_V11_1080p30.mp4`** (`7` plans continus `A→G`, zéro téléportation, vrai redressement organique de la tige) |
| `sc_14`–`sc_17` | `05:07.0–06:57.3` | Mouvements doux crépusculaires, lueurs ambrées, pollen & pétales |
| `sc_18` | `06:57.3–07:36.1` | Étoiles scintillantes, halo lanterne chaud respirant, vignette nocturne douce |
| `sc_19` | `07:36.1–08:12.1` | **Particules saisonnières dédiées** (pétales roses → pollen → feuilles ambrées → flocons neige) |
| `sc_20` | `08:12.1–08:50.1` | Push-in chaleureux puis **pull-back poétique final** sur les ruches dorées |
| `credits_final` | `08:50.1–09:18.1` | Étoiles subtilement vivantes, générique lisible + fondu final |

---

## 3. Comparatifs Vidéo & Planches Générés (`production/v11/comparisons/` & `qa/`)

- [Comparatif_Fleur_Fatiguee_V10_vs_V11_1080p30.mp4](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v11/comparisons/Comparatif_Fleur_Fatiguee_V10_vs_V11_1080p30.mp4)
- [Comparatif_Coquelicots_V10_vs_V11_1080p30.mp4](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v11/comparisons/Comparatif_Coquelicots_V10_vs_V11_1080p30.mp4)
- [Comparatif_Extrait_V10_vs_V11_Coquelicots_1080p30.mp4](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v11/comparisons/Comparatif_Extrait_V10_vs_V11_Coquelicots_1080p30.mp4)
- [Comparatif_Extrait_V10_vs_V11_Fleur_Fatiguee_1080p30.mp4](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v11/comparisons/Comparatif_Extrait_V10_vs_V11_Fleur_Fatiguee_1080p30.mp4)
- Planches : `pilote_fleur_fatiguee_v11_strip.jpg`, `pilote_coquelicots_v11_strip.jpg`, `v11_full_part1.jpg`, `v11_full_part2.jpg`, `upscale_benchmark_v11.jpg`.
