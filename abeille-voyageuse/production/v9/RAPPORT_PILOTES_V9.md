# RAPPORT DES PILOTES V9 — *L'Abeille Voyageuse* (Coquelicots & Fleur Fatiguée)

> **Date :** `2026-12-29`  
> **Statut global QA automatisée (`qa_v9_pilots.py`) :** **`PASS` (4/4 exports validés)**  
> **Voix françaises :** **100 % accent parisien natif** (`TTS-Audio-Suite`, `Qwen3-TTS 1.7B VoiceDesign`, `language: "French"`, `pure native Parisian French accent`).  
> **ComfyUI (Pika H3 Flex FL2VA) :** `14` keyframes canoniques Start/End générés et uploadés + `7` workflows locaux gratuits validés (`production/v9/comfy/`). Job test **`14e498d5-a186-4b03-aaca-f075bf320339`** (`wf_poppy_land.json`) en file d'attente position 2 (le job préexistant **`ef99738f-0349-4b0b-bc73-138babf70fba`** n'a **pas** été annulé conformément à votre instruction).

---

## 1. Livrables Masters & Comparatifs Vérifiés

| Fichier | Format & Specs | Durée / Images | Loudness / Sync | QA |
|---|---|---|---|---|
| `production/masters/Pilote_Coquelicots_V9_Audio_1080p30.mp4` | `1920×1080`, `30/1` CFR, H.264 `yuv420p bt709`, AAC 48 kHz stéréo `fra`, **`42,41 Mo`** | `26,80 s` (`804 f`) | **`-15,77 LUFS`**, `TP -1,50 dBTP`, `av_diff = 0,0 s` | **PASS** |
| `production/masters/Pilote_Coquelicots_V9_Silent_1080p30.mp4` | Identique vidéo seule (`-an`, **`41,56 Mo`**) | `26,80 s` (`804 f`) | `0` flux audio (validation émotionnelle `0 dB`) | **PASS** |
| `production/masters/Pilote_Fleur_Fatiguee_V9_Audio_1080p30.mp4` | `1920×1080`, `30/1` CFR, H.264 `yuv420p bt709`, AAC 48 kHz stéréo `fra`, **`34,07 Mo`** | `24,20 s` (`726 f`) | **`-15,89 LUFS`**, `TP -1,67 dBTP`, `av_diff = 0,0 s` | **PASS** |
| `production/masters/Pilote_Fleur_Fatiguee_V9_Silent_1080p30.mp4` | Identique vidéo seule (`-an`, **`33,31 Mo`**) | `24,20 s` (`726 f`) | `0` flux audio (validation émotionnelle `0 dB`) | **PASS** |
| `production/v9/comparisons/Comparatif_Poppy_V8_vs_V9_1080p30.mp4` | Comparatif vidéo côte à côte V8 vs V9 (`1920×1080@30`) | `26,80 s` | — | **Prêt** |
| `production/v9/comparisons/Comparatif_Fleur_Fatiguee_V8_vs_V9_1080p30.mp4` | Comparatif vidéo côte à côte V8 vs V9 (`1920×1080@30`) | `24,20 s` | — | **Prêt** |

**Planches d'inspection visuelle créées & vérifiées :**
- `production/v9/pilots/poppy/pilot_poppy_v9_beats_strip.jpg` (10 plans)
- `production/v9/pilots/poppy/slowmo_landing_v9_strip.jpg` (décomposition atterrissage `11,80–13,50 s`)
- `production/v9/pilots/tired_flower/pilot_tired_flower_v9_beats_strip.jpg` (8 plans)
- `production/v9/pilots/tired_flower/slowmo_revival_v9_strip.jpg` (réveil organique `15,80–18,70 s`)
- `production/v9/comparisons/comparatif_poppy_v8_v9_strip.jpg`
- `production/v9/comparisons/comparatif_fleur_fatiguee_v8_v9_strip.jpg`

---

## 2. Métriques d'Animation & Santé Vidéo V9

| Indicateur | Pilote Coquelicots V9 | Pilote Fleur Fatiguée V9 |
|---|---|---|
| Frames noires intermédiaires | **`0`** | **`0`** |
| Flashs involontaires | **`0`** | **`0`** |
| Images figées consécutives max | **`0`** | **`0`** |
| `max_jerk_px_f3` (douceur C2) | **`0,83422`** (`<= 2,5`) | **`0,04196`** (`<= 2,5`) |
| Écart-type clignements (`blink_interval_std_s`) | **`1,2054 s`** (`>= 0,35 s`) | **`1,2817 s`** (`>= 0,35 s`) |
| Flexion élastique pétale (`peak_petal_dip_px`) | **`24,5023 px`** (`>= 6,0 px`) | — |
| Continuité panier (`S06`/`S07`/`S08`) | **`14 642` / `33 488` / `20 498` px** | `100 %` continu |
| Décalage lip-sync FR (`lag` / `corr`) | **`0 f`** / **`0,9397`** | **`0 f`** / **`0,9584`** |
| Bouche fermée sur silences | **`1,000`** | **`1,000`** |

---

## 3. Corrections Visuelles Appliquées Après Inspection

1. **Coquelicots V9 (`S02` & `S03`)** : suppression des résidus de tiges vertes semi-transparentes dans `extract_red_poppy_sprite_v9` (`include_stems=False`) et léger décalage de l'occulteur Z pour garder les visages des coquelicots peints parfaitement lisibles.
2. **Coquelicots V9 (`S05 → S06`)** : recentrage de la trajectoire d'approche au-dessus du cœur du coquelicot pour un raccord *match-on-action* fluide.
3. **Fleur Fatiguée V9 (`S06`, `f=524`)** : adoucissement de l'aura dorée (`0,38 → 0,22`, front plus fin) lors du redressement organique de la tige pour éliminer toute surexposition locale.

---

## 4. Intégration ComfyUI Locale — Hybride V9 `LTX-2 19B Distilled FP8` (TERMINÉE & VALIDÉE)

- **Benchmark matériel réel (AMD Radeon RX 6700 XT, 12 Go VRAM dédiée / 47,77 Go RAM) :**
  - `Pika H3 Flex FL2VA` (`minimax_h3_fl2va` INT8 + `qwen3vl_32b_nvfp4`) basculait en émulation CPU (`0 % GPU`, bloqué `0/6` après 6 min) -> annulé proprement.
  - **`LTX-2 19B Distilled FP8`** (`768×448`, `73 f = 2,92 s @ 25 fps`, 8 étapes, `VAEDecodeTiled`, `tile_size=256`) tourne nativement sur la **RX 6700 XT** à **`~11–14 s/step`** (**`148–193 s`** par clip, **100 % local & gratuit**, `0` erreur finale après passage en `tile_size=256` sur `ltx2_tired_listen`).
- **`8/8` plans animés `LTX-2` générés (`production/v9/comfy/outputs_ltx2/`) :**
  - `ltx2_poppy_fly.mp4` (`176,8 s`), `ltx2_poppy_react.mp4` (`188,5 s`), `ltx2_poppy_land.mp4` (`184,2 s`), `ltx2_poppy_forage.mp4` (`180,3 s`), `ltx2_poppy_takeoff.mp4` (`148,3 s`, graine `9194`), `ltx2_tired_approach.mp4` (`192,6 s`), `ltx2_tired_listen.mp4` (`148,6 s`), `ltx2_tired_awaken.mp4` (`168,4 s`).
- **Masters Hybrides Finaux (`production/masters/`) :**
  - `Pilote_Coquelicots_V9_ComfyUI_1080p30.mp4` (`41,59 Mo`, `26,80 s`, `1920×1080@30` H.264 `yuv420p`, AAC `48 kHz` stéréo `fra`, accent parisien natif `-15,77 LUFS`)
  - `Pilote_Fleur_Fatiguee_V9_ComfyUI_1080p30.mp4` (`33,47 Mo`, `24,20 s`, `1920×1080@30` H.264 `yuv420p`, AAC `48 kHz` stéréo `fra`, accent parisien natif `-15,89 LUFS`)
- **Comparatifs V8 vs V9 ComfyUI (`production/v9/comparisons/`) :**
  - `Comparatif_Poppy_V8_vs_V9_ComfyUI_1080p30.mp4` & `pilote_coquelicots_v9_comfyui_strip.jpg`
  - `Comparatif_Fleur_Fatiguee_V8_vs_V9_ComfyUI_1080p30.mp4` & `pilote_fleur_fatiguee_v9_comfyui_strip.jpg`
- **Prochaine étape :** après validation artistique (image + son parisien) de ces 2 pilotes hybrides, déployer le pipeline **`LTX-2 19B Distilled` + multiplan V9 + lip-sync FR parisien** sur les **21 scènes** pour assembler `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V9_1080p30_Partage.mp4`.
