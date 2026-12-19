# PROJECT_STATE.md — État d'avancement du projet Vidéo IA (`abeille-voyageuse`)

> **Dernière mise à jour :** 18/12/2026 (23:39)
> **Dossier racine :** `C:\Users\jerem\vidéo ia`
> **Projet actif :** `abeille-voyageuse` — *L'Abeille Voyageuse* (série/film 2D Animé Moderne 1080p, 16:9 plein écran, multi-voix français, sans barre de sous-titres)
> **Environnement matériel :** Windows 11, Intel Core i7-13700K, 32 Go RAM, AMD Radeon RX 6700 XT (12 Go VRAM), ComfyUI Desktop v0.47.0 (`C:\Users\jerem\AppData\Local\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI`), `.venv` Python 3.12.10, FFmpeg 9.0.1, HyperFrames.
> **Historique Git & GitHub :** Dépôt Git initialisé sur `main` et connecté à `https://github.com/jeremyveille/vid-o-ia.git` (public, `.gitignore` excluant `.venv`, secrets et médias lourds).

---

## 1. Règle canonique du personnage (CRITIQUE — validée utilisateur)

- **Lili l'abeille** doit **toujours** être basée sur les sprites canoniques officiels :
  - `abeille-voyageuse/assets/actors/lili_pollen.png` (version HD 1536×1536 RGBA : `assets/pilot_ch06/lili_pollen_hd_talk.png`)
  - `abeille-voyageuse/assets/actors/lili_fly.png` (version HD 1536×1536 RGBA : `assets/pilot_ch06/lili_fly_hd.png`)
  - `abeille-voyageuse/assets/actors/lili_lantern.png`
- **Interdiction absolue** de générer un enfant humain déguisé en abeille (ne jamais utiliser `"honeybee girl"`). Lili est une vraie petite abeille chibi jaune toute ronde, sans cheveux ni oreilles humaines, avec collerette duveteuse crème, corps rayé noir/jaune, chapeau de paille à fleur rose, deux antennes courbées, sac à dos marron, ailes translucides et panier de pollen.
- Les 4 anciens fichiers erronés (`lili_master.png`, `shot2_lili_closed.png`, `shot2_lili_talk.png`, `shot2_lili_blink.png`) ont été **supprimés définitivement** de `assets/pilot_ch06/` (QA vérifiée 100 % PASS après suppression).

---

## 2. Fonctionnalités terminées (préservées et validées)

### A. Socle environnement & versions antérieures
- Socle complet (`PLAN_INSTALLATION.md`, `INSTALLATION_LOG.md`, `install.ps1`, `configure.ps1`, `test.ps1`, `start.ps1`, `README.md`) et toutes les anciennes versions MP4 HyperFrames/cinéma préservées intactes.

### B. Pipeline Multi-Voix Français (10/10 chapitres terminés)
- `abeille-voyageuse/scripts/generate_audio_multivoice.py`
- `abeille-voyageuse/assets/audio/multivoice/vo_ch_01.wav` .. `vo_ch_10.wav` (48 kHz stéréo)
- `abeille-voyageuse/scripts/timings_multivoice.json` (176,012 s, 5 voix distinctes, enveloppes lip-sync 30 fps)

### C. Pilote Chapitre 6 (*Un cœur en or — Le pollen magique*, 15,80 s) — **CORRIGÉ AVEC LA VRAIE LILI L'ABEILLE & VALIDÉ**
- **Livrable final :** `abeille-voyageuse/L_Abeille_Voyageuse_Pilote_Ch06_2D_Moderne_1080p.mp4` (**16,24 Mo**, 1920×1080, 30 fps, H.264 `yuv420p`, audio AAC 48 kHz stéréo 196 kb/s).
- **Assets canoniques Lili l'abeille (`abeille-voyageuse/scripts/generate_ch06_canonical_lili.py`) :**
  - `assets/pilot_ch06/lili_pollen_hd_talk.png` (1536×1536 RGBA — upscale `4x-UltraSharp` de `assets/actors/lili_pollen.png`)
  - `assets/pilot_ch06/lili_fly_hd.png` (1536×1536 RGBA — upscale `4x-UltraSharp` de `assets/actors/lili_fly.png`)
  - `assets/pilot_ch06/lili_pollen_edit_closed.png` (768×768 — édit Qwen-Image 2.1 Turbo 8 steps : bouche fermée souriante)
  - `assets/pilot_ch06/lili_pollen_edit_blink.png` (768×768 — édit Qwen-Image 2.1 Turbo 8 steps : yeux fermés joyeux + bouche fermée)
  - `assets/pilot_ch06/shot4_bg_clean.png` (1280×720 — édit Qwen-Image 2.1 Turbo 8 steps : ancien personnage retiré du coin haut-gauche, prairies & ruisseau doux Studio Ghibli)
- **Pipeline de rendu (`abeille-voyageuse/scripts/render_ch06_pilot.py`) :**
  - **Triplet RGBA pixel-locked** (`1303×1220`) de la vraie **Lili l'abeille** (`closed`, `talk`, `blink`) avec greffe chirurgicale alignée sous-pixel uniquement sur la bouche et les yeux (`hat_max_diff = 0.000000`, `mouth_delta = 0.910`, `eye_delta = 1.000`).
  - **Plan 1 (0,00–4,35 s)** : vol de la vraie Lili l'abeille au-dessus de la prairie + traînée de pollen doré.
  - **Plan 2 (4,35–8,75 s)** : gros plan net de la vraie Lili l'abeille sur bokeh macro naturel de la prairie (continuité directe avec les marguerites fatiguées en arrière-plan flou), lip-sync 15 fps + clignements d'yeux + gerbe de pollen doré.
  - **Plan 3 (8,75–12,00 s)** : réveil progressif des marguerites sous la pluie de pollen doré (harmonisation douce Studio Ghibli).
  - **Plan 4 (12,00–15,81 s)** : marguerites souriantes en lip-sync (`top_bg_diff = 0.0000/255`) remerciant la vraie Lili l'abeille en vol stationnaire en haut à gauche.
- **Suite de QA automatisée (`abeille-voyageuse/scripts/qa_ch06_pilot.py`) — 100 % PASS :**
  - 10/10 assets canoniques validés.
  - `hat_max_diff = 0.000000`, `top_bg_diff = 0.0000/255`.
  - 474 frames, `mid_black_frames = 0`, deltas frame-à-frame Plan 2 (`mean=3.65, max=7.32`) et Plan 4 (`mean=3.98, max=9.48`).
- ComfyUI local arrêté proprement après génération.

---

## 3. Enseignements techniques & optimisations pour les 9 chapitres suivants

- **Modèle recommandé :** `qwen_image_2.1_turbo_int8_convrot.safetensors` avec `ManualSigmas` (8 steps, `euler`, `cfg=1.0`) — **2,5× plus rapide** (sampling GPU en **48 s** seulement sur RX 6700 XT) et rendu **beaucoup plus doux / sans sur-contraste** que le modèle non-turbo en 1-ref edit.
- **Piste d'accélération supplémentaire :** dans `CLIPLoader`, tester `device="default"` au lieu de `device="cpu"` pour `qwen3vl_8b_int8_convrot.safetensors` (les 15 min par job provenaient uniquement de l'encodage CLIP sur CPU, contre 48 s de sampling GPU).
- **Cohérence personnage garantie à 100 % :** réutiliser systématiquement le triplet RGBA HD pixel-locked de `lili_pollen` / `lili_fly` (et `lili_lantern` pour la scène nocturne) plutôt que de regénérer Lili par prompt texte.

---

## 4. Studio Vocal Local TTS Audio Suite + MCP (`tts-audio-suite-studio/`) — **INSTALLÉ & VALIDÉ (17/12/2026)**

- **TTS-Audio-Suite v6.1.0** installé proprement dans `ComfyUI/custom_nodes/TTS-Audio-Suite` sans altérer PyTorch ROCm (`2.12.0+rocm7.14.0`) ni le Python global Windows.
- **Shared Runtime isolé** (`runtimes/shared_legacy_t4`, `transformers==4.57.3` + héritage PyTorch ROCm) configuré et validé.
- **Moteurs testés et VALIDÉS À L'ÉCOUTE via MCP (`comfy-mcp:run_workflow`)** :
  - **Qwen3-TTS 1.7B VoiceDesign** (Apache 2.0, `UnifiedVoiceDesignerNode`, `voice_instruction` en anglais + `language: "French"`) : 4 répliques françaises corrigées & validées à l'oreille en WAV 48 kHz PCM (`01_lili_pollen_magique_qwen3_vd.wav`, `02_lili_coquelicots_emerveillement_qwen3_vd.wav`, `03_vieux_tournesol_sagesse_qwen3_vd.wav`, `04_narratrice_conte_prairie_qwen3_vd.wav` — vraie narratrice féminine, vrai Vieux Tournesol parisien, vraie Lili enfant).
  - **ChatterBox Official 23-Lang v3** (MIT, `UnifiedTTSTextNode`, `device: "cpu"` sur AMD ROCm avec référence audio pour éviter `miopenStatusUnknownError`) : 1 réplique féminine clonée validée à l'oreille (`05_fleurs_merci_chatterbox23l_v3.wav`, 100 % français natif).
  - **Fish Audio S2 Pro** : node installé, poids 10,3 Go non téléchargés (non-commercial + trop lourd pour 15,8 Go RAM / RX 6700 XT 12 Go).
- **Livrables dans `tts-audio-suite-studio/` :** `TTS_Emotions_Workflow.json`, `TTS_Abeille_Voyageuse_Workflow.json`, `TTS_Emotions_API.json`, `export_wav_48k.py`, `GUIDE_TTS.md`, `backups/`, `outputs_abeille_voyageuse/*.wav`.

## 5. CapCut Desktop + Serveur MCP (`C:\Users\jerem\capcut-mcp`) — **INSTALLÉ & VALIDÉ (17/12/2026)**

- **CapCut Desktop v10.0.0.4298** (`ByteDance.CapCut`) installé via WinGet (`C:\Users\jerem\AppData\Local\CapCut\Apps\CapCut.exe`).
- **Serveur MCP CapCut (`sun-guannan/VectCutAPI`)** cloné dans `C:\Users\jerem\capcut-mcp`, environnement virtuel dédié Python 3.12 (`C:\Users\jerem\capcut-mcp\.venv`, `mcp 2.3.0`), `config.json` configuré pour CapCut international local (`draft_profile: "capcut_legacy"`, `is_capcut_env: true`, `is_upload_draft: false`).
- **Handshake MCP stdio validé** : `initialize` OK (`capcut-api v1.12.3`) + **11 outils MCP chargés** (`create_draft`, `add_video`, `add_audio`, `add_image`, `add_text`, `add_subtitle`, `add_effect`, `add_sticker`, `add_video_keyframe`, `get_video_duration`, `save_draft`).
- **Enregistré dans Antigravity** (`capcut`) dans `C:\Users\jerem\.gemini\antigravity\mcp_config.json` et `C:\Users\jerem\.gemini\config\mcp_config.json` (sauvegardes `.bak-20261217-190246` créées ; redémarrer Antigravity pour activer les 11 outils `capcut` dans une nouvelle session).

---

## 6. Film Complet 10 Chapitres (*L'Abeille Voyageuse*, 2D Animé Moderne 1080p) — **TERMINÉ & VALIDÉ (18/12/2026)**

- **Master complet :** `abeille-voyageuse/L_Abeille_Voyageuse_Film_Complet_2D_Moderne_1080p.mp4` (**153,54 Mo**, **175,97 s / 2 min 56 s**, 1920×1080, 30 fps, H.264 `yuv420p`, AAC 48 kHz stéréo, `mean_volume = -16,6 dB`, `max_peak = -0,3 dB`).
- **10 chapitres individuels prêts au montage/partage :** `abeille-voyageuse/chapters_2d/ch_01.mp4` à `ch_10.mp4` (tous validés 1080p30 + AAC 48 kHz).
- **7/7 édits Turbo + 5/5 upscales HD 4x-UltraSharp** terminés dans `abeille-voyageuse/assets/anime_2d/` (`0.000000` flicker sur les chapeaux et ciels sur tous les personnages parlants : `lili_fly`, `lili_pollen`, `lili_lantern`, `butterfly_purple`, coquelicots Ch 03, Vieux Tournesol Ch 05).
- **QA automatisée complète (`abeille-voyageuse/scripts/qa_full_film_2d.py`)** : **100 % PASS** (acteurs canoniques, décors lip-sync, 10/10 chapitres, film complet 176 s décodé sans erreur, loudness broadcast).
- **ComfyUI local arrêté proprement** après génération.

---

## 7. Pistes d'évolution optionnelles
- [ ] Importer le film complet ou les 10 chapitres dans **CapCut Desktop** via les 11 outils MCP `capcut` pour ajouter un générique stylisé, des effets ou des déclinaisons verticales Shorts/Reels.
- [ ] Remplacer tout ou partie des voix Edge-TTS par les nouvelles voix cinématographiques locales **Qwen3-TTS 1.7B VoiceDesign / ChatterBox 23-Lang v3** du studio `tts-audio-suite-studio/`.

---

<!-- GHIBLI_STATUS_START -->
## 8. Édition Film d'Animation Studio Ghibli + Opening/Ending Français (`ghibli_film/`) — **EN COURS (18/12/2026 (23:39))**

- **Statut courant :** Sauvegarde automatique finale 5 minutes avant l'extinction AutoShutdown21h (23h45) — Film Studio Ghibli V2 + Opening/Ending FR complets et préservés
- **Garde-fou extinction (`AutoShutdown21h`) :** extinction `2026-12-18T23:45:00` → sauvegarde forcée à **`2026-12-18T23:40:00`** (`shutdown_guard.py`).
- **Checkpoint atomique :** `abeille-voyageuse/ghibli_film/ghibli_checkpoint.json`
- **Musiques OST validées (4) :** ending_take1, ending_take2, opening_take1, opening_take2
- **Keyframes Ghibli (14) :** ghibli_bg_01, ghibli_bg_02, ghibli_bg_03, ghibli_bg_03_open, ghibli_bg_04, ghibli_bg_05, ghibli_bg_05_open, ghibli_bg_06, ghibli_bg_06_open, ghibli_bg_07, ghibli_bg_08, ghibli_bg_09, ghibli_bg_10, ghibli_opening_dawn
- **Chapitres Ghibli rendus (13) :** 00_opening, 11_ending, FULL_GHIBLI_MASTER, ch_01, ch_02, ch_03, ch_04, ch_05, ch_06, ch_07, ch_08, ch_09, ch_10
<!-- GHIBLI_STATUS_END -->
