# PROJECT_STATE.md — État d'avancement du projet Vidéo IA (`abeille-voyageuse`)

> **Dernière mise à jour :** 28/12/2026 (20:45) — V8 M5 validé après passe Gate 2 (Film Complet 21 Scènes 567,53 s / 17 026 f, Masters CRF 16 665,5 Mo & Partage CRF 21 315,7 Mo à -16,0 LUFS / av_diff 0,0 s, Comparatif V6 vs V8 & Rapport QA Final 10 critères ; V6/V7/masters antérieurs intacts)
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
## 8. Édition Film d'Animation Studio Ghibli + Opening/Ending Français (`ghibli_film/`) — **EN COURS (19/12/2026 (23:39))**

- **Statut courant :** Sauvegarde automatique finale 23h39 (5 min avant AutoShutdown21h à 23h45) — Master V3 Studio Ghibli 30fps natif + Sound Design complet validé et préservé
- **Garde-fou extinction (`AutoShutdown21h`) :** extinction `2026-12-19T23:45:00` → sauvegarde forcée à **`2026-12-19T23:40:00`** (`shutdown_guard.py`).
- **Checkpoint atomique :** `abeille-voyageuse/ghibli_film/ghibli_checkpoint.json`
- **Musiques OST validées (4) :** ending_take1, ending_take2, opening_take1, opening_take2
- **Keyframes Ghibli (14) :** ghibli_bg_01, ghibli_bg_02, ghibli_bg_03, ghibli_bg_03_open, ghibli_bg_04, ghibli_bg_05, ghibli_bg_05_open, ghibli_bg_06, ghibli_bg_06_open, ghibli_bg_07, ghibli_bg_08, ghibli_bg_09, ghibli_bg_10, ghibli_opening_dawn
- **Chapitres Ghibli rendus (13) :** 00_opening, 11_ending, FULL_GHIBLI_MASTER, ch_01, ch_02, ch_03, ch_04, ch_05, ch_06, ch_07, ch_08, ch_09, ch_10
<!-- GHIBLI_STATUS_END -->

---

## 9. Intégration du Chapitre 06 amélioré (2D Moderne harmonisé Studio Ghibli) — **TERMINÉE & VALIDÉE (19/12/2026)**

- **Nouveau Master Complet V2 :** `C:\Users\jerem\Downloads\L_Abeille_Voyageuse_Film_Studio_Ghibli_1080p_V2.mp4`
  - **Spécifications FFprobe :** `1920×1080` (16:9), **30/1 FPS constant (`8 278` images)**, H.264 High `yuv420p` (`bt709`, `CRF 17`, `~14,9 Mb/s`), AAC `48 kHz` stéréo (`-b:a 320k`, `lang=fra`, marge crête `-1,1 dB` sans saturation), `faststart` (`moov` en début de fichier), **12 chapitres MP4 navigables** (`Opening`, `Chapitres 01..10`, `Ending`), zéro sous-titre incrusté.
  - **Durée & Comparatif avant/après :**
    - Original (`L_Abeille_Voyageuse_Film_Studio_Ghibli_1080p.mp4`, **préservé intact**, `573 751 787` octets, 24 fps) : `275,988 s` — ancien Chapitre 06 localisé image par image entre **`141,6133 s`** (image `3396`, fondu noir Ch05 `luma=0.00` à `141,5413 s`) et **`157,4049 s`** (image `3775`, fondu noir Ch06 `luma=0.00` à `157,3633 s`), durée `15,7916 s`.
    - Pilote Ch06 source (`L_Abeille_Voyageuse_Pilote_Ch06_2D_Moderne_1080p.mp4`, **préservé intact**, `16 237 706` octets, 30 fps) : `15,800 s`, `-13,29 LUFS` (écart `0,03 LUFS` vs film original `-13,26 LUFS`).
    - Nouveau film complet V2 (`L_Abeille_Voyageuse_Film_Studio_Ghibli_1080p_V2.mp4`, `~522 Mo`, 30 fps) : **`276,017 s`** (écart total `+0,029 s` dû au calage CFR 30 fps, zéro accélération de voix, zéro troncature).
- **Améliorations non destructives apportées au Chapitre 06 (`abeille-voyageuse/scripts/enhance_ch06_for_ghibli.py` → `ghibli_film/chapters_ghibli/ch_06_enhanced_2d_ghibli_30fps.mp4`) :**
  - Ailes battantes indépendantes en 6 phases sur la vraie **Lili l'abeille canonique** (Plans 1, 2 et 4) + vol organique avec inclinaison liée à la vitesse et *squash & stretch*.
  - Reflets lumineux animés localisés sur le ruisseau bleu (Plans 1 & 4), rayons solaires Ghibli en haut à gauche continus avec le Chapitre 05, réveil élastique progressif des marguerites (Plan 3).
  - Étalonnage local ciblé sur Ch06 uniquement : luminance ramenée de `0,77–0,81` à **`0,635–0,690`** (raccord exact entre `Ch05 fin = 0,629` et `Ch07 début = 0,661`), grain 35 mm fin et légère touche ambrée finale anticipant le coucher de soleil du Chapitre 07.
  - Audio validé du pilote Ch06 préservé (3 voix FR + BGM + bourdonnement + carillons pollen magique) avec micro-fondus 25 ms aux raccords Ch05/Ch06 et Ch06/Ch07 (vérifié à l'oreille : 0 clic, 0 doublon).
- **Scripts & artefacts réutilisables créés :**
  - `abeille-voyageuse/scripts/enhance_ch06_for_ghibli.py` (rendu harmonisé Ch06)
  - `abeille-voyageuse/scripts/replace_film_chapter.py` (outil CLI réutilisable de remplacement de chapitre avec protection des originaux, validation intermédiaire et chapitrage MP4 `FFMETADATA`)
  - `abeille-voyageuse/scripts/qa_ch06_integration.py` (contrôle qualité automatisé complet + planche contact)
  - `abeille-voyageuse/Validation_Integration_Ch06_1080p.mp4` (`24,78 s`, `46,07 Mo` — extrait de contrôle `Ch05 fin → nouveau Ch06 → Ch07 début`)
  - `abeille-voyageuse/ghibli_film/chapters_metadata_v2.json`, `ghibli_film/logs/export_v2_ch06_log.json`, `ghibli_film/qa_ch06_integration_v2_contact_sheet.jpg`
- **Prochaines étapes possibles :** utiliser `replace_film_chapter.py` pour améliorer d'autres chapitres individuellement (ex. Ch03 Coquelicots ou Ch07 Papillon perdu) ou re-doubler certaines répliques via `tts-audio-suite-studio/` (aucun push GitHub effectué, conformément à la consigne).

---

## 10. Studio Autonome d'Amélioration Continue — Itération 1 (`V3` Natif 30 FPS + Sound Design Cinéma) — **TERMINÉE & VALIDÉE (19/12/2026)**

- **Meilleur Master Actuel Validé (`V3`) :** `C:\Users\jerem\Downloads\L_Abeille_Voyageuse_Film_Studio_Ghibli_1080p_V3.mp4` (également sauvegardé dans `C:\Users\jerem\Videos\` et `abeille-voyageuse/ghibli_film/` — `767,44 Mo` / `767 440 776` octets, `275,957 s`, `1920×1080`, **`30/1 FPS` natif**, `8 275` images, H.264 `CRF 16` `bt709`, AAC `48 kHz` stéréo `296,9 kb/s`, `lang=fra`, **12 chapitres MP4**, `+faststart`).
- **Gains mesurés `V3` vs `V2` (audit `studio_audit_film.py` + `qa_ch06_integration.py` — 9/9 `PASS`) :**
  - **Images dupliquées (pulldown 3:2) :** **`20,2 %` → `0,0 %`** sur les 12/12 chapitres (fluidité native 30 fps intégrale !).
  - **Design sonore cinéma complet :** correction du bug `bgm_meadow.wav` → `bgm_meadow.mp3` qui privait 9 chapitres sur 10 de musique ; ajout de la musique continue sur Ch01–Ch10 + `sfx_buzz.mp3`, `sfx_breeze.mp3`, carillons célesta d'émerveillement (Ch03/05/08/09) et grillons/brise nocturne stéréo (Ch07/09). Courbe loudness homogène : Opening `-15,4 dB`, Chapitres `-15,9 .. -17,3 dB`, Ending `-16,2 dB`, moyenne globale `-16,1 dB`, crête max **`-1,1 dB`** (0 saturation, 0 erreur de décodage, vérifié à l'écoute).
  - **Découpage multi-plans généralisé :** ajout de gros plans macro bokeh expressifs sur Ch01, Ch04, Ch05 (écoute du Vieux Tournesol) et Ch08, suppression de la quasi-collision `bee_friend`/chapeau en Ch01, éclaircissement Ch02 (`mean_val 0,582 → 0,634`), reflets animés sur la rivière Ch02 et le lac coucher de soleil Ch07, étoiles filantes en Ch09 et Ending, halos doux de lisibilité sous les crédits de l'Opening.
- **Scripts créés :** `abeille-voyageuse/scripts/studio_audit_film.py`, `abeille-voyageuse/ghibli_film/scripts/render_ghibli_film_v3.py`.
- **Pistes identifiées pour l'Itération 2 (optionnelle) :**
  1. Re-doublage cinématographique des répliques clés (Lili, Vieux Tournesol, Narratrice) via votre studio vocal local **Qwen3-TTS 1.7B VoiceDesign / ChatterBox 23-Lang v3** (`tts-audio-suite-studio/`) pour encore plus de chaleur et d'expressivité humaine.
  2. Plans dédiés multi-angles sur **Chapitre 03** (*La mer de coquelicots*) et **Chapitre 07** (*Le papillon perdu* + gros plan sur la goutte de miel au coucher du soleil) sur le modèle narratif 4 plans du Chapitre 06.
  3. Export d'une version légère de partage (~120 Mo `CRF 21`) en complément du master haute qualité `CRF 16` (`767 Mo`).

---

## 11. Production Long-Métrage 22 Scènes — Phase Pré-Production & Pilote 7 Plans (`production/`) — **EN COURS (21/12/2026)**

> **Détail complet par statut** (conformément à la charte de traçabilité) :

### Terminé et validé (preuves vérifiées sur disque)
- **Audit initial & statut ATOM exact :** `abeille-voyageuse/production/rapports/AUDIT_INITIAL_ET_ATOM.md` (aucun agent/MCP interactif ATOM disponible ; méthodologie documentée `osszLHv_ayw` retrouvée dans les scripts et appliquée).
- **Analyse intégrale des 15 pages de la BD :** `abeille-voyageuse/production/scenario/ANALYSE_BD_15_PAGES.md`.
- **Bible artistique & Model Sheet canonique :** `abeille-voyageuse/production/bible_artistique/BIBLE_ARTISTIQUE_LILI.md` et `model_sheet_lili_canonique.png` (inspecté visuellement).
- **Scénario adapté & découpage 22 scènes (~14 min cible) :** `abeille-voyageuse/production/scenario/SCENARIO_ET_DECOUPAGE_22_SCENES.md` (grille 6 couches `shot-director`).
- **Storyboard visuel 22 scènes :** `abeille-voyageuse/production/storyboard/STORYBOARD_22_SCENES.jpg` + `storyboard_22_scenes.json`.
- **Pilote 7 Plans — Découverte des Coquelicots (V5 YEUX ORIGINAUX + FLUIDITÉ $C^2$ RETENU) :** `abeille-voyageuse/production/masters/Pilote_Coquelicots_7Plans_1080p30_V5.mp4` (`105,06 Mo`, **`35,0 s`**, **`1 050` images**, `1920×1080`, `30/1 FPS` natif, `0` noir, `0` flash, `0,10 %` doublons, `mean=-18,5 dB`, `TP=-2,0 dBFS`, `LRA=1,4 LU`). **Yeux originaux 100 % restaurés** (`lili_rig_v5.py`, zéro ellipse PIL, paupières cel opaques non-fantômes, `03_emerveillement` netteté **`464,2`** `+46 %` vs V4), **ailes sans aliasing Nyquist (`2,6–6,2 Hz`)**, **Hermite $C^2$ + ressorts amortis** (`05_rencontre max_jerk 13,11 → 0,59` **`-95,5 %`**, `02_decouverte max_jerk 9,18 → 0,21` **`-97,8 %`**, `stepped_pulse 18,9 % → 5,9 %`). **8 tests A–H validés**, **comparatif vidéo côte à côte** (`Comparatif_V4_vs_V5_1080p30.mp4`), rapport : `production/scenes/pilote_coquelicots_v5/validation/RAPPORT_QA_ET_COMPARATIF_V4_V5.md`. *(V1, V2, V3 et V4 préservées intactes).*
- **Rapport comparatif V1 vs V2 & évaluation artistique :** `abeille-voyageuse/production/rapports/RAPPORT_PILOTE_ET_EVALUATION.md` (note indicative `93,7 / 100`, planches-contacts `contact_sheet_pilote_v1.jpg` et `contact_sheet_pilote_v2.jpg` inspectées).
- **Script batch des 12 nouveaux décors BD (dry-run vérifié) :** `abeille-voyageuse/production/scripts/generate_missing_scenes_comfy.py` + `production/rapports/WORKFLOW_GENERATION_SCENES_MANQUANTES.md`.

### Terminé mais non vérifié à l'oreille / en lecture temps réel
- Visionnage humain complet du pilote `Pilote_Coquelicots_7Plans_1080p30_V2.mp4` avec le son (prononciation, équilibre musical, ressenti émotionnel à 30 fps).

### À faire (prochaines phases — nécessitent lancement ComfyUI local)
- Lancer ComfyUI Desktop (`http://127.0.0.1:8188`) et exécuter `generate_missing_scenes_comfy.py` pour produire les **12 nouveaux décors peints** (`S04`, `S06`, `S10`, `S12`, `S14a/b`, `S15`, `S18`, `S21a–d` — quatre saisons).
- Générer les voix cinéma manquantes via **TTS-Audio-Suite** (`Qwen3-TTS 1.7B VoiceDesign` + `ChatterBox 23-Lang v3`) et ajouter les vues complémentaires de Lili (dos, profil, bonnet d'hiver p. 13).
- Produire, contrôler image par image et assembler les **22 scènes (~14 min)** dans un nouveau master versionné `L_Abeille_Voyageuse_Film_Animation_Cinematographique_1080p.mp4` (sans écraser le master V3 validé `L_Abeille_Voyageuse_Film_Studio_Ghibli_1080p_V3.mp4`).

### Bloqué / en attente d'autorisation ou d'action utilisateur
- **ATOM interactif :** absent de l'environnement (seule la méthodologie documentée est exploitable).
- **Google Flow MCP :** connecté (`signedIn: true`) mais aucun projet ouvert (`inProject: false`) ; aucune génération payante engagée sans autorisation explicite.
- **Git push / merge / publication :** non effectués (aucune autorisation demandée ni reçue).

---

## 12. Production Intégrale Animation 2D Cinématographique V6 (`production/v6/`) — **TERMINÉE & ASSEMBLÉE (26/12/2026)**

- **Pipeline 100 % local :** ComfyUI local (`qwen_image_2.1_turbo_int8_convrot.safetensors`), studio vocal local `tts-audio-suite-studio/` (`Qwen3-TTS 1.7B VoiceDesign` + `ChatterBox Official 23-Lang v3` sur CPU, **97 fichiers** dans `abeille-voyageuse/production/audio_v6/`), rigging/multiplan/rendu Python (`pose_library_v6.py`, `lili_rig_v6.py`, `multiplane_v6.py`, `audio_v6.py`, `render_film_v6.py`, OpenCV/PIL/NumPy + FFmpeg 9.0.1). Aucun service cloud (`flow_*`) utilisé, aucun push/merge Git effectué.
- **Livrables Masters V6 (`abeille-voyageuse/production/masters/`) :**
  1. **Séquence test de référence (5 s, M3) :** `abeille-voyageuse/production/masters/Test_Animation_5s_Butinage_1080p30.mp4` (**13,81 Mio** / `14 481 180` octets, **`5,40 s`**, **`162` images**, `1920×1080`, `30/1 FPS`, H.264 `yuv420p`) — atterrissage et butinage avec flexion de pétale et remplissage progressif du panier.
  2. **Pilote Coquelicots V6 (7 plans, M4) :** `abeille-voyageuse/production/masters/Pilote_Coquelicots_7Plans_1080p30_V6.mp4` (**88,69 Mio** / `92 999 076` octets, **`35,00 s`**, **`1 050` images**, `1920×1080`, `30/1 FPS`, H.264 `yuv420p`) — intégré directement sans duplication narrative dans les Scènes 05 (`18,00 s`, plans 1–4) et 06 (`17,00 s`, plans 5–7) via `production/scenes/pilote_coquelicots_v6/handoff/`.
  3. **Film Long-Métrage Complet V6 (M5) :** `abeille-voyageuse/production/masters/L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6.mp4` (**1 704,17 Mio** / `1 786 956 045` octets, **`568,93 s` / `9 min 28,93 s`**, **`17 068` images**, `1920×1080`, **`30/1 FPS` CFR**, H.264 High L4.1 `yuv420p` `bt709` `~24,85 Mb/s`, AAC LC `48 000 Hz` stéréo `~257,7 kb/s` `lang=fra`, **`+faststart`**).
     - **Loudness EBU R128 vérifié sur le master final :** `I = -16,0 LUFS`, `LRA = 11,7 LU`, `True Peak = -1,1 dBFS` (audio master continu 48 kHz `production/scenes/film_v6/master_audio_48k.wav` normalisé 2 passes `-15,95 LUFS`, `TP = -1,00 dBTP`).
     - **21 chapitres MP4 navigables (`sc_01` à `sc_20` + `credits_final`)** vérifiés et checkpointés (`abeille-voyageuse/production/checkpoints/v6_film.json`, rendu individuel dans `abeille-voyageuse/production/scenes/film_v6/`) :
       - `sc_01` (`1 020f`, `34,00 s`) : Ouverture, Prairie & Ruches de Lili
       - `sc_02` (`720f`, `24,00 s`) : Préparation & Porte « À l'aventure ! »
       - `sc_03` (`660f`, `22,00 s`) : Envol sur les Collines Dorées
       - `sc_04` (`660f`, `22,00 s`) : Jardins Parfumés & Ancienne Fontaine
       - `sc_05` (`540f`, `18,00 s`) : Découverte & Immersion Coquelicots (Pilote V6 P1–P4, handoff direct)
       - `sc_06` (`510f`, `17,00 s`) : Rencontre, Butinage & Envol Coquelicots (Pilote V6 P5–P7, handoff direct)
       - `sc_07` (`840f`, `28,00 s`) : Les Tulipes Ballerines Rigolotes
       - `sc_08` (`720f`, `24,00 s`) : Les Marguerites Timides
       - `sc_09` (`660f`, `22,00 s`) : Les Roses Confiture
       - `sc_10` (`960f`, `32,00 s`) : La Sagesse du Vieux Tournesol
       - `sc_11` (`660f`, `22,00 s`) : Belles Découvertes : Cascade & Carte
       - `sc_12` (`780f`, `26,00 s`) : Nouveaux Amis & Pique-Nique
       - `sc_13` (`780f`, `26,00 s`) : La Fleur Rose Fatiguée
       - `sc_14` (`720f`, `24,00 s`) : Le Réveil des Marguerites
       - `sc_15` (`840f`, `28,00 s`) : Le Papillon Violet Perdu
       - `sc_16` (`797f`, `26,57 s`) : Coucher de Soleil & Goutte de Miel
       - `sc_17` (`960f`, `32,00 s`) : Le Secret des Coquelicots
       - `sc_18` (`1 173f`, `39,10 s`) : Nuit Étoilée, Lanterne & 3 Médaillons (BD p. 12)
       - `sc_19` (`1 080f`, `36,00 s`) : Les Aventures aux Quatre Saisons (BD p. 13, bonnet d'hiver sur le plan neige uniquement)
       - `sc_20` (`1 148f`, `38,27 s`) : Épilogue & Morale Finale (BD p. 14)
       - `credits_final` (`840f`, `28,00 s`) : Générique Officiel Cinématographique (BD p. 15)
- **Actifs préservés intacts :**
  - Film complet Ghibli V3 (`abeille-voyageuse/ghibli_film/L_Abeille_Voyageuse_Film_Studio_Ghibli_1080p_V3.mp4`), V1/V2 et films 2D précédents (`L_Abeille_Voyageuse_Film_Complet_2D_Moderne_1080p.mp4`, `L_Abeille_Voyageuse_Pilote_Ch06_2D_Moderne_1080p.mp4`).
  - Pilotes `V1`–`V5` et comparatif `Comparatif_V4_vs_V5_1080p30.mp4`.
  - Sprites canoniques (`assets/actors/*`, `assets/pilot_ch06/*`, `assets/anime_2d/*`, `model_sheet_lili_canonique.png`, `pose_library/`), audios validés (`vo_ch_01..10.wav`, `bgm_meadow.mp3`, `sfx_*.mp3`, `opening_final_48k.wav`, `ending_final_48k.wav`, `outputs_abeille_voyageuse/*.wav`), et projet HyperFrames.
- **Étape de vérification finale :** **100 % PASS** — Gate 1 (`qa_v6_suite.py --mode preservation`, `--mode rig_check`, `--mode full_film` PASS) + Gate 2 Empirical Challenger (PASS) + Gate 2 Independent Visual Reviewer (PASS).

---

## 13. Édition Cinéma d'Animation 2D V7 (`production/v7/`) — **AUDIT V6 & PILOTE V7 SC05–SC06 TERMINÉS (27/12/2026)**

> **Protection des acquis :** Master `V6` (`1 786,96 Mo`), `V6_Partage` (`336,81 Mo`), pilotes `V1–V6`, voix et assets canoniques **100 % préservés intacts**. Aucun push/merge Git effectué, aucune dépense cloud engagée. ComfyUI local hors ligne lors de cette passe.

- **Audit V6 complet (21 scènes + bandes consécutives) :** `abeille-voyageuse/production/v7/RAPPORT_AUDIT_V6.md` (défauts systémiques identifiés : rayons blancs radiaux `draw_sunbeams`, effet autocollant sans étalonnage contextuel, fleurs procédurales discordantes, coutures 16 parties, retour erroné à la maison-arbre en SC05 P1, lip-sync binaire, générique beige opaque en SC21).
- **Architecture V7 réutilisable (`abeille-voyageuse/production/v7/`) :**
  - `lili_cinema_rig_v7.py` — poses canoniques détourées sans couture (détection & neutralisation de l'artefact blanc sur `full_closed`/`full_blink`), ailes translucides séparées et animées avec déphasage, clignement opaque sans halo blanc, **8 visèmes français spectraux** (`hat_max_diff = 0.000000`, `eye_max_diff = 0.000000`), intégration lumineuse contextuelle (`LIGHT_MORNING_HILLS`, `LIGHT_POPPY_DAY`, `LIGHT_POPPY_CLOSEUP`, `LIGHT_GOLDEN_HOUR`, `LIGHT_NIGHT_LANTERN`).
  - `living_world_v7.py` — suppression totale des rayons blancs artificiels et des fleurs procédurales ; vagues de vent organiques sur les décors peints, occultation réelle par coquelicots extraits des planches, **flexion élastique localisée (`cv2.remap`) du vrai coquelicot peint** (`ghibli_bg_08.png`), halation douce et grain 35 mm pondéré.
  - `audio_cinema_v7.py` — analyseur FFT de visèmes français sur les voix WAV 48 kHz locales, spatialisation stéréo constante liée à la position X de Lili, silences narratifs, bruitages fins (ailes, froissement de pétales, carillon doux) et mastering EBU R128 2 passes.
- **Livrables V7 vérifiés (`abeille-voyageuse/production/v7/`) :**
  - Planche canonique V7 : `PLANCHE_CANONIQUE_LILI_V7.jpg` (inspectée visuellement, pixel-lock `0.000000` vérifié).
  - Storyboard pilote SC05–SC06 : `STORYBOARD_PILOTE_V7_SC05_06.md` et `STORYBOARD_PILOTE_V7_SC05_06.jpg`.
  - **Pilote V7 (`32,00 s`, `960f`, 1080p30 CFR, `bt709`, AAC 48 kHz stéréo) :** `renders/Pilote_Coquelicots_V7_1080p30.mp4` (`44,89 Mo`, **`I = -16,0 LUFS`**, **`LRA = 8,3 LU`**, **`TP = -1,0 dBFS`**, `0` noir, `0` flash, `0` image figée, `av_diff = 0,00000 s`).
  - Comparatif vidéo côte à côte V6/V7 : `renders/Comparatif_Pilote_V6_vs_V7_1080p30.mp4` (`18,73 Mo`).
  - QA & comparatif visuel : `qa/COMPARATIF_V6_VS_V7_PLANS.jpg`, `qa/pilot_v7_contact_sheet.jpg`, `qa/strip_v7_p3_wonder.jpg`, `qa/strip_v7_p5a_visemes.jpg`, `qa/strip_v7_p6_landing_forage.jpg`, `qa/qa_pilot_v7_report.json`, `RAPPORT_COMPARATIF_V6_V7_PILOTE.md`.
- **Prochaines étapes avant généralisation aux 21 scènes :**
  1. Corriger la continuité du panier sur `forage_reach` en `P6` (`f=782 → f=790`) + écoute humaine finale du pilote V7.
  2. Optimiser les temps de rendu (cache `rim`/`bounce` + parallélisation `ProcessPoolExecutor`).
  3. Appliquer le pipeline V7 aux 19 autres scènes (`SC01–04`, `SC07–21`) pour produire `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V7_1080p30.mp4`.

---

## 14. Film Complet V7 — Édition Cinéma d'Animation 2D (`SC01–SC21`) — **TERMINÉ & VÉRIFIÉ (27/12/2026)**

- **Nouveau Master Complet V7 (V6 préservé intact) :** `abeille-voyageuse/production/masters/L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V7_1080p30.mp4` (**`715,93 Mo`**, **`565,033 s` / `9 min 25,03 s`**, **`16 951` images**, `1920×1080`, `30/1 FPS` CFR, H.264 High L4.1 `yuv420p` `bt709`, AAC `48 kHz` stéréo `lang=fra`, **`av_diff = 0,0213 s`**, **`21` chapitres MP4**, `+faststart`, `decode_ok = true`).
- **Loudness EBU R128 vérifié :** **`I = -16,0 LUFS`**, **`LRA = 9,7 LU`**, **`True Peak = -0,9 dBFS`**.
- **Correction panier P6 validée visuellement :** `production/v7/qa/strip_v7_p6_fixed.jpg` (panier tressé présent en continu sur `forage_reach`, handoffs `sc_05.mp4` `510f` et `sc_06.mp4` `450f` intégrés sans duplication).
- **21 scènes individuelles rendues (`production/v7/scenes/`)** + checkpoint atomique (`production/v7/checkpoints/v7_film.json`) + script reproductible (`production/v7/render_film_v7.py`, `--workers 6`).
- **QA & Comparatif visuel complet (`production/v7/qa/`) :** `qa_full_film_v7_report.json`, `full_film_v7_part1.jpg`, `full_film_v7_part2.jpg`, `COMPARATIF_FILM_COMPLET_V6_VS_V7.jpg`, `RAPPORT_COMPARATIF_V6_V7_FILM_COMPLET.md`.
- **Statut Git :** aucun push, merge ou écrasement de master précédent. Visionnage humain intégral avec le son recommandé pour la validation artistique finale.

---

## 15. Animation 2D Cinématographique V8 (`production/v8/`) — Jalon M1 (Audit Alpha, Rig Hybride 13+ Parties, Benchmark & Planches Canoniques) — **TERMINÉ & VALIDÉ (28/12/2026)**

> **Protection des acquis :** Masters `V6` (`1 786,96 Mo`), `V6_Partage` (`336,81 Mo`), `V7` (`715,93 Mo`), pilotes `V1–V7`, décors, voix (`50` WAV `48 kHz` + `5` TTS WAV), `pose_library/` et `assets/` **100 % préservés intacts** (`verify_baselines_readonly_v8.py` : `205/205` empreintes valides, `zero_mutations = true`, `overall_pass = true`).

- **Sonde matérielle & budget mémoire (`production/v8/rig/hw_probe_v8.py`, `hw_profile_v8.json`) :**
  - Windows 11, Intel Core i7-13700K (`24` threads logiques), `47,77 Go` RAM physique (`30,3 Go` libres, budget conservateur `<= 16,0 Go`, `5` workers CPU), `AMD Radeon RX 6700 XT` (RDNA 2, **`11,98 Go` VRAM dédiée GDDR6** avec budget actif `<= 9,98 Go` strictement séparé des `16,0 Go` de mémoire GPU partagée), ComfyUI hors ligne (`100 %` déterministe en local).
- **Audit alpha, réparations non destructives & extraction propre (`production/v8/rig/audit_alpha_v8.py`, `production/v8/assets/`) :**
  - Audit complet de `278` PNG Lili historiques et `32` sprites du casting secondaire (`28/28` délivrables secondaires propres).
  - Réparation non destructive de `three_quarter_r/full_closed.png` et `full_blink.png` vers `production/v8/assets/repaired/three_quarter_r/` (`white_opaque_box_pct = 0.0%`, `corner_alpha = 0`, `white_fringe_px <= 2`).
  - Extraction de calques 15 parties chevauchants propres (**zéro `cv2.inpaint` baveux**, graphe d'occultation acyclique + complétion Voronoi : `rest_mae <= 0.00070`, `missing_fg <= 0.048%`) pour les **10 orientations** (`production/v8/assets/parts/`, `manifest_v8.json`).
  - Extraction `eye_socket_mask.png`, `iris_highlight_patch.png`, `sclera_underpaint.png` pour les **7 orientations à yeux visibles** (`production/v8/assets/eyes/`).
  - Décomposition des **9 variantes d'action** (`production/v8/assets/variants_rig/` : `forage_reach` avec panier tressé articulé continu, `hold_lantern` avec lanterne isolée, `read_map` avec carte séparée, `landing_prep` sans marguerite parasite et bottines brunes intactes, `fly`, `laugh`, `hug_poppy`, `sleep`, `winter_bonnet`).
  - `333/333` assets V8 valides (`qa_alpha_rig_v8.py` : `326/326` + `28/28` secondaires `PASS`).
- **Benchmark comparatif 2D 4 voies + bonus Canvas/WebGL2 (`production/v8/bench/`, `RAPPORT_BENCHMARK_TECHNIQUES_V8.md`, `rig/RIG_ARCHITECTURE_V8.md`) :**
  - Comparaison sur plan identique `1080p30` (`3,50 s` / `105f`) : `tech_a_articulated.mp4` (`2,89 FPS`), `tech_b_mesh_cage.mp4` (`19,78 FPS`), `tech_c_frame_by_frame.mp4` (`3,72 FPS`), `tech_d_hybrid.mp4` (`2,63 FPS` mono-processus / `~12+ FPS` multi-workers), `tech_e_hyperframes_webgl.mp4` (`1,91 FPS` Playwright Canvas).
  - Architecture retenue et verrouillée (`RIG_ARCHITECTURE_V8.md`) : **Tech D — Hybride V8** (13+ parties indépendantes chevauchantes + ressorts `Spring1D` + cage maillage `17×17` localisée + commutation de poses clés/intermédiaires).
- **Rig Canonique V8 (`production/v8/rig/lili_rig_v8.py` — `LiliCinemaRigV8`, `LiliPoseV8`) :**
  - Contrôle indépendant des **13 composants obligatoires** (`torso`, `head`, `eyes`, `eyelids`, `mouth` 9 visèmes français, `ant_l/r`, `wing_up/lo` avec voile directionnel, `leg_l/r` & `arm_l/r`, `hat` avec `winter_bonnet` strictement borné à SC19 neige, `hat_flower`, `backpack`, `basket` pendulaire + `pollen_fill`, `lantern` pendulaire + vacillement + lumière ponctuelle 2D).
  - Vérification boîte noire (`qa_alpha_rig_v8.py` **`overall_pass = True`**) : `ast_guard = True`, `14/14` sondes indépendantes `PASS`, `hat_max_diff = 0.0`, `eye_max_diff_on_visemes = 0.0`, `outer_eye_rim_diff = 0.0`, `eye_socket_ssim = 0.936` (`>= 0.927` sur les 7 orientations), `iris_shift_px = 1.278` (`<= 3.5`), `forage_reach` `basket_alpha_area = 20 604`.
- **Planches de référence canoniques inspectées visuellement (`production/v8/sheets/`) :**
  - `PLANCHE_POSES_CANONIQUES_V8.png/.jpg` (`2560×1600`) et `PLANCHE_EXPRESSIONS_CANONIQUES_V8.png/.jpg` (`2560×1600`).
- **Checkpoint M1 :** `abeille-voyageuse/production/v8/checkpoints/state_m1.md`.

---

## 16. Animation 2D Cinématographique V8 (`production/v8/motion/`) — Jalon M2 (Bibliothèque de Mouvements, 12 Principes, Ordonnanceur & Physique/Éclairage) — **TERMINÉ & VALIDÉ (28/12/2026)**

> **Protection des acquis :** `rig/`, `assets/`, `v6/`, `v7/`, `masters/`, `pose_library/` et empreintes de référence **100 % préservés intacts** (`verify_baselines_readonly_v8.py` : `205/205` empreintes valides, `zero_mutations = true`, `overall_pass = true`).

- **Locomotion (`production/v8/motion/locomotion_v8.py` — 12/12 générateurs) :**
  - `hover_natural`, `fly_slow`, `fly_fast`, `takeoff`, `landing`, `accelerate`, `brake`, `turn_bank`, `walk`, `run`, `stumble_recover`, `rest_idle`.
  - Chaque générateur produit un `MotionClip` itérable de `LiliPoseV8` compatibles `LiliCinemaRigV8`, avec `KeyPose` / `BreakdownPose` explicites, trajectoires `HermiteArc` $C^2$ (`max_jerk_px_f3` entre `0,00049` et `2,11621 px/frame^3 <= 2,5`), recouvrement `Spring1D`, squash/stretch préservant le volume, tête en avance sur le corps (`+3f`), et battements d'ailes `On-1s` avec voile directionnel.
- **Actions & interactions accessoires (`production/v8/motion/actions_v8.py` — 10/10 générateurs) :**
  - `forage`, `grasp`, `carry_basket`, `deposit_pollen`, `observe_flower`, `smell_scent`, `read_map`, `handle_lantern`, `greet_friends`, `help_character`.
  - Continuité stricte des accessoires : `forage` maintient `forage_reach` + panier articulé (`basket_alpha_area = 20 498`) avec remplissage `pollen_fill`, `deposit_pollen` verse le pollen (`0,90 -> 0,10`), `read_map` anime le balayage visuel gauche-droite, `handle_lantern` pilote `hold_lantern` + pendule et vacillement lumineux (`max_jerk_px_f3 <= 0,08362`).
- **Émotions lisibles sans audio (`production/v8/motion/emotions_v8.py` — 12/12 overlays à 0 dB) :**
  - `curiosity`, `wonder`, `joy`, `surprise`, `hesitation`, `worry`, `compassion`, `sadness`, `fatigue`, `relief`, `tenderness`, `determination` (+ `apply_emotion_overlay`), encodant `pose_key`, paupières, regard borné, inclinaison tête/sourcils, posture d'antennes, cadence d'ailes, rythme respiratoire et visème buccal.
- **Microanimations (`production/v8/motion/micro_v8.py` — 7/7 générateurs) :**
  - `micro_breath` (multi-harmonique non périodique), `micro_blink` (clignements cel `2f/2f/3f` espacés par loi de Poisson stochastique : `blink_interval_std_s` = `[0,5928, 0,7761, 0,9701, 0,8081]` `>= 0,35 s`, jamais uniforme, et supprimés pendant les saccades), `micro_gaze` (saccades + fixations `<= 3,5 px`), `micro_antennae` (G/D indépendants + vent), `micro_head_tilt`, `micro_posture`, `micro_accessories` (retard `Spring1D` couplé sur chapeau, fleur rose, sac à dos, panier, lanterne).
- **Ordonnanceur 12 principes (`production/v8/motion/scheduler_v8.py`) :**
  - `KeyPose`, `BreakdownPose`, `HermiteArc` (solveur tridiagonal $C^2$), `compute_max_jerk`, `velocity_squash_stretch` et `MotionSchedulerV8` séparant `base_locomotion`, `primary_acting`, `emotion_overlay`, `micro_life` et `secondary_physics`, avec déphasage d'amorçage imposé (`head` précède `body` de `3` images dans `[2, 4]`, zéro déclenchement simultané, cadence `On-1s` vs `On-2s/On-3s`, `max_jerk_px_f3 = 0,0051`).
- **Physique, éclairage & casting secondaire (`production/v8/motion/physics_world_v8.py`) :**
  - `PetalPhysicsSpring` (`peak dip_px = 13,381 px >= 6,0` + couple de tige + ombre de contact modulée par `vy` et distance), `BasketPendulumState` (`peak tilt = 12,517°` + `pollen_fill` dynamique + particules dorées), `VegetationLayer` (occultation Z avant/arrière par coquelicots et tiges peints), `LanternLightField` (lumière ponctuelle vacillante sur Lili + halo au sol/pétales), et aides casting secondaire V8 (`sway_flower_blooms_v8`, `apply_secondary_mouth_blink_roi` avec `top_roi_diff = 0,0`, `compute_eyeline_gaze_toward_lili`).
- **Tests & Checkpoint M2 :**
  - `motion/__init__.py` (`74` exports) et `motion/test_motion_v8.py` (`test_motion_v8_report.json`) **100 % PASS** en `12,708 s`, incluant `11` rendus `1920×1080` bout-en-bout via `LiliCinemaRigV8` (zéro `NaN`/clipping).
  - **Checkpoint M2 :** `abeille-voyageuse/production/v8/checkpoints/state_m2.md`.

---

## 17. Laboratoire d'Animation Versionné V8 (`production/v8/lab/`) — Jalon M3 (8 Tests + Inspecteur Offline) — **TERMINÉ & VALIDÉ (28/12/2026)**

> **Protection des acquis :** `rig/`, `motion/`, `assets/`, `qa/`, `v6/`, `v7/`, `masters/`, `pose_library/` et empreintes de référence **100 % préservés intacts** (`verify_baselines_readonly_v8.py` : `205/205` empreintes valides, `zero_mutations = true`, `overall_pass = true`).

- **Orchestrateur & reprise atomique (`production/v8/lab/run_lab_v8.py`, `lab/v8_lab_checkpoint.json`) :**
  - Exécution bornée à `5` workers CPU (`<= 5` selon `rig/hw_profile_v8.json`) avec réutilisation du rig par worker et checkpoint atomique `lab/v8_lab_checkpoint.json` (vérifié : reprise instantanée `pending = 0/8` en `0,0 s`).
- **Production complète des 8 tests du Laboratoire d'Animation (`lab/test_01_vol_naturel/` .. `lab/test_08_mouvements_secondaires/`) :**
  - Pour chaque test : `normal.mp4` (`1920×1080`, `30/1 FPS` CFR, H.264 `yuv420p bt709`), `slowmo_025x.mp4` (`4,0×` ralenti sans flou d'interpolation avec HUD d'image source), `loop.mp4` (`3×` boucle fluide avec ponts cosinus `8f` et HUD timecode), `frame_by_frame_strip.jpg` (planche contact 4×3 étiquetée) et `telemetry.json` :
    1. `test_01_vol_naturel` (`5,0 s` / `150 f`) : vol stationnaire, croisière, compensation rafale de vent et virage incliné (`3/4R -> fly -> front -> 3/4L`), `max_jerk_px_f3 = 0,13426`, `blink_interval_std_s = 0,5154`.
    2. `test_02_decollage_atterrissage` (`5,0 s` / `150 f`) : anticipation accroupie (`squash_y = 0,87`) -> poussée -> croisière -> freinage -> `landing_prep` -> compression au sol et stabilisation, `max_jerk_px_f3 = 0,12154`, `blink_interval_std_s = 0,6594`.
    3. `test_03_expressions_visage` (`5,6 s` / `168 f`) : transitions lisibles à `0 dB` (`curiosity -> wonder -> joy -> worry -> compassion -> relief -> tenderness`), `max_jerk_px_f3 = 0,01200`, `blink_interval_std_s = 0,6486`.
    4. `test_04_yeux_originaux` (`5,0 s` / `150 f`) : preuve pixel-lock + encart macro `3,0×` (`hat_max_diff = 0,0`, `eye_max_diff_on_visemes = 0,0`, `outer_eye_rim_diff = 0,0`, `eye_socket_ssim = 0,92815` / `0,94357` / `0,96620`, `iris_shift_max_px = 1,573 <= 3,5`), `max_jerk_px_f3 = 0,00025`, `blink_interval_std_s = 1,0866`.
    5. `test_05_manipulation_panier` (`5,0 s` / `150 f`) : inertie pendulaire (`[-26,0, +26,0]°`), récolte `forage_reach` (`pollen_fill` `0,18 -> 0,929`) et versement de pollen, `basket_alpha_area_min = 20 498 > 0`, `max_jerk_px_f3 = 0,09108`, `blink_interval_std_s = 0,8870`.
    6. `test_06_interaction_fleur` (`5,0 s` / `150 f`) : approche sur `ghibli_bg_08.png` derrière occultation végétale (`VegetationLayer`), inhalation parfum yeux clos, atterrissage sur pétale avec `PetalPhysicsSpring` (`dip_px = 17,273 >= 6,0`), `contact_shadow_max = 1,0` et récolte (`basket_alpha_area_min = 14 642`), `max_jerk_px_f3 = 0,05495`, `blink_interval_std_s = 0,6824`.
    7. `test_07_dialogue_lipsync` (`4,5 s` / `135 f`) : visèmes spectraux FFT français (`A`, `E_I`, `M_B_P`, `O_U`, `closed`) synchronisés sur `02_lili_coquelicots_emerveillement_qwen3_vd.wav` (`48 kHz`), `lip_sync_lag_frames = 1 <= 2`, `lip_sync_corr = 0,9221`, `silent_mouth_closed_ratio = 1,0 >= 0,95`, `viseme_active_coverage = 0,7037 >= 0,65`, `max_jerk_px_f3 = 0,00224`, `blink_interval_std_s = 0,4203`.
    8. `test_08_mouvements_secondaires` (`5,0 s` / `150 f`) : test d'impulsion montrant le déphasage étagé `Spring1D` (`spring_lags_frames` : `ant_l=1f`, `wings=1f`, `ant_r=2f`, `hat=2f`, `hat_flower=3f`, `backpack=3f`, `basket=4f`, `collar=7f`, `lantern=7f`), `max_jerk_px_f3 = 0,30346`, `blink_interval_std_s = 0,5228`.
- **Inspecteur HTML5 Offline (`production/v8/lab/lab_inspector.html`, `lab_inspector_builder.py`) :**
  - Application autonome HTML5/CSS/JS embarquant la télémétrie des 8 tests (zéro requête `fetch` CORS sur `file://`), permettant de basculer entre les 8 tests, `1.0x Normal`, `0.25x Slow-Mo`, `3x Loop` et `Frame-by-Frame` (`< -1f` / `+1f >`), avec planche `frame_by_frame_strip.jpg` et `telemetry.json`.
- **Contrôle QA Boîte Noire & Inspection Visuelle (`qa_lab_v8.py`, `qa_lab_v8_report.json`) :**
  - **`qa_lab_v8.py` : `overall_pass = True`** (`8/8` tests `PASS`, `global_blink_interval_std_s = 0,693 >= 0,35`, `mid_black_frames = 0`, `unexpected_flashes = 0`, `consec_freeze_frames < 4`, Playwright headless + interactif sans aucune erreur JS/console).
  - Inspection visuelle des `8` planches `frame_by_frame_strip.jpg` confirmant la fidélité canonique de Lili, l'absence de carré blanc/frange alpha, des arcs fluides et des expressions lisibles.
  - **Checkpoint M3 :** `abeille-voyageuse/production/v8/checkpoints/state_m3.md`.

---

## 18. Pilote Cinématographique des Coquelicots V8 (`production/v8/pilot_poppy/`) — Jalon M4 (29,0 s, 10 Étapes, Double Export Audio + Silent, Comparatif V6/V7/V8) — **TERMINÉ & VALIDÉ (28/12/2026)**

> **Protection des acquis :** Pilotes V2–V6 (`Pilote_Coquelicots_7Plans_*.mp4`), masters V6/V7 (`L_Abeille_Voyageuse_*.mp4`), `rig/`, `motion/`, `lab/`, `qa/`, `v6/`, `v7/`, `pose_library/`, `ghibli_film/` et voix validées (`50` WAV `48 kHz` + `5` TTS WAV) **100 % préservés intacts** (`verify_baselines_readonly_v8.py` : `205/205` empreintes valides, `zero_mutations = true`, `overall_pass = true`).

- **Moteur de rendu & reprise atomique (`production/v8/pilot_poppy/render_pilot_poppy_v8.py`, `v8_pilot_checkpoint.json`) :**
  - Rendu parallèle borné à `5` workers CPU (`<= 5` selon `rig/hw_profile_v8.json`) avec cache sans perte par étape et reprise atomique vérifiée (`10/10` étapes sautées via `[RESUME SKIP]` lors d'une relance).
  - Durée exacte : **`29,0 s` (`870` images à `30/1 FPS` CFR)** sur les décors peints conservés (`ghibli_bg_02.png`, `ghibli_bg_03.png`, `ghibli_bg_08.png` et cartes de profondeur).
  - **10 étapes narratives (`shot-director`) & frontière exacte `sc_05` / `sc_06` :**
    - `sc_05` (`0,00–13,50 s`, `405` images `0..404`) : `B01` Découverte du coquelicot (`0,00–3,00 s`, collines/rivière sans répétition maison-arbre) -> `B02` Réaction regard & antennes (`3,00–5,20 s`, déclenchement décalé regard→antennes→tête→corps) -> `B03` Ralentissement du vol (`5,20–7,70 s`, occultation `VegetationLayer` réelle) -> `B04` Observation de la fleur (`7,70–11,20 s`, silence contemplatif `7,70–9,20 s` puis `lili_oh_gasp_qwen3_48k.wav` à `9,30–9,72 s`) -> `B05` Préparation de l'atterrissage (`11,20–13,50 s`, `landing_prep` contre-plongée).
    - `sc_06` (`13,50–29,00 s`, `465` images `405..869`) : `B06` Pose naturelle (`13,50–15,10 s`, touchdown sur vrai pétale peint + ombre de contact) -> `B07` Réaction du pétale au poids (`15,10–17,10 s`, gros plan macro, `PetalPhysicsSpring` **`dip_px = 17,4124 px >= 6,0`**) -> `B08` Récolte du pollen (`17,10–21,10 s`, `forage_reach` avec panier tressé continu `100%`, `min_basket_alpha_area = 20 498 px > 0`, remplissage `0,15 -> 0,90`) -> `B09` Émerveillement (`21,10–25,30 s`, bokeh 85 mm, `02_lili_coquelicots_emerveillement_qwen3_vd.wav` à `21,30–24,08 s`, marge de `1,22 s` avant décollage) -> `B10` Décollage (`25,30–29,00 s`, anticipation accroupie -> poussée -> rebond du pétale -> courbe en S + `~1,0 s` de respiration finale).
  - Handoffs réutilisables pour M5 exportés dans `production/v8/pilot_poppy/` : `sc_05_handoff_v8.mp4` + `sc_05_audio_48k.wav` et `sc_06_handoff_v8.mp4` + `sc_06_audio_48k.wav`.
- **Double Export Vérifié (`abeille-voyageuse/production/masters/`) :**
  - `Pilote_Coquelicots_V8_Audio_1080p30.mp4` (`42,70 Mo`) : `1920×1080`, `30/1 FPS` CFR, `h264 High L4.1 yuv420p bt709 +faststart`, `aac 48000 Hz` stéréo `lang=fra`, **`-15,9 LUFS`**, **`TP = -1,5 dBTP`**, `av_duration_diff_s = 0,0 s`.
  - `Pilote_Coquelicots_V8_Silent_1080p30.mp4` (`41,73 Mo`) : flux vidéo identique (`870` images), **sans flux audio (`-an`, `0` flux audio)** pour valider la lisibilité émotionnelle à `0 dB`.
- **Comparatif V6 / V7 / V8 & Contrôle QA (`qa_pilot_v8.py`, `compare_pilots_v6_v7_v8.py`) :**
  - **`qa_v8_suite.py --mode pilot` : `overall_pass = True`** (`decode_ok = True`, `mid_black_frames = 0`, `unexpected_flashes = 0`, `max_consec_freeze_frames = 1`, `max_jerk_px_f3 = 0,91524 <= 2,5`, `blink_interval_std_s = 1,2883 >= 0,35`, `lip_sync_lag_frames = 0 <= 2`, `silent_mouth_closed_ratio = 1,0 >= 0,95`).
  - Livrables comparatifs & inspection visuelle (`read_file` sur `pilot_beats_strip.jpg`, `comparatif_pilote_strip.jpg`, `qa/pilot_v8_qa_sheet.jpg`) : `pilot_poppy/Comparatif_Pilote_V6_V7_V8_1080p30.mp4` (`27,52 Mo`), `pilot_poppy/comparatif_pilote_strip.jpg`, `pilot_poppy/pilot_beats_strip.jpg`, `pilot_poppy/pilot_telemetry.json`, `pilot_poppy/RAPPORT_PILOTE_COQUELICOTS_V8.md`.
  - **Checkpoint M4 :** `abeille-voyageuse/production/v8/checkpoints/state_m4.md`.

---

## 19. Film Complet 21 Scènes Cinéma 2D V8 (`production/v8/scenes/`, `production/masters/`) — Jalon M5 (Déploiement Intégral, Master V8, Comparatif V6 vs V8 & Rapport QA Final 10 Critères) — **TERMINÉ & VALIDÉ (28/12/2026)**

> **Protection des acquis :** Masters `V6` (`1 786,96 Mo`), `V6_Partage` (`336,81 Mo`), `V7` (`715,93 Mo`), pilotes `V2–V8` (`Pilote_Coquelicots_*.mp4`), `rig/`, `motion/`, `lab/`, `pilot_poppy/`, `qa/`, `v6/`, `v7/`, `pose_library/`, `ghibli_film/` et voix validées (`50` WAV `48 kHz` + `5` TTS WAV) **100 % préservés intacts** (`verify_baselines_readonly_v8.py` : `205/205` empreintes valides, `zero_mutations = true`, `overall_pass = true`).

- **Moteur de rendu complet & reprise atomique (`production/v8/render_film_v8.py`, `checkpoints/v8_film.json`) :**
  - Exécution parallèle bornée (`<= 5` workers CPU selon `rig/hw_profile_v8.json`, `gc.collect()` entre scènes) avec checkpoint atomique `temp + os.replace()` par scène (`status="validated_v8"`, `input_hash` SHA-256, `qa_passed=true`, `av_diff_s=0.0`, télémétrie lip-sync).
  - Toutes les **21 scènes** (`sc_01`..`sc_20` + `credits_final`) produites sous `production/v8/scenes/{sid}.mp4` + `{sid}_telemetry.json` (`1920×1080`, `30/1 FPS` CFR, `h264 High L4.1 yuv420p bt709 +faststart`, `aac 48000 Hz` stéréo `lang=fra`, `av_duration_diff_s = 0,0 s`, `lip_sync_lag_frames <= 1`, `viseme_active_coverage >= 0,901`, `silent_mouth_closed_ratio = 1,0`, fondus enchaînés 10 frames sur les coupes internes).
  - **Mises à niveau cinématographiques V8 :**
    - `LiliCinemaRigV8` (`13+` parties indépendantes, `soft_mesh_cage_warp`, regard borné `<= 3,5 px`, clignements Poisson `2f/2f/3f`, 9 visèmes spectraux FFT français) + bibliothèque `motion/` (`HermiteArc` $C^2$, `velocity_squash_stretch`, `micro_*`, `LanternLightField` point-light vacillant 2D sur Lili & prairie en `sc_18`, `LIGHT_GOLDEN_HOUR` en `sc_16`, crépuscule arc-en-ciel en `sc_17`/`sc_19`).
    - Casting secondaire V8 (`sway_flower_blooms_v8` individuel par fleur en `sc_07`/`sc_08`/`sc_09`, `apply_secondary_mouth_blink_roi` avec `top_roi_diff = 0,0`, `compute_eyeline_gaze_toward_lili` en champs/contrechamps).
    - **Continuité & non-duplication (`SPEC §7.1`) :** `sc_05` (`13,50 s`, `405` f) réutilise `pilot_poppy/sc_05_handoff_v8.mp4` ; `sc_06` (`21,00 s`, `630` f) réutilise `pilot_poppy/sc_06_handoff_v8.mp4` avec extension champ/contrechamp de `5,50 s` (`ghibli_bg_03.png` / `bg_03_poppies_talk.png`, `fleurs_bienvenue_48k.wav`) après l'étape 9 avant décollage (`max_cross_scene_hist_ssim(sc_05, sc_06) = 0,4897 < 0,98`) ; `sc_13` sans double-exposition fantôme ; `sc_14` propre (`shot4_bg_clean.png`, zéro « honeybee girl ») ; `sc_19` `winter_bonnet` strictement borné au plan neige et chapeau fleuri restauré sur `"Bzzz..."` ; `credits_final` p.15 verbatim masqué sur ciel étoilé avec Lili nocturne harmonisée.
- **Masters Finaux 21 Chapitres & EBU R128 2 Passes (`abeille-voyageuse/production/masters/`) :**
  - `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30.mp4` (`CRF 16`, **`665,5 Mo`**) : `17 026` images (`567,5333 s`), `1920×1080`, `30/1 FPS` CFR, `h264 High L4.1 yuv420p bt709 +faststart`, `aac 48000 Hz` stéréo `lang=fra`, **`-16,0 LUFS`**, **`TP = -1,4 dBTP`**, `LRA = 7,7 LU`, `av_duration_diff_s = 0,0 s`, **`21` chapitres MP4**, `decode_ok = True`, `0` frame noire, `0` flash.
  - `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30_Partage.mp4` (`CRF 21`, **`315,7 Mo`**) : spécifications flux/chapitres/loudness identiques (`17 026` images, `av_duration_diff_s = 0,0 s`, `-16,0 LUFS`, `TP = -1,4 dBTP`).
- **Comparatif V6 vs V8, Planches QA & Rapport Final 10 Critères (`production/v8/`) :**
  - `Comparatif_Film_V6_vs_V8_1080p30.mp4` (`21,78 Mo`, `40,0 s`, `1920×1080`, `30/1 FPS` CFR) + `comparatif_v6_v8_strip.jpg` (`1 567,0 Ko`).
  - `RAPPORT_QA_FINAL_V8.md` : évaluation complète des 10 critères qualité + tableau comparatif V6/V7/V8 + métriques vérifiées des 21 scènes.
  - **`qa_v8_suite.py --mode full_film` : `overall_pass = True`** (`verify_baselines_readonly_v8 = PASS` + `qa_full_film_v8 = PASS`, planches `qa/full_film_v8_part1.jpg`, `qa/full_film_v8_part2.jpg` et `comparatif_v6_v8_strip.jpg` inspectées visuellement).
  - **Checkpoint M5 :** `abeille-voyageuse/production/v8/checkpoints/state_m5.md`.

---

## 20. Animation 2D Cinématographique V9 (`production/v9/`) — Pilotes Prioritaires Coquelicots & Fleur Fatiguée + Workflows ComfyUI Pika H3 Flex FL2VA — **PILOTES V9 VALIDÉS, ATTENTE FILE COMFYUI (29/12/2026)**

> **Protection des acquis :** Masters `V6`, `V6_Partage`, `V7`, `V8`, `V8_Partage`, pilotes `V2–V8`, décors, voix (`50` WAV `48 kHz` + `5` TTS WAV) et assets canoniques **100 % préservés intacts**. Aucun push/merge Git effectué, aucune dépense cloud engagée.
> **Règle vocale verrouillée :** **100 % français natif à accent parisien** (`TTS-Audio-Suite`, `Qwen3-TTS 1.7B VoiceDesign`, `language: "French"`, `"pure native Parisian French accent"`).

- **Diagnostic V8 & Nouveau Découpage Technique V9 :**
  - `abeille-voyageuse/production/v9/RAPPORT_ANALYSE_V8_ET_DECOUPAGE_V9.md` (analyse image par image de `1:52–1:56` et `4:56`, plan de déploiement sur les 21 scènes).
- **Architecture V9 (`abeille-voyageuse/production/v9/engine/`) :**
  - `world_v9.py` : caméra multiplan 2,5D depth-sliced, **plongée POV cinétique** entre coquelicots peints, occultation Z propre (`include_stems=False`), flexion pétale élastique (`~24,5 px`), souffle d'ailes (*downwash*), reflets rivière animés, **réveil organique** de la tige (onde dorée douce + redressement élastique sans pop).
  - `animator_v9.py` : `WingDriverV9` (7 modes : `fast`, `flutter`, `glide`, `brake`, `clap`, `gentle`, `rest`), `SecondaryChainV9` (ressorts amortis chapeau/fleur/sac/antennes/panier), `pose_switch_smear`, `pre_speech_inhale`, regard directionnel borné `<= 3,5 px` sur `LiliCinemaRigV8` read-only.
- **Intégration ComfyUI Locale (`production/v9/comfy/`, `video_pika_h3_flex_fl2va`, 100 % gratuit / local) :**
  - `14` keyframes canoniques Start/End (`1024×576`) générés et uploadés dans ComfyUI (`keyframes/`).
  - `7` workflows `Pika H3 Flex FL2VA` 6 steps (`workflows/wf_poppy_land.json`, `wf_poppy_react.json`, `wf_poppy_forage.json`, `wf_poppy_takeoff.json`, `wf_poppy_fly.json`, `wf_tired_approach.json`, `wf_tired_awaken.json`) validés (`valid: true`, `error_count: 0`, `spends_credits: false`).
  - Job test **`14e498d5-a186-4b03-aaca-f075bf320339`** (`wf_poppy_land.json`) en file d'attente position 2 (respect strict du choix utilisateur de ne **pas** annuler le job préexistant `ef99738f-0349-4b0b-bc73-138babf70fba` en position 1).
- **Pilotes V9 Livrés & QA (`qa_v9_pilots.py` — `overall_pass = true`, 4/4 `PASS`) :**
  1. **Pilote Coquelicots V9 (`26,80 s`, `804 f`, 10 plans) :** `production/masters/Pilote_Coquelicots_V9_Audio_1080p30.mp4` (`42,41 Mo`, `-15,77 LUFS`, `TP -1,50 dBTP`, `av_diff = 0,0 s`) + `Silent` (`41,56 Mo`). `mid_black = 0`, `flashes = 0`, `max_freeze = 0`, `max_jerk = 0,83422`, `peak_petal_dip_px = 24,5023`, `blink_std = 1,2054 s`, `lag = 0 f`, `corr = 0,9397`, `sil_closed = 1,0`, panier `S06/S07/S08` (`14 642 / 33 488 / 20 498 px`).
  2. **Pilote Fleur Fatiguée V9 (`24,20 s`, `726 f`, 8 plans) :** `production/masters/Pilote_Fleur_Fatiguee_V9_Audio_1080p30.mp4` (`34,07 Mo`, `-15,89 LUFS`, `TP -1,67 dBTP`, `av_diff = 0,0 s`) + `Silent` (`33,31 Mo`). `mid_black = 0`, `flashes = 0`, `max_freeze = 0`, `max_jerk = 0,04196`, `blink_std = 1,2817 s`, `lag = 0 f`, `corr = 0,9584`, `sil_closed = 1,0`.
- **Comparatifs Côte à Côte V8/V9 & Rapports (`production/v9/`) :**
  - `comparisons/Comparatif_Poppy_V8_vs_V9_1080p30.mp4` + `comparatif_poppy_v8_v9_strip.jpg`.
  - `comparisons/Comparatif_Fleur_Fatiguee_V8_vs_V9_1080p30.mp4` + `comparatif_fleur_fatiguee_v8_v9_strip.jpg`.
  - `abeille-voyageuse/production/v9/RAPPORT_PILOTES_V9.md`, `pilots/poppy/slowmo_landing_v9_strip.jpg`, `pilots/tired_flower/slowmo_revival_v9_strip.jpg`.
- **Pilotes Hybrides V9 ComfyUI (`LTX-2 19B Distilled FP8` + Multiplan V9 + Lip-Sync FR Parisien) — VALIDÉS (`8/8` clips LTX-2 locaux gratuits sur AMD Radeon RX 6700 XT, `~148–193 s`/clip, `0` erreur finale) :**
  - Benchmark matériel réel : `Pika H3 Flex FL2VA` (`minimax_h3_fl2va` INT8 + `qwen3vl_32b_nvfp4`) basculait en émulation CPU (`0 % GPU`, bloqué `0/6` après 6 min) ; **`LTX-2 19B Distilled FP8`** (`768×448`, `73 f = 2,92 s`, 8 étapes, `VAEDecodeTiled`, `tile_size=256` VRAM-safe) s'exécute nativement sur la **RX 6700 XT** à **`~11–14 s/step`**.
  - `8/8` clips dans `production/v9/comfy/outputs_ltx2/` : `ltx2_poppy_fly.mp4` (`176,8 s`), `ltx2_poppy_react.mp4` (`188,5 s`), `ltx2_poppy_land.mp4` (`184,2 s`), `ltx2_poppy_forage.mp4` (`180,3 s`), `ltx2_poppy_takeoff.mp4` (`148,3 s`, graine `9194`), `ltx2_tired_approach.mp4` (`192,6 s`), `ltx2_tired_listen.mp4` (`148,6 s`), `ltx2_tired_awaken.mp4` (`168,4 s`).
  - **Masters Hybrides V9 ComfyUI (`production/masters/`) :**
    - `Pilote_Coquelicots_V9_ComfyUI_1080p30.mp4` (`41,59 Mo`, `26,80 s`, `1920×1080@30` H.264 `yuv420p`, AAC `48 kHz` stéréo `fra`, accent parisien natif `-15,77 LUFS`).
    - `Pilote_Fleur_Fatiguee_V9_ComfyUI_1080p30.mp4` (`33,47 Mo`, `24,20 s`, `1920×1080@30` H.264 `yuv420p`, AAC `48 kHz` stéréo `fra`, accent parisien natif `-15,89 LUFS`).
  - **Comparatifs V8 vs V9 ComfyUI (`production/v9/comparisons/`) :** `Comparatif_Poppy_V8_vs_V9_ComfyUI_1080p30.mp4`, `Comparatif_Fleur_Fatiguee_V8_vs_V9_ComfyUI_1080p30.mp4`, `pilote_coquelicots_v9_comfyui_strip.jpg`, `pilote_fleur_fatiguee_v9_comfyui_strip.jpg`.
- **Prochaines étapes :**
  1. Validation artistique par visionnage/écoute (image + voix parisiennes) des deux pilotes hybrides **V9 ComfyUI**.
  2. Déploiement de la même pipeline hybride (**`LTX-2 19B Distilled`** sur les plans héros + multiplan V9 + lip-sync spectral FR parisien) sur les **21 scènes** pour assembler `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V9_1080p30_Partage.mp4`.

---

## 21. Véritable Film d'Animation V10 (`production/v10/`) — Audit V9, 3 Extraits de Validation (A/B/C) & 2 Pilotes 7 Plans Complémentaires — **VALIDÉS QA (30/12/2026)**

> **Protection des acquis :** Tous les masters `V1–V9` sont **100 % préservés intacts**. Aucun push/merge Git effectué, aucune dépense cloud engagée. **ComfyUI `v0.50.0`** vérifié actif sur `AMD Radeon RX 6700 XT` (`12 Go` VRAM dédiée).
> **Règle vocale verrouillée :** **100 % français natif à accent parisien** (`TTS-Audio-Suite`, `Qwen3-TTS 1.7B VoiceDesign`, `language: "French"`).

- **Audit complet des 6 rendus V9 & storyboards V10 (7 plans/scène) :** `abeille-voyageuse/production/v10/RAPPORT_AUDIT_V9_ET_STORYBOARDS_V10.md` (corrections ciblées : `8–19 s` Coquelicots — dérive d'yeux `react`, ralentis `1,58×`, saut d'échelle `forage` ; `10–20 s` Fleur Fatiguée — ralenti `2,02×`, pollen néon vert, tête dans la fleur, tige coupée en haut).
- **Moteur V10 (`production/v10/engine/`) :**
  - `botanical_v10.py` : réveil progressif en 4 étapes (retour des couleurs chaudes, redressement élastique de la tige, reprise de volume/ouverture des pétales, brise continue) + arc de pollen **or chaud** (zéro néon vert, zéro clipping bord haut/tête).
  - `clips_v10.py` : **vitesse native `1,0×` stricte** sur `LTX-2` (fini les ralentis mous `setpts > 1,1×`) + harmonisation colorimétrique vers `1920×1080@30` CFR `bt709`.
- **3 Extraits de Validation (`production/v10/extracts/`) :** `Extrait_A_Vol_Comparatif_V10.mp4`, `Extrait_B_Atterrissage_Pollen_V10.mp4`, `Extrait_C_Renaissance_Fleur_V10.mp4` (+ planches `Extrait_{A,B,C}_strip.jpg`).
- **Pilotes V10 7 Plans (`production/masters/`, `qa_and_compare_v10.py` — `OVERALL: PASS`, 4/4 `PASS`) :**
  1. `Pilote_Coquelicots_V10_Cinema_1080p30.mp4` (`39,25 Mo`, `24,60 s`, `736 f`, `blk=0`, `fl=0`, `frz=1`, **note interne argumentée `92/100`**) + `Silent` (`38,52 Mo`).
  2. `Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4` (`35,93 Mo`, `24,60 s`, `738 f`, `blk=0`, `fl=0`, `frz=1`, **note interne argumentée `91/100`**) + `Silent` (`35,16 Mo`).
- **Comparatifs V9 vs V10 & Rapport Final (`production/v10/`) :**
  - `comparisons/Comparatif_Coquelicots_V9_vs_V10_1080p30.mp4` + `comparatif_coquelicots_v9_v10_strip.jpg`.
  - `comparisons/Comparatif_Fleur_Fatiguee_V9_vs_V10_1080p30.mp4` + `comparatif_fleur_fatiguee_v9_v10_strip.jpg`.
  - `RAPPORT_COMPARATIF_ET_QA_V10.md`, `qa/qa_v10_pilots_report.json`.
- **Benchmark matériel `MiniMax H3` vs `LTX-2` (ComfyUI `v0.50.0` + AMD Radeon RX 6700 XT `12 Go` VRAM dédiée) :**
  - `MiniMax H3` (`5db1ce70`, `minimax_h3_fl2va_pruned_int8_convrot` + `pika_h3_flex_fl2va_v1_bf16`, `768×448`, `2 s`, 6 étapes) : `7,09 Go` VRAM dédiée, `28,37 Go` RAM, mais **`0 %` GPU Compute**, **`0` nœud terminé (`events_seen: 0`) après ~10 min** (émulation CPU lente `NVFP4/INT8` sur RDNA 2) → annulé proprement et VRAM libérée.
  - **`LTX-2 19B Distilled FP8`** (`768×448`, `2,92 s`, 8 étapes, `VAEDecodeTiled`) : **`142–184 s`/clip** en natif sur la RX 6700 XT.
- **Film Complet V10 Assemblé (`assemble_full_film_v10.py`, non destructif — `V1–V9` intacts) :**
  - `abeille-voyageuse/production/masters/L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V10_1080p30_Partage.mp4` (**`292,46 Mo`**, **`556,185 s` / `9 min 16,19 s`**, **`16 684` images**, `1920×1080`, `30/1 FPS` CFR, H.264 High L4.1 `yuv420p` `bt709`, AAC `48 kHz` stéréo `lang=fra`, **`20` chapitres MP4**, `+faststart`, `LRA = 9,7 LU`, **`True Peak = -1,3 dBFS`**, `0` erreur de décodage).
  - Intègre directement **`Pilote_Coquelicots_V10_Cinema_1080p30.mp4`** (`sc_05–06`) et **`Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4`** (`sc_13`) avec les 17 autres scènes validées V8 (voix françaises accent parisien natif).
  - QA JSON : `production/v10/qa/qa_full_film_v10_report.json` + planches de transition `v10_film_check_poppy.jpg` et `v10_film_check_flower.jpg`.
- **Prochaines étapes :** validation humaine par visionnage/écoute intégral du film V10, puis extension progressive de la méthode `LTX-2 1,0×` + multiplan V10 aux autres scènes prioritaires (`sc_01–04`, `sc_07–12`, `sc_14–20`) si souhaité.

---

## 22. Animation 2D Cinématographique V11 (`production/v11/`) — MiniMax H3 Non-Turbo, Upscaling `v11_cel_restore`, Three.js r186 & Film Complet 20 Chapitres — **LIVRÉ & VÉRIFIÉ QA (31/12/2026)**

> **Protection des acquis :** Tous les masters `V1–V10` et assets canoniques (`lili_pollen.png`, `lili_fly.png`, `lili_lantern.png`) sont **100 % préservés intacts**. Aucun push/merge Git effectué, aucune dépense cloud engagée.
> **Règle vocale verrouillée :** **100 % français natif à accent parisien** (`48 kHz` stéréo `lang=fra`).

- **Audit complet V10 & plan V11 :** `abeille-voyageuse/production/v11/RAPPORT_DIAGNOSTIC_V10_ET_PLAN_V11.md` (planches d'audit `v11/audit/v10_full_part1.jpg`, `v10_full_part2.jpg`).
- **Pipeline Upscaling 2D (`production/v11/engine/upscale_v11.py`) :** dénoising bilatéral doux + Lanczos 2 passes + masque d'encrage Sobel (`v11_cel_restore`) + anti-shimmer EMA (`Laplacien 27,1 -> 40,8`, `audit/upscale_benchmark_v11.jpg`, zéro halo sur les aplats aquarelle).
- **Scène interactive Three.js r186 (`production/v11/threejs/lili_stage_v11.html`) :** conforme à `/threejs-animation` (`10/10 PASS` + `node --check OK` : `THREE.Timer`, `setAnimationLoop`, `AnimationMixer`, `InterpolateSmooth`/`Bezier`, `makeClipAdditive`, `MathUtils.damp`, `uncacheRoot`, tige segmentée & morph targets pétales + flux pollen).
- **Pilotes Prioritaires V11 (`production/masters/`, `qa_v11.py` `PASS`):**
  1. `Pilote_Fleur_Fatiguee_V11_1080p30.mp4` (`30,16 Mo`, `24,20 s`, `726 f`, `7` plans continus `A→G` avec `MiniMax H3 non-turbo` `approach → listen → awaken` + `v11_cel_restore` + lip-sync FR `S05`, **`-16,0 LUFS`**, TP **`-1,8 dBFS`**, `blk=0`, `frz=0`, **zéro téléportation, vrai redressement organique de la tige**).
  2. `Pilote_Coquelicots_V11_1080p30.mp4` (`39,91 Mo`, `26,80 s`, `804 f`, `8` plans avec `5` plans `MiniMax H3 non-turbo` + `v11_cel_restore` + POV + lip-sync FR `S09`, **`-15,9 LUFS`**, TP **`-1,5 dBFS`**, `blk=0`, `frz=0`).
- **Film Complet V11 (18 autres chapitres re-dirigés via `engine/redirect_scenes_v11.py` : caméras Hermite C1, particules/météo par saison, halos & vignette) :**
  - **`L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_Master_1080p30.mp4`** (`CRF 15`, **`714,55 Mo`**, `558,131 s` / `9 min 18 s`, `16 741 f`, `20` chapitres MP4, `1920×1080@30/1` CFR `bt709`, AAC `48 kHz` `fra`, **`-16,0 LUFS`**, TP **`-1,4 dBFS`**, `frz=0`, `0` noir en cours de film — seul fondu de fin `557,77–558,03 s`).
  - **`L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_1080p30_Partage.mp4`** (`CRF 21`, **`277,40 Mo`**, mêmes specs/chapitres/loudness).
- **Rapports & comparatifs (`production/v11/`) :** `Rapport_QA_V11.md`, `Comparatif_V10_V11.md`, `qa/qa_v11_report.json`, 4 vidéos comparatives V10 vs V11 & planches `v11_full_part1.jpg`, `v11_full_part2.jpg`.
- **Statut :** terminé et vérifié techniquement + planches visuelles ; en attente de visionnage/écoute humaine intégrale. Aucun push Git effectué.

---

## 23. Animation 2D Cinématographique V12 (`production/v12/`) — Bible Artistique, 13 Plans MiniMax H3 Non-Turbo, Zéro Fantôme (`05:50` & 15 Plages), Audit Vocal Parisien — **LIVRÉ & QA `5/5 PASS` (31/12/2026)**

> **Protection des acquis :** Tous les masters `V1–V11` et références canoniques (`lili_pollen.png`, `lili_fly.png`, `lili_lantern.png`) sont **100 % préservés intacts**. Aucun push/merge Git effectué, aucune dépense cloud engagée.
> **Verdict vocal honnête (Section 11) :** 3 essais `Qwen3-TTS 1.7B VoiceDesign` générés (`Test_Narratrice_Accent_Parisien_V12.wav`) et **écoutés** — `essai_1` et `essai_2` rejetés (nasales/prononciation altérées : *« déplace »*, *« matam »*, *« cet enstante »*), `essai_3` naturel mais timbre variable. **Identité vocale française parisienne validée (`04_narratrice_conte_prairie_qwen3_vd.wav`, Lili, Vieux Tournesol) préservée intégralement.**

- **Bible artistique & technique :** `abeille-voyageuse/production/v12/Bible_Artistique_V12.md` (principes de *Le Château ambulant*, *Kiki*, *Totoro*, *Arrietty* sans copie).
- **Correction anti-fantôme globale (`engine/deghost_v12.py`) :** scan complet (`audit/scan_all_crossfades.py`) puis suppression des **15 fondus enchaînés internes** dédoublant Lili (`sc_01`, `sc_02`, `sc_09`, `sc_10×4`, **`sc_15` @ `05:50`**, `sc_17`, `sc_18×2`, `sc_19×4`). Preuve visuelle : `qa/v12_proof_5m50_no_ghost.jpg`.
- **5 nouveaux plans `MiniMax H3 non-turbo` (20 étapes, `672×384@24`, `v11_cel_restore`, `5/5` réussis, `0` erreur) — soit `13` plans MiniMax H3 au total dans V12 :**
  - `minimax_v12_sunflower_talk.mp4` (`766,6 s`), `minimax_v12_sunflower_listen.mp4` (`756,5 s`), `minimax_v12_roses_scent.mp4` (`762,2 s`), `minimax_v12_picnic_alive.mp4` (`767,0 s`), `minimax_v12_sunset_sleep.mp4` (`761,8 s`).
- **Livrables V12 (`production/masters/`, `qa_v12.py` : `overall_pass = true`, `5/5 PASS`) :**
  1. `Pilote_Coquelicots_V12_1080p30.mp4` (`39,91 Mo`, `26,80 s`, `-15,9 LUFS`, TP `-1,5 dBFS`, `mid_blk=0`, `frz=0`).
  2. `Pilote_Fleur_Fatiguee_V12_1080p30.mp4` (`30,16 Mo`, `24,20 s`, `-16,0 LUFS`, TP `-1,8 dBFS`, `mid_blk=0`, `frz=0`).
  3. `Pilote_Vieux_Tournesol_V12_1080p30.mp4` (`38,07 Mo`, `32,00 s`, `-16,1 LUFS`, TP `-1,5 dBFS`, `mid_blk=0`, `frz=0`, `4` fondus nettoyés + `2` plans MiniMax H3).
  4. `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V12_Master_1080p30.mp4` (`CRF 15`, **`714,87 Mo`**, `558,131 s`, `20` chapitres MP4, `-16,0 LUFS`, TP `-1,4 dBFS`, `mid_blk=0`, `frz=0`).
  5. `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V12_1080p30_Partage.mp4` (`CRF 21`, **`278,93 Mo`**, mêmes specs/chapitres/loudness).
- **Rapports & comparatifs (`production/v12/`) :** `Rapport_QA_V12.md`, `Comparatif_V11_V12.md`, `qa/qa_v12_report.json`, `Comparatif_5m50_V11_vs_V12_NoGhost.mp4`, `Comparatif_Vieux_Tournesol_V11_vs_V12_1080p30.mp4`, `v12_full_part1.jpg`, `v12_full_part2.jpg`.
- **Prochaines étapes :** validation humaine par visionnage/écoute intégrale du film V12 ; aucune opération Git destructive ni push effectués.

---

## 24. V13 (rejetée artistiquement), Pilote V14 & Perfectionnement V14.1 (`production/v14/`, `production/v14_1/`) — **PILOTES & CASTING PRÊTS POUR VALIDATION HUMAINE (02/01/2027)**

> **Diagnostic V13 (honnête) :** Malgré `30/30 QA PASS` techniques, la V13 (`production/v13/`, poussée jusqu'au commit `21efc42`) utilisait un moteur SVG vectoriel procédural collé sur des décors gouache — rupture picturale nette (`S07`, `S08`, `S09`, `S12`, `S20`).
> **Rupture qualitative V14 / V14.1 :** **Zéro SVG procédural** — 100 % keyframes peintes unifiées (`Qwen-Image 2.1 Turbo`, CLIP GPU `~3,5 min/image`) + animation réelle `MiniMax H3 FL2VA` (`672×384`, `56f @ 24 fps`, `20 steps`, `~12,7 min/clip` sur RX 6700 XT ; `73f` saturait la RAM à `645 s/it`).
> **Règle d'or verrouillée :** **inspection visuelle et correction obligatoire des keyframes AVANT toute génération vidéo.**

- **Pilote V14 original (préservé intact, commits `0d0475c..97572bf` poussés sur `origin/main`) :** `production/v14/masters/L_Abeille_Voyageuse_Pilote_V14_1080p30.mp4` (`24,55 Mo`, `16,63 s`, `1920×1080@30/1 CFR`, `-16,1 LUFS`, TP `-2,5 dBFS`).
- **Pilote V14.1 corrigé (`production/v14_1/`) — 2 micro-artefacts résolus :**
  - `P01_dawn_wake_v141` (`13,4 min`) : fleur rose unique verrouillée à **gauche** du chapeau (zéro dédoublement vs V14 `f=22..31`). Preuve : `comparisons/P01_before_after_v14_vs_v141.{mp4,jpg}`.
  - `P04_poppy_landing_v141` (`12,3 min`) : sac à dos marron visible derrière les épaules, séparé du panier (zéro morphing vs V14 `f=16..27`) + goutte de rosée qui rebondit. Preuve : `comparisons/P04_before_after_v14_vs_v141.{mp4,jpg}`.
  - Master : `masters/L_Abeille_Voyageuse_Pilote_V14_1_1080p30.mp4` (`25,63 Mo`, `20,77 s`, `30/1 CFR`, AAC `48 kHz` `fra`, `-17,1 LUFS`, TP `-1,6 dBFS`).
- **Pilote émotionnel *La Fleur Fatiguée* (`32,12 s`, 10 temps dramatiques, guérison organique en 3 étapes sans flash) :**
  - `masters/Pilote_Emotionnel_Fleur_Fatiguee_V14_1_1080p30.mp4` (`36,73 Mo`, `32,12 s`, `30/1 CFR`, AAC `48 kHz` `fra`, `-17,6 LUFS`, TP `-4,7 dBFS`).
  - Planches : `qa/v141_pilot_contact_sheet.jpg`, `qa/v141_fleur_fatiguee_contact_sheet.jpg`.
- **Bible vocale française métropolitaine / accent parisien (`BIBLE_VOCALE_PARISIENNE_V14_1.md`) & pivot vers voix natives `fr-FR` :**
  - Constat honnête utilisateur : `Qwen3-TTS 1.7B VoiceDesign` conserve un léger accent anglophone (corpus EN/ZH dominant).
  - **Solution définitive testée et vérifiée à l'oreille (`audio_samples_fr_natif/`, `22` WAV `48 kHz` en `59 s`)** : **7 voix neuronales natives `fr-FR` gratuites (`edge-tts`)**, **zéro accent anglophone**, **100 % identité verrouillée identique à vie** par personnage :
    - `fr-FR-DeniseNeural` (**Narratrice** & Rose) · `fr-FR-EloiseNeural` (**Lili** & Poussin) · `fr-FR-HenriNeural` (**Vieux Tournesol**) · `fr-FR-VivienneMultilingualNeural` (**Fleur fatiguée faible/guérie** & Coccinelle) · `fr-FR-YvetteNeural` (Coquelicot & Marguerite) · `fr-FR-RemyMultilingualNeural` (Lapin & Papillon) · `fr-FR-YvesNeural` (Oiseau).
  - **Pilotes ré-assemblés en 2-passes `-16,0 LUFS` (prêts à écouter) :**
    - `masters/L_Abeille_Voyageuse_Pilote_V14_1_FR_Natif_1080p30.mp4` (`27,54 Mo`, `23,18 s`).
    - `masters/Pilote_Emotionnel_Fleur_Fatiguee_V14_1_FR_Natif_1080p30.mp4` (`37,41 Mo`, `30,49 s`).
- **Planning complet 23 scènes (`STORYBOARD_COMPLET_V14_1.md` & `PLANNING_PRODUCTION_V14_1.json`) :** `125` clips H3 `56f`, `125` keyframes, **`~33,8 h` GPU** estimées en 4 lots reprenables. Rapport complet : `production/v14_1/RAPPORT_QA_V14_1.md`.
- **En attente :** validation humaine des deux pilotes V14.1, du choix des voix secondaires et du téléchargement de `Qwen3-TTS-12Hz-1.7B-Base` avant lancement du film complet.

---

## 25. Refonte Narrative Cinéma V14.2 (`production/v14_2/`) — **0 % Narration, Voix Natives `fr-FR`, Ambiances & Silences *Ma* (02/01/2027)**

> **Diagnostic V14.1 :** *Fleur Fatiguée* contenait encore `17,0 %` de narration extérieure, `39,2 %` de dialogue et `100 %` de musique continue ; *Pilote V14.1* contenait `66,0 %` de dialogue et `100 %` de musique continue (aspect « livre audio illustré »).
> **Objectif V14.2 (« montrer plutôt que raconter ») :** **`0,0 %` de narration** dans les deux pilotes (`≤ 5 %` sur le film complet), dialogues spontanés naturels, voix natives métropolitaines verrouillées (`fr-FR-EloiseNeural` = Lili, `fr-FR-VivienneMultilingualNeural` = Fleur fatiguée), **7 couches d'ambiances/bruitages stéréo `48 kHz`**, musique sélective (`48–52 %`) et vrais silences *Ma* (`72–87 %` hors parole).

- **Pilote Principal V14.2 Cinéma FR :** `production/v14_2/masters/L_Abeille_Voyageuse_Pilote_V14_2_Cinema_FR_1080p30.mp4` (`19,32 s`, `25,61 Mo`, `1080p30 CFR`, `0,0 %` narration, `13,4 %` dialogue, `86,6 %` respiration/nature, `48,4 %` musique, `-16,2 LUFS`, TP `-1,5 dBTP`).
- **Pilote Émotionnel *La Fleur Fatiguée* V14.2 Cinéma FR :** `production/v14_2/masters/Pilote_Emotionnel_Fleur_Fatiguee_V14_2_Cinema_FR_1080p30.mp4` (`34,54 s`, `45,79 Mo`, `1080p30 CFR`, `0,0 %` narration, `27,8 %` dialogue, `72,2 %` respiration/nature, `52,4 %` musique, `-16,9 LUFS`, TP `-1,5 dBTP`).
- **Documentation & comparaison :** `SCENARIO_CINEMA_V14_2.md`, `RAPPORT_COMPARAISON_V14_1_VS_V14_2.md`, `qa/v142_metrics_comparison.json`, `qa/v142_pilot_cinema_sheet.jpg`, `qa/v142_fleur_fatiguee_cinema_sheet.jpg`.
- **Statut :** en attente de validation humaine avant lancement des lots du film complet. Aucune version antérieure modifiée.
