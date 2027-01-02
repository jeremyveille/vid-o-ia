# RAPPORT QA & CONTRÔLE ARTISTIQUE — *L'Abeille Voyageuse* V14.1

> **Date :** `2027-01-02`  
> **Espace de production :** `abeille-voyageuse/production/v14_1/` *(pilote V14 original et V1–V13 100 % préservés intacts).*  
> **Règle d'or intégrée :** **inspection visuelle et correction obligatoire des keyframes AVANT toute génération vidéo `MiniMax H3`.**

---

## 1. Correction chirurgicale des 2 micro-artefacts (`P01` & `P04`)

| Plan | Cause native 24 FPS (`56f`) | Correctif keyframe | Preuve avant/après | Verdict |
|---|---|---|---|---|
| **`P01_dawn_wake`** | `f=22..31` (`0,92–1,29 s`) : fleur rose à **gauche** sur `start` passée à **droite** sur `end` → dédoublement pendant le demi-tour | `P01_dawn_wake_end_v141.png` : fleur unique verrouillée à **gauche** | [P01_before_after_v14_vs_v141.jpg](comparisons/P01_before_after_v14_vs_v141.jpg) · `.mp4` | **CORRIGÉ & VALIDÉ** |
| **`P04_poppy_landing`** | `f=16..27` (`0,67–1,12 s`) : sac à dos marron absent sur `end` → absorbé/déformé vers le panier | `P04_poppy_landing_end_v141.png` : sac à dos marron nettement visible derrière les épaules, séparé du panier | [P04_before_after_v14_vs_v141.jpg](comparisons/P04_before_after_v14_vs_v141.jpg) · `.mp4` | **CORRIGÉ & VALIDÉ** (+ goutte de rosée qui rebondit) |

---

## 2. Livrables vidéo assemblés & vérifiés (`FFprobe` + `ebur128` + planches visuelles)

| Livrable (`production/v14_1/masters/`) | Taille | Durée | Vidéo | Audio & Loudness | Planche |
|---|---:|---:|---|---|---|
| `L_Abeille_Voyageuse_Pilote_V14_1_1080p30.mp4` | `25,63 Mo` | `20,77 s` | `1920×1080`, `30/1 CFR`, H.264 `yuv420p` `bt709` | AAC `48 kHz` stéréo `fra` · **`-17,1 LUFS`** · TP **`-1,6 dBFS`** | [v141_pilot_contact_sheet.jpg](qa/v141_pilot_contact_sheet.jpg) |
| `Pilote_Emotionnel_Fleur_Fatiguee_V14_1_1080p30.mp4` | `36,73 Mo` | `32,12 s` | `1920×1080`, `30/1 CFR`, H.264 `yuv420p` `bt709` | AAC `48 kHz` stéréo `fra` · **`-17,6 LUFS`** · TP **`-4,7 dBFS`** | [v141_fleur_fatiguee_contact_sheet.jpg](qa/v141_fleur_fatiguee_contact_sheet.jpg) |

*(Note honnête : le `loudnorm` simple passe mesure `-17,1` / `-17,6 LUFS` en raison des silences contemplatifs doux ; aucune saturation, pic très sûr. Un `loudnorm` deux passes ciblera exactement `-16,0 LUFS` sur le film complet.)*

---

## 3. Audit vocal français métropolitain / accent parisien (`Qwen3-TTS 1.7B VoiceDesign`)

- **Références maîtres verrouillées par l'utilisateur (02/01/2027) :**
  - **Narratrice** → `locked_anchors/anchor_narratrice_v141.wav` (`narratrice_essai_3.wav`, seed `14131`, `10,14 s`).
  - **Lili** → `locked_anchors/anchor_lili_v141.wav` (`lili_essai_2.wav`, seed `14219`, `9,10 s`).
- **Personnages secondaires audités directement à l'oreille (`11` WAV) :**
  - **Prêts** : `vieux_tournesol_v141`, `fleur_fatiguee_faible_v141`, `fleur_fatiguee_guerie_v141`, `coquelicot_v141`, `rose_v141`, `marguerite_v141`, `oiseau_v141`.
  - **À reprendre en instruction française stricte avant clonage final** : `lapin_v141` (attaque forte), `poussin_v141` (légèrement aigu), `coccinelle_v141` (*« Chut »* et nasale *« une »*), `papillon_v141` (R adouci sur *« rêve »*).
- **Verrouillage d'identité unique sur 100 % du film :** nécessite **`Qwen3-TTS-12Hz-1.7B-Base`** (`Voice Clone`, ~3,6 Go gratuit Apache 2.0, GPU ROCm) pour cloner strictement chaque référence maître unique sur toutes ses répliques.

---

## 4. Planification complète & préservation

- **Storyboard & planning 23 scènes :** [STORYBOARD_COMPLET_V14_1.md](STORYBOARD_COMPLET_V14_1.md) & [PLANNING_PRODUCTION_V14_1.json](PLANNING_PRODUCTION_V14_1.json) (`125` clips `MiniMax H3` `56f`, `125` keyframes, **`~33,8 h` GPU** estimées en 4 lots reprenables par checkpoints).
- **Mémoire ComfyUI :** VRAM/RAM libérées proprement après le rendu (`COMFY_FREED`).
- **Gate humaine avant production complète :** validation visuelle/auditive du pilote V14.1 corrigé, du pilote émotionnel *La Fleur Fatiguée* (`32,12 s`), des voix secondaires et du téléchargement de `Qwen3-TTS-12Hz-1.7B-Base`.
