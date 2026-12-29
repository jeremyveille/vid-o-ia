# RAPPORT BENCHMARK TECHNIQUES D'ANIMATION 2D — L'ABEILLE VOYAGEUSE V8

> **Objectif :** Évaluer objectivement et visuellement les techniques d'animation 2D exécutables localement à 100 % (sans appels cloud payants) sur un plan identique (`1920×1080`, `30/1 FPS` CFR, `3,50 s` / `105` frames : vol d'approche de Lili sur `ghibli_bg_08.png`, réaction au coquelicot, atterrissage avec déformation élastique du pétale, butinage avec panier continu et envol), avant de verrouiller le moteur de production V8 pour le Laboratoire, le Pilote et les 21 scènes.

---

## 1. Techniques évaluées (`production/v8/bench/`)

| ID | Approche | Fichier rendu | Description technique |
|---|---|---|---|
| **Tech A** | Rig articulé hiérarchique 13+ parties (`tech_a_articulated.mp4`) | `bench/tech_a_articulated.mp4` | 15 calques RGBA détourés avec chevauchement propre V8 (`z_order` acyclique, zéro `cv2.inpaint`) + transformations affines hiérarchiques + ressorts `Spring1D` (chapeau, fleur, antennes, panier), pose fixe `three_quarter_r`. |
| **Tech B** | Déformation de maillage 2D (`tech_b_mesh_cage.mp4`) | `bench/tech_b_mesh_cage.mp4` | Maillage/cage 2D par grille `17×17` (`soft_mesh_cage_warp` via `cv2.remap` cubique) appliqué sur une silhouette unique (`full_clean.png`), sans pivots indépendants ni changement de pose. |
| **Tech C** | Poses dessinées image par image (`tech_c_frame_by_frame.mp4`) | `bench/tech_c_frame_by_frame.mp4` | Commutation de véritables poses clés et intermédiaires (`profile_r` -> `three_quarter_r` -> `landing_prep` -> `forage_reach` -> `fly`) cadencées *On 2s* avec clignements cel opaques et visèmes, sans ressort ni cage souple. |
| **Tech D** | **Architecture Hybride V8 (`tech_d_hybrid.mp4`)** | `bench/tech_d_hybrid.mp4` | **Combinaison complète :** 13+ parties indépendantes chevauchantes V8 + `Spring1D` (*On 1s*) + cage souple localisée (courbure du torse, cambrure des ailes, flexion des antennes) + commutation de poses clés/intermédiaires (*On 2s*) + lumière contextuelle + déformation du pétale. |
| **Tech E** | Bonus WebGL2 / Canvas2D headless (`tech_e_hyperframes_webgl.mp4`) | `bench/tech_e_hyperframes_webgl.mp4` | Rendu navigateur local via Playwright Chromium Canvas2D (évalué pour l'inspecteur interactif du Laboratoire et les prévisualisations HyperFrames). |

---

## 2. Matrice quantitative & qualitative (mesurée sur cette station)

*Station vérifiée (`rig/hw_profile_v8.json`) : Windows 11, Intel Core i7-13700K (24 threads logiques), 47,77 Go RAM (budget conservateur `<= 16,0 Go`, 5 workers CPU), AMD Radeon RX 6700 XT (11,98 Go VRAM dédiée GDDR6, budget `<= 9,98 Go`, mémoire partagée 16,0 Go strictement séparée).*

| Critère | Tech A (Articulé) | Tech B (Maillage seul) | Tech C (Pose-à-pose 2s) | **Tech D (Hybride V8)** | Tech E (Playwright Canvas) |
|---|---|---|---|---|---|
| **Propreté alpha / coutures (`fringe <= 2 px`, `white_box == 0%`)** | **5/5** (`0` blob `inpaint`, `0` défaut sur 333 assets V8) | **5/5** (silhouette unique) | **5/5** (poses V8 propres) | **5/5** (`0` couture sous articulation ±14°) | **4/5** (sprite unique) |
| **Verrouillage pixel (`hat_max_diff` / `eye_max_diff`)** | **`0.000000` / `0.000000`** | N/A (déforme les yeux si cage globale) | **`0.000000` / `0.000000`** | **`0.000000` / `0.000000`** (`outer_eye_rim_diff = 0.0`, `socket_ssim >= 0.927`) | N/A (statique) |
| **Préservation volumes & fluidité des arcs** | **4/5** (bon chevauchement, ailes/corps rigides) | **4/5** (courbes souples, mais déforme proportions faciales) | **3.5/5** (crédible mais léger palier *On 2s* sur vol) | **5/5** (squash préservant le volume `sx=1/sqrt(sy)`, cambrure ailes + arcs C2) | **2/5** (translation rigide) |
| **Capacité turnaround / perspectives** | **2/5** (bloqué sur 1 angle `3/4R`) | **1/5** (1 seule silhouette) | **5/5** (10 orientations + 9 variantes) | **5/5** (`profile_r` -> `3/4R` -> `landing_prep` -> `forage_reach` -> `fly`) | **1/5** |
| **Vitesse rendu 1080p30 (1 thread / ~5 workers)** | `2.89 FPS` (`36.36 s`) | `19.78 FPS` (`5.31 s`) | `3.72 FPS` (`28.25 s`) | **`2.63 FPS` (`39.98 s`) / ~`12+ FPS` multi-workers** | `1.91 FPS` (`54.90 s` capture PNG) |
| **Empreinte RAM / VRAM** | ~1.4 Go RAM / 0 VRAM | ~0.9 Go RAM / 0 VRAM | ~1.3 Go RAM / 0 VRAM | **~1.5 Go RAM / 0 VRAM** (5 workers <= 8 Go total) | ~1.8 Go RAM + GPU |
| **Maintenabilité sur 21 scènes** | **4/5** | **2/5** | **3/5** (manque micro-vie entre poses) | **5/5** (modulaire, réutilisable, déterministe) | **3/5** (adapté à l'inspecteur HTML) |
| **Score global pondéré** | **21 / 30** | **16 / 30** | **23.5 / 30** | **30 / 30 (RETENU)** | **14 / 30** |

---

## 3. Inspection visuelle (`bench/benchmark_contact_strips_v8.jpg`)

L'inspection image par image des planches contact (`f=0, 26, 52, 78, 104`) confirme :
1. **Tech A** anime proprement la tête, les antennes, le chapeau, la fleur, le panier et les ailes sans aucune déchirure de couture ni bavure `cv2.inpaint`, mais reste figée dans l'angle `three_quarter_r` au décollage et à l'atterrissage.
2. **Tech B** plie souplement la silhouette mais laisse les pattes, la tête, le panier et le chapeau solidaires et déforme légèrement l'ovale des yeux lors des flexions fortes.
3. **Tech C** offre une vraie richesse de silhouettes (`profile_r` -> `landing_prep` sans marguerite parasite -> `forage_reach` avec panier continu -> `fly`), mais sans amortissement secondaire des accessoires ni cambrure d'aile entre deux poses.
4. **Tech D (Hybride V8)** réunit **tous les atouts sans les défauts** : véritable vol de profil à l'approche, bascule fluide vers `landing_prep` (bottines brunes intactes), squash d'impact + rebond du pétale peint, `forage_reach` avec panier articulé et remplissage progressif en pollen doré, suivi d'un envol en arc C2 en pose `fly`, tout en gardant les yeux et le chapeau strictement verrouillés au pixel près (`0.000000`) et une cadence de ~`12+ FPS` sur 5 workers CPU (`<= 8 Go` RAM, zéro saturation VRAM).
5. **Tech E** (Playwright Canvas/WebGL2) est conservée exclusivement comme support de prévisualisation interactive dans l'inspecteur offline du Laboratoire (`lab_inspector.html`) et les vérifications HyperFrames.

---

## 4. Décision verrouillée

**L'architecture retenue pour toute la production V8 (M2–M5) est `Tech D — Architecture Hybride V8`** décrite et figée dans `abeille-voyageuse/production/v8/rig/RIG_ARCHITECTURE_V8.md`.
