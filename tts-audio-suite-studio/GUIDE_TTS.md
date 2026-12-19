# GUIDE_TTS.md — Studio de Doublage Cinématographique Local (TTS Audio Suite + ComfyUI + MCP)

> **Installation validée le :** 17/12/2026
> **Dossier du studio :** `C:\Users\jerem\vidéo ia\tts-audio-suite-studio`
> **ComfyUI local :** `C:\Users\jerem\AppData\Local\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI` (`http://127.0.0.1:8188`)
> **Serveur MCP :** `comfy-mcp` (`C:\Users\jerem\.local\bin\comfy-mcp.exe` → `COMFY_LOCAL_URL=http://127.0.0.1:8188`)

---

## 1. Bilan matériel & environnement vérifié

| Composant | État validé |
|---|---|
| **Type d'installation** | ComfyUI Desktop `v0.47.0` (`local-desktop2-standalone`, sans ComfyUI Manager CLI) |
| **Python ComfyUI** | `3.13.12` (`.venv` dédié ComfyUI ; Python global Windows non modifié) |
| **GPU & Accélération** | **AMD Radeon RX 6700 XT** (12 Go VRAM) — `PyTorch 2.12.0+rocm7.14.0` (`torch.cuda.is_available() == True` via ROCm HIP) |
| **RAM & Disque** | `15,8 Go` RAM physique, `1 144 Go` libres sur `C:\` |
| **Runtime principal** | `torch==2.12.0+rocm7.14.0`, `torchaudio==2.11.0+rocm7.14.0`, `transformers==5.16.1`, `numpy==2.5.2` (préservés intacts) |
| **Shared Runtime isolé** | `custom_nodes/TTS-Audio-Suite/runtimes/shared_legacy_t4` — `transformers==4.57.3` + réutilisation directe de PyTorch ROCm 7.14 (requis pour Qwen3-TTS) |
| **TTS Audio Suite** | `v6.1.0` installé dans `custom_nodes/TTS-Audio-Suite` (temps de chargement ComfyUI : `2,6 s`, 0 erreur) |
| **Sauvegardes préalables** | `backups/comfyui_pip_freeze_before_tts.txt` (206 paquets), `backups/mcp_config.json.bak`, `backups/config.ini.bak` |

---

## 2. Moteurs vocaux configurés, matériel et licences

### A. Qwen3-TTS 1.7B VoiceDesign — **VALIDÉ À L'ÉCOUTE (Recommandé pour créer des voix)**
- **Node réel :** `Qwen3TTSEngineNode` (`model_variant: "Voice Design - 1.7B VoiceDesign"`, `language: "French"`, `dtype: "float16"`, `attn_implementation: "sdpa"`, `runtime_mode: "⚠️ Shared Runtime"`) → connecté à **`UnifiedVoiceDesignerNode`** (`🎨 Voice Designer`).
- **Astuce capitale (validée à l'écoute) :** Rédigez toujours `voice_instruction` en **anglais** (ex. *"Warm adult French woman storyteller voice, female age 34, pure native Parisian French accent..."*) tout en laissant `language: "French"` pour le texte parlé — cela garantit 100 % le bon genre, le bon âge et un accent français parisien natif sans accent étranger.
- **Empreinte VRAM :** ~4 Go (très confortable sur RX 6700 XT 12 Go).
- **Licence :** **Apache 2.0** (usage personnel et commercial libre).

### B. ChatterBox Official 23-Lang v3 — **VALIDÉ À L'ÉCOUTE (Recommandé pour clonage & intensité émotionnelle)**
- **Node réel :** `ChatterBoxOfficial23LangEngineNode` (`model_version: "v3"`, `language: "French"`, `exaggeration`, `cfg_weight`, `temperature`) → connecté à **`UnifiedTTSTextNode`** (`🎤 TTS Text`).
- **Astuce capitale AMD ROCm (RX 6700 XT) :** Lorsque vous connectez une **référence audio de clonage** (`opt_narrator` via `CharacterVoicesNode` / `LoadAudio`), réglez `device: "cpu"` sur `ChatterBoxOfficial23LangEngineNode` afin d'éviter le bug Windows ROCm MIOpen `batch_norm` (`miopenStatusUnknownError`) de l'encodeur de locuteur (~45 s sur i7-13700K, prononciation française 100 % native et fidélité vocale excellente). Sans référence audio, `device: "auto"` utilise le GPU mais produit une voix masculine par défaut.
- **Licence :** **MIT** (usage personnel et commercial libre).

### C. Fish Audio S2 Pro — **Node installé, checkpoint 10,3 Go NON téléchargé (non recommandé sur cette machine)**
- **Node réel :** `FishAudioS2EngineNode` (`is_api_node: false`, disponible en mode désactivé dans `TTS_Emotions_Workflow.json`).
- **Pourquoi non téléchargé par défaut :**
  1. **Matériel :** Le modèle complet `fishaudio/s2-pro` pèse **~10,3 Go** (très risqué avec `15,8 Go` de RAM système et `12 Go` VRAM sur RX 6700 XT) et la variante `s2-pro-fp8` (~8 Go) exige une carte **NVIDIA RTX 4090/5090 CUDA** selon la documentation officielle (`docs/MODEL_DOWNLOAD_SOURCES.md`).
  2. **Licence :** **Fish Audio Research License** — **usage strictement non commercial** (licence commerciale séparée requise auprès de Fish Audio).
- **Conseil :** Si vous souhaitez quand même le tester à titre non commercial, dé-mutez le node `FishAudioS2EngineNode` dans ComfyUI en ayant libéré la VRAM au préalable.

---

## 3. Contrôle des 11 émotions (paramètres réels par moteur)

| Émotion | `voice_instruction` (Qwen3-TTS 1.7B VoiceDesign) | Paramètres ChatterBox 23L v3 (`exaggeration` / `cfg_weight` / `temperature`) | Tag inline Fish S2 Pro (optionnel) |
|---|---|---|---|
| **Neutre** | `ton neutre, posé, naturel, articulation claire` | `exag=0.40`, `cfg=0.55`, `temp=0.75` | `<neutral calm tone>` |
| **Joie** | `voix joyeuse, lumineuse, souriante, enthousiaste` | `exag=0.80`, `cfg=0.45`, `temp=0.85` | `<happy cheerful tone>` |
| **Tristesse** | `voix douce, mélancolique, émouvante, rythme lent` | `exag=0.65`, `cfg=0.35`, `temp=0.75` | `<sad gentle voice>` |
| **Colère** | `voix ferme, tendue, irritée, débit appuyé` | `exag=1.10`, `cfg=0.40`, `temp=0.85` | `<angry intense tone>` |
| **Peur** | `voix tremblante, inquiète, haletante, effrayée` | `exag=0.95`, `cfg=0.35`, `temp=0.85` | `<scared trembling voice>` |
| **Surprise** | `voix vive, émerveillée, étonnée, intonation montante` | `exag=0.85`, `cfg=0.45`, `temp=0.85` | `<surprised amazed tone>` |
| **Inquiétude** | `voix douce mais légèrement anxieuse, prudente, préoccupée` | `exag=0.65`, `cfg=0.40`, `temp=0.78` | `<worried anxious tone>` |
| **Mystère** | `voix grave, feutrée, mystérieuse, rythme lent et posé` | `exag=0.55`, `cfg=0.35`, `temp=0.75` | `<mysterious low voice>` |
| **Chuchotement** | `voix chuchotée, intime, très douce, proche du micro` | `exag=0.45`, `cfg=0.35`, `temp=0.75` | `<whisper in small voice>` |
| **Hésitation** | `voix hésitante, réfléchie, pauses naturelles` + `[pause:350ms]` | `exag=0.50`, `cfg=0.35`, `temp=0.80` + `[pause:350ms]` | `<hesitant sigh>` |
| **Sarcasme** | `ton ironique, légèrement moqueur, détaché et sec` | `exag=0.80`, `cfg=0.45`, `temp=0.85` | `<sarcastic dry tone>` |

**Pauses & dialogues multi-personnages :**
- Utilisez `[pause:350ms]` ou `[pause:1s]` dans le texte (`UnifiedTTSTextNode`).
- Utilisez `[NomPersonnage]` dans `UnifiedTTSTextNode` pour changer automatiquement de voix enregistrée dans `SaveCharacterVoiceNode`.

---

## 4. Fichiers livrés & comment les utiliser

| Fichier | Usage |
|---|---|
| `TTS_Emotions_Workflow.json` | Workflow visuel réutilisable à glisser-déposer dans ComfyUI (`http://127.0.0.1:8188`) |
| `TTS_Abeille_Voyageuse_Workflow.json` | Workflow visuel prêt à l'emploi avec les profils vocaux de **L'Abeille Voyageuse** (Lili, Vieux Tournesol, Narratrice, Les Fleurs) |
| `TTS_Emotions_API.json` | Workflow au format API exécutable directement via MCP (`comfy-mcp:run_workflow`) |
| `export_wav_48k.py` | Conversion automatique des sorties FLAC ComfyUI en **WAV PCM 48 kHz 16-bit** (DaVinci Resolve, Filmora, lip-sync) |
| `outputs_abeille_voyageuse/*.wav` | Les 5 répliques françaises réellement générées et validées |

### Piloter depuis Antigravity via MCP
Dans n'importe quelle conversation Antigravity :
1. Modifiez `TTS_Emotions_API.json` (texte, `voice_instruction`, `seed`, `filename_prefix`).
2. Lancez via l'outil MCP `comfy-mcp:run_workflow` puis attendez avec `comfy-mcp:job(action="wait")` et récupérez le fichier via `comfy-mcp:fetch_outputs`.
3. **Gestion mémoire (12 Go VRAM / 15,8 Go RAM) :** Appelez toujours `comfy-mcp:free_memory(unload_models=True)` avant de basculer entre Qwen3-TTS, ChatterBox ou la génération d'images Qwen-Image.

### Convertir en WAV compatible DaVinci Resolve / Filmora / Lip-Sync
ComfyUI `SaveAudioAdvanced` enregistre en FLAC sans perte dans `ComfyUI\output\tts_abeille\`. Pour exporter en **WAV PCM 16-bit 48 kHz** (standard cinéma/montage) :
```powershell
.\.venv\Scripts\python.exe .\tts-audio-suite-studio\export_wav_48k.py
```

---

## 5. Résultats réels de validation (*L'Abeille Voyageuse*)

Tous les fichiers ci-dessous ont été **réellement synthétisés sur la RX 6700 XT via MCP**, exportés en WAV 48 kHz PCM et contrôlés par `ffprobe` + `ffmpeg volumedetect` (0 erreur Python, 0 erreur ROCm/HIP, 0 saturation) :

| Fichier WAV (48 kHz PCM 16-bit) | Personnage & Émotion | Moteur | Durée | Niveau moyen / Pic |
|---|---|---|---|---|
| `01_lili_pollen_magique_qwen3_vd.wav` | **Lili** — Joie & Bienveillance | Qwen3-TTS 1.7B VoiceDesign | `5,74 s` | `-20,7 dB` / `-6,4 dB` |
| `02_lili_coquelicots_emerveillement_qwen3_vd.wav` | **Lili** — Émerveillement & Curiosité | Qwen3-TTS 1.7B VoiceDesign | `2,78 s` | `-18,6 dB` / `-4,1 dB` |
| `03_vieux_tournesol_sagesse_qwen3_vd.wav` | **Le Vieux Tournesol** — Sagesse & Nostalgie | Qwen3-TTS 1.7B VoiceDesign | `10,78 s` | `-25,7 dB` / `-7,6 dB` |
| `04_narratrice_conte_prairie_qwen3_vd.wav` | **La Narratrice** — Conte mystérieux | Qwen3-TTS 1.7B VoiceDesign | `7,02 s` | `-18,5 dB` / `-4,9 dB` |
| `05_fleurs_merci_chatterbox23l_v3.wav` | **Les Fleurs** — Joie (`exaggeration=0.7`) | ChatterBox 23-Lang v3 | `2,32 s` | `-18,2 dB` / `-3,3 dB` |
