# RAPPORT PILOTE COQUELICOTS V8 — COMPARATIF V6 / V7 / V8

- **Date :** `2026-12-28 18:22:53Z`
- **Master V8 Audio :** `production/masters/Pilote_Coquelicots_V8_Audio_1080p30.mp4` (`42.75 Mo`, `29.0 s`, `870` images)
- **Master V8 Muet (0 dB / `-an`) :** `production/masters/Pilote_Coquelicots_V8_Silent_1080p30.mp4` (`41.78 Mo`, `29.0 s`, `870` images, `0` flux audio)
- **Comparatif Vidéo V6 / V7 / V8 :** `production/v8/pilot_poppy/Comparatif_Pilote_V6_V7_V8_1080p30.mp4`
- **Planche Comparative :** `production/v8/pilot_poppy/comparatif_pilote_strip.jpg`
- **Planche 10 Étapes V8 :** `production/v8/pilot_poppy/pilot_beats_strip.jpg`

---

## 1. Tableau comparatif technique (V6 vs V7 vs V8)

| Critère | Pilote V6 (Référence) | Pilote V7 (Cinéma 2D) | Pilote V8 Audio | Pilote V8 Silent (`-an`) |
|---|---:|---:|---:|---:|
| Résolution & Cadence | `1920×1080` @ `30/1` | `1920×1080` @ `30/1` | **`1920×1080` @ `30/1`** | **`1920×1080` @ `30/1`** |
| Durée / Images | `35.0 s` (`1050 f`) | `32.0 s` (`960 f`) | **`29.0 s` (`870 f`)** | **`29.0 s` (`870 f`)** |
| Codec / PixFmt | `h264` / `yuv420p` | `h264` / `yuv420p` | **`h264` / `yuv420p`** | **`h264` / `yuv420p`** |
| Flux Audio | `1` (`48000 Hz`) | `1` (`48000 Hz`) | **`1` (`48000 Hz`, `fra`)** | **`0` (vidéo seule)** |
| Différence A/V | `0.0 s` | `0.0 s` | **`0.0 s`** (`<= 0.033 s`) | N/A |
| Loudness EBU R128 | `-16.0 LUFS` (`TP -1.1 dB`) | `-16.0 LUFS` (`TP -1.0 dB`) | **`-15.9 LUFS` (`TP -1.5 dB`)** | N/A |
| Architecture personnage | Rig 16p `cv2.inpaint` (bavures) | Monolithique (corps + 2 ailes) | **Hybride 13+ parties + cage souple** | **Identique (`-an`)** |
| Déflexion pétale peint | Fleur radiale synthétique | Pétale peint `cv2.remap` | **`17.4124 px` (`PetalPhysicsSpring`)** | **Identique** |
| Continuité panier (`forage_reach`) | N/A | Disparition (~1,7 s en P6) | **`100%` (`min_area = 20498 px`)** | **Identique** |
| `max_jerk` / Clignements | N/A | N/A | **`0.91524 px/f³` / `std=1.2931 s`** | **Identique** |
| Lip-sync FR | Binaire | Spectral FFT | **`lag = 0 f`, `silent_closed = 1.0`** | N/A |

---

## 2. Découpage cinématographique en 10 étapes & Handoff `sc_05` / `sc_06`

- **Frontière exacte pour le film complet M5 :**
  - **`sc_05` (`0.00–13.50 s`, `405` images `0..404`)** : Étapes `B01..B05` (`sc_05_handoff_v8.mp4` + `sc_05_audio_48k.wav`)
  - **`sc_06` (`13.50–29.00 s`, `465` images `405..869`)** : Étapes `B06..B10` (`sc_06_handoff_v8.mp4` + `sc_06_audio_48k.wav`) — prête pour l'insertion de la réplique `fleurs_bienvenue_48k.wav` en champ-contrechamp après l'étape 9 dans M5 sans aucune duplication.

| Étape | Segment | Intervalle | Cadrage (`shot-director`) | Intention & Action | `max_jerk` |
|---|---|---|---|---|---:|
| `B01` | sc_05 | 0.00–3.00 s (`0..89`) | Wide/Establishing -> Pan | Decouverte du coquelicot | `0.11983` |
| `B02` | sc_05 | 3.00–5.20 s (`90..155`) | Medium Close-Up | Reaction regard et antennes | `0.01283` |
| `B03` | sc_05 | 5.20–7.70 s (`156..230`) | Medium Tracking + Occlusion | Ralentissement du vol | `0.16216` |
| `B04` | sc_05 | 7.70–11.20 s (`231..335`) | POV/OTS + Reaction Close-Up | Observation de la fleur | `0.01894` |
| `B05` | sc_05 | 11.20–13.50 s (`336..404`) | Medium Low-Angle | Preparation atterrissage | `0.09652` |
| `B06` | sc_06 | 13.50–15.10 s (`405..452`) | Close-Up Touchdown | Pose naturelle | `0.91524` |
| `B07` | sc_06 | 15.10–17.10 s (`453..512`) | Tight Macro Close-Up | Reaction petale au poids | `0.0` |
| `B08` | sc_06 | 17.10–21.10 s (`513..632`) | Close-Up Action | Recolte du pollen | `0.00155` |
| `B09` | sc_06 | 21.10–25.30 s (`633..758`) | Emotional 85mm Bokeh CU | Emerveillement | `0.00244` |
| `B10` | sc_06 | 25.30–29.00 s (`759..869`) | Medium -> Wide Pull-Back | Decollage | `0.17477` |

---

## 3. Placements audio vérifiés (`48 kHz` stéréo, `-16.0 LUFS`)

- **Silence contemplatif (Étape 4) :** `7.70–9.20 s` — musique atténuée avec douceur, respiration calme avant la surprise.
- **`lili_oh_gasp_qwen3_48k.wav` (`0.420 s`) :** `9.30–9.72 s` (Étape 4), visème `gasp` synchronisé (`lag = 0 f`).
- **`02_lili_coquelicots_emerveillement_qwen3_vd.wav` (`2.777 s`) :** `21.30–24.08 s` (Étape 9 `21.10–25.30 s`), laissant **`1.22 s` de respiration** avant l'étape 10 (`Décollage`).
- **Lisibilité à `0 dB` (Export Silent) :** chaque intention (curiosité par déclenchement décalé regard→antennes→tête→corps, surprise, préparation de pose, contact sur pétale souple, butinage au panier, émerveillement, impulsion d'envol) reste pleinement lisible sans son.
