# RAPPORT DE CONTRÔLE QUALITÉ & COMPARATIF V3 → V4 (`Pilote_Coquelicots_7Plans_1080p30_V4.mp4`)

> **Date :** 21/12/2026  
> **Master V4 :** [Pilote_Coquelicots_7Plans_1080p30_V4.mp4](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/masters/Pilote_Coquelicots_7Plans_1080p30_V4.mp4) (`106,80 Mo`, `35,000 s`, `1 050` images exactes)  
> **V3 préservée intacte :** [Pilote_Coquelicots_7Plans_1080p30_V3.mp4](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/masters/Pilote_Coquelicots_7Plans_1080p30_V3.mp4) (`52,68 Mo`, `18,000 s`, `540` images)  
> **Statut ATOM :** Aucun agent/MCP interactif disponible localement ; méthodologie documentée (`osszLHv_ayw`, `qa_ghibli_cadence.py`) réellement appliquée.

---

## 1. Transformation artistique & technique (V3 → V4)

| Dimension | V3 (`18,0 s`, `540f`) | **V4 (`35,0 s`, `1 050f`)** |
|---|---|---|
| **Personnage de Lili** | Sprite HD rigide + swap bouche/yeux simple | **Rig 2D articulé multi-couches (`lili_rig_v4.py`)** : ailes sup/inf indépendantes + flou de vitesse, antennes courbées sur ressort, pupilles mobiles (regard directionnel), paupières/clignements & yeux `^ ^`, sourcils Bézier, **12 expressions**, **6 visèmes français**, *rim light* solaire + *bounce light* rouge |
| **Rythme & durée** | `18,0 s` (plans `2,4–3,0 s`) | **`35,0 s` (`4,0–7,0 s` / plan)** — véritable respiration émotionnelle |
| **Plan 01 (Départ)** | Déjà en vol | Regard horizon → **anticipation accroupie** → décollage en courbe S (`16 Hz` + flou d'aile) |
| **Plan 03 (Émerveillement)** | Sourire fixe sur bokeh | Ralentissement `13→7,8 Hz`, yeux agrandis `×1,20`, antennes redressées, **`Oh…` (Qwen3-TTS)** avec bouche ronde → sourire émerveillé |
| **Plan 04 (Immersion)** | Une seule pose `pollen` | Slalom vertical/latéral dynamique + **bascule naturelle de pose `fly → pollen`** |
| **Plan 05 (Rencontre)** | Monologue Lili seul (`3,0 s`) | **Vrai dialogue à 2 voix (`7,0 s`)** : Lili (Qwen3-TTS) + **coquelicots qui rient et se balancent (`ch_03_seg_03_fleurs.mp3`)**, acting d'écoute & rire final `^ ^` |
| **Plan 06 (Butinage)** | Vol stationnaire + nuage particules | **Atterrissage physique sur pétale rouge pur** (sans visage dupliqué), ombre de contact, **flexion élastique du pétale (`28 px` + rebond)**, **yeux heureux fermés (`^ ^`)**, effets sobres |
| **Plan 07 (Contemplation)** | Envol rapide + fondu `0,95 s` | Envol doux vers l'arc-en-ciel doré + respiration finale + fondu `smootherstep` **`1,15 s`** |
| **Pistes audio séparées** | Mix seul | **4 stems exportés** (`stem_bgm.wav`, `stem_vo_lili.wav`, `stem_vo_fleurs.wav`, `stem_sfx_amb.wav`) + ducking progressif `-5,5 dB` |

---

## 2. Comparatif chiffré complet (1 050 images auditées)

| Indicateur mesuré | V3 | **V4** | Évolution |
|---|---:|---:|---|
| Résolution / Cadence | `1920×1080` / `30/1 CFR` | `1920×1080` / `30/1 CFR` | Conforme |
| Durée / Images | `18,0 s` / `540f` | **`35,0 s` / `1 050f`** | **×1,94** (rythme cinéma) |
| Format pixels / audio | `yuv420p` / `AAC 48 kHz` stéréo | `yuv420p` / `AAC 48 kHz` stéréo | Conforme |
| EBU R128 intégré (`I`) | `-16,0 LUFS` | **`-15,9 LUFS`** | Cible `-16 LUFS` atteinte |
| Plage dynamique (`LRA`) | `1,4 LU` | **`1,4 LU`** | Homogène, zéro pompage |
| Crête vraie (`TP`) / Saturation | `-3,0 dBFS` / `0` clip | **`-2,0 dBFS` / `0` clip** | Marge propre (`<= -1 dBTP`) |
| Écart RMS max entre les 7 plans | `1,7 dB` | **`1,4 dB`** (`-18,2` à `-19,6 dB`) | **0,7 dB** sur P2–P7 |
| Netteté moyenne (Laplacien P1–P7) | `106,6 – 199,7` | **`198,5 – 359,9`** | **×1,6 à ×2,8 plus net** |
| Images noires milieu / Flashes | `0` / `0` | **`0` / `0`** | 100 % propre |
| Doublons (`diff < 0,08`) | `0,19 %` | **`0,10 %`** (`1 / 1 050`) | Fluide natif 30 fps |
| Audit cadence ATOM (`low_delta_held`) | — | **`0,2 %`** (`pulse 18,9 %`) | Vivant et naturel |
| Pics de coupe (`diff > 15`) | `4` | **`5`** (`4.0, 9.0, 13.0, 18.0, 25.0 s`) | Aucun pic parasite (crossfade P7 & fondu final lisses) |

### Détail par plan (V4)
| Plan | Plage (s) | Audio RMS | Peak | Luma | Saturation | Netteté | Mouvement |
|---|---:|---:|---:|---:|---:|---:|---:|
| `01_depart` | `0.0–4.0` | `-19,6 dB` | `-3,2 dB` | `0,511` | `0,380` | `322,6` | `4,27` |
| `02_decouverte` | `4.0–9.0` | `-18,2 dB` | `-2,3 dB` | `0,524` | `0,531` | `277,8` | `5,38` |
| `03_emerveillement` | `9.0–13.0` | `-18,2 dB` | `-2,8 dB` | `0,552` | `0,580` | `317,3` | `3,50` |
| `04_immersion` | `13.0–18.0` | `-18,3 dB` | `-2,0 dB` | `0,510` | `0,591` | `300,2` | `4,87` |
| `05_rencontre` | `18.0–25.0` | `-18,4 dB` | `-3,4 dB` | `0,500` | `0,573` | `359,9` | `3,62` |
| `06_butinage` | `25.0–31.0` | `-18,5 dB` | `-2,8 dB` | `0,575` | `0,552` | `296,3` | `3,11` |
| `07_contemplation` | `31.0–35.0` | `-18,9 dB` | `-3,5 dB` | `0,474` | `0,464` | `198,5` | `4,45` |

---

## 3. Livrables associés
- Planche d'expressions (12 émotions + 6 visèmes FR) : [planche_expressions_lili_v4.png](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v4/refs/planche_expressions_lili_v4.png)
- Planche de poses & couches articulées : [planche_poses_lili_v4.png](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v4/refs/planche_poses_lili_v4.png)
- 4 tests courts d'animation + planche : [tests_contact_sheet_v4.jpg](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v4/tests/tests_contact_sheet_v4.jpg)
- Storyboard 35 s : [STORYBOARD_PILOTE_V4_35S.md](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v4/STORYBOARD_PILOTE_V4_35S.md)
- Planche-contact V4 : [contact_sheet_pilote_v4.jpg](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v4/validation/contact_sheet_pilote_v4.jpg)
- Planche cadence ATOM V4 : [atom_cadence_sheet_v4.jpg](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v4/validation/atom_cadence_sheet_v4.jpg)
- Données JSON : [qa_pilote_v4.json](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v4/validation/qa_pilote_v4.json)

## 4. Limites honnêtes & prochaines évolutions possibles
- **Non vérifié en écoute humaine temps réel :** le flux MP4 n'ayant pas été écouté en streaming inline, pensez à visionner V4 avec le son pour valider subjectivement la synchronisation exacte des visèmes, le timbre des voix (**Qwen3-TTS** + `ch_03_seg_03_fleurs`) et la douceur du ducking musical.
- **Vues supplémentaires (profil pur, dos, plongée, contre-plongée)** : nécessiteront le lancement de **ComfyUI local** (`qwen_image_2.1_turbo_int8_convrot` conditionné sur la planche canonique) pour enrichir le rig sur les 22 scènes du long-métrage.
- **Note historique sur `qa_ghibli_cadence.py` :** renvoie `pass: false` uniquement car le script historique exige `24/1 fps` au lieu de la cible actuelle `30/1 fps`.
