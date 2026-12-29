# RAPPORT INITIAL — AUDIT DU PROJET & STATUT ATOM

> **Date :** 21/12/2026  
> **Branche Git :** `main` (`1218a0e` — fichiers non suivis / modifiés préservés intacts : `render_ghibli_film_v3.py`, `enhance_ch06_for_ghibli.py`, `qa_ch06_integration.py`, `replace_film_chapter.py`, `studio_audit_film.py`, `PROJECT_STATE.md`, `ghibli_checkpoint.json`).

## 1. Statut de collaboration avec ATOM
- **Recherche effectuée :** scan récursif complet du dépôt (`abeille-voyageuse/`, `.agents/skills/`, scripts Python/JSON/Markdown) et de `C:\Users\jerem\.gemini`.
- **Résultat exact :**
  - **Aucun agent, serveur MCP, skill ou outil interactif ATOM n'est présent/accessible** dans cet environnement (aucune consultation interactive en direct n'est donc possible).
  - En revanche, **la méthodologie documentée d'ATOM est effectivement implémentée et référencée dans les scripts existants du projet** (référence vidéo `osszLHv_ayw` citée dans `ghibli_film/scripts/generate_ghibli_keyframes.py` L.3 et `ghibli_film/scripts/qa_ghibli_cadence.py` L.3) :
    1. *Keyframes 2D cohérentes Début/Fin + verrouillage anti-3D + cartes de profondeur multiplan.*
    2. *Vérification image par image de la cadence d'animation* (delta inter-images plein écran + ROI sujet, détection des *holds / on-twos / on-threes / on-ones*, zéro image noire imprévue, planches-contacts visuelles).
- **Conséquence conforme aux consignes :** aucune consultation interactive factice d'ATOM n'est revendiquée. Nous appliquons concrètement sa méthodologie documentée, complétée par les skills réellement présents (`shot-director`, `still-to-film`, `hyperframes`) et l'inspection visuelle directe des planches-contacts.

## 2. Environnement matériel et logiciel réellement vérifié
- **OS :** Windows 11, CPU Intel Core i7-13700K.
- **RAM signalée par `comfy-mcp:server_info` :** `16 935 620 608` octets (~15,8 Go disponibles). *(Note : la doc initiale mentionnait 32 Go — le dimensionnement VRAM/RAM respecte la valeur la plus prudente).*
- **GPU :** AMD Radeon RX 6700 XT (12 Go VRAM, ROCm 7.14 dans ComfyUI Desktop v0.47.0). `server_info` renvoie `gpu: null` (normal hors CUDA).
- **Python (`.venv`) :** Python 3.12.10, `cv2 4.14.0`, `PIL 13.0.0`, `numpy 2.5.5`, `playwright OK`, `edge_tts 7.4.2`. (`scipy`, `torch`, `librosa`, `soundfile`, `pydub` absents du `.venv` principal — présents uniquement dans le venv isolé de ComfyUI si nécessaire).
- **Média / CLI :** FFmpeg 9.0.1, FFprobe 9.0.1, Node v22.12.0, HyperFrames CLI 0.9.107.
- **ComfyUI local :** Installé (`v0.47.0`, à jour sauf `v0.49.3` disponible — aucune mise à jour effectuée sans autorisation), actuellement arrêté (`running: false`). Modèle éprouvé : `qwen_image_2.1_turbo_int8_convrot.safetensors` (~48 s GPU / job).
- **TTS-Audio-Suite Studio (`tts-audio-suite-studio/`) :** 5 répliques cinéma déjà générées et validées à l'oreille en WAV 48 kHz (`Qwen3-TTS 1.7B VoiceDesign` + `ChatterBox Official 23-Lang v3`).
- **Google Flow MCP :** Connecté (`signedIn: true`), mais **aucun projet ouvert** (`inProject: false`) — aucun crédit consommé sans autorisation.

## 3. Acquis validés préservés
- **Meilleur master complet existant :** `abeille-voyageuse/ghibli_film/L_Abeille_Voyageuse_Film_Studio_Ghibli_1080p_V3.mp4` (`767,44 Mo`, `275,96 s`, `1920×1080`, `30/1 FPS`, H.264 `bt709`, AAC 48 kHz stéréo `296,9 kb/s`, 12 chapitres MP4, `0,0 %` images dupliquées).
- **Références canoniques de Lili :** `assets/actors/lili_pollen.png`, `lili_fly.png`, `lili_lantern.png` + upscales HD 1536×1536 + édits pixel-locked (`closed`, `talk`, `blink`).
- **Keyframes Studio Ghibli :** 14 planches peintes (`ghibli_bg_01..10`, `_open` Ch03/05/06, `ghibli_opening_dawn`) + 11 cartes de profondeur (`depth_maps/`).
- **Musiques OST originales :** `opening_final_48k.wav` (50 s), `ending_final_48k.wav` (50 s), `bgm_meadow.mp3`, `sfx_buzz.mp3`, `sfx_breeze.mp3`.
- **Anciens masters :** tous préservés sans modification ni suppression.
