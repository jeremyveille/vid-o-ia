# Plan d'installation — Environnement Vidéo IA sur Google Antigravity

> **Source :** Tutoriel YouTube d'Alejavi Rivera — *« Google acaba de Cambiar los VÍDEOS GRATIS con Antigravity »* (`https://youtu.be/whXvNH1cXv4`, publié le 13/12/2026, durée 25 min 12 s).
> **Système cible :** Windows 11 Professionnel (Build 26300, 64 bits) — Intel Core i7-13700K (16 cœurs / 24 threads), 32 Go RAM, AMD Radeon RX 6700 XT + Intel UHD Graphics 770, 1 155 Go libres sur `C:\`.
> **Dossier de travail dédié :** `C:\Users\jerem\vidéo ia`

---

## 1. Résumé de l'audit système préalable

| Composant | État avant installation | Action prévue |
|---|---|---|
| **Google Antigravity** (IDE + CLI) | Déjà installé (`AppData\Local\Programs\Antigravity` + `antigravity-cli`) | Conserver et configurer skills + MCP |
| **Git** | Déjà installé (`2.45.1.windows.1`) | Conserver |
| **Node.js / npm / pnpm** | Déjà installés (`Node v22.12.0`, `npm 11.5.2`, `pnpm 10.4.1`) | Vérifier compatibilité `hyperframes` (`>=22.19.0` déclaré) et mettre à niveau si requis (ou installer Node portable compatible sans casser les autres projets) |
| **FFmpeg** | Déjà installé (`9.0.1-full_build` via WinGet) | Conserver |
| **Google Chrome** | Déjà installé (`C:\Program Files\Google\Chrome\Application\chrome.exe`) | Conserver (utilisé par HyperFrames et Flow MCP) |
| **Python 3.12.10** | Déjà installé (`AppData\Local\Programs\Python\Python312\python.exe`), mais masqué par l'alias `WindowsApps\python.exe` dans le PATH | Créer un environnement virtuel dédié `.venv` basé sur Python 3.12.10 |
| **yt-dlp** | Absent | Installer via WinGet (`yt-dlp.yt-dlp`) |
| **HyperFrames CLI** | Absent | Installer globalement (`hyperframes`) + tester le rendu MP4 |
| **Playwright (Python)** | Absent | Installer dans `.venv` + navigateur Chromium pour le skill `webapp-testing` |
| **rea-video (CLI Python)** | Absent | Installer depuis `https://github.com/JuneYaooo/rea-video` dans `.venv` |
| **7 dépôts de Skills Antigravity** | Absents | Installer globalement pour Antigravity + dans le projet `.agents/skills/` |
| **Flow MCP (`GTAI-1/flow-mcp`)** | Absent | Cloner dans `C:\Users\jerem\flow-mcp`, compiler (`npm install && npm run build`) et enregistrer dans `mcp_config.json` (après sauvegarde) |

---

## 2. Étapes d'installation détaillées

### Étape 1 — Outils CLI système
1. Installer **yt-dlp** via WinGet (`winget install -e --id yt-dlp.yt-dlp`).
2. Installer **HyperFrames** (`npm install -g hyperframes`) et vérifier la compatibilité avec Node.js v22.12.0 (installer un runtime Node.js >= 22.19 LTS si nécessaire).
3. Vérifier la disponibilité de **FFmpeg**, **ffprobe** et **Google Chrome**.

### Étape 2 — Environnement Python dédié (`.venv`)
1. Créer un environnement virtuel Python 3.12.10 dans `C:\Users\jerem\vidéo ia\.venv`.
2. Installer **Playwright** (`pip install playwright`) + installer Chromium (`playwright install chromium`) pour le skill `webapp-testing`.
3. Installer **rea-video** (`pip install git+https://github.com/JuneYaooo/rea-video.git`) pour la rétro-ingénierie vidéo (`VIDEO.md`).

### Étape 3 — Installation des 7 dépôts de Skills pour Antigravity
Installer via `npx skills add ... -a antigravity -y` (global + projet `.agents/skills/` pour garantir la découverte dans l'IDE et la CLI) :
1. **HyperFrames** : `heygen-com/hyperframes` (création et édition vidéo par code HTML/CSS/GSAP + Studio)
2. **Remotion** *(alternative mentionnée dans le tutoriel)* : `remotion-dev/skills`
3. **Three.js Skills** : `cloudai-x/threejs-skills` (animations 3D, caméras, lumières, shaders)
4. **Cinematic Skills** : `AustinZ21/cinematic-skills` (`shot-director` + `still-to-film`)
5. **Web App Testing** : `anthropics/skills` (`--skill webapp-testing`, vérification visuelle par Playwright)
6. **REA Video** : `JuneYaooo/rea-video` (rétro-ingénierie plan par plan au format `VIDEO.md`)
7. **Watch** : `bradautomates/claude-video` (`--skill watch`, visionnage vidéo, extraction d'images et transcription)

### Étape 4 — Installation et configuration de Flow MCP (Google Flow)
1. Cloner `https://github.com/GTAI-1/flow-mcp.git` dans `C:\Users\jerem\flow-mcp` (hors OneDrive, chemin sans espace ni accent selon la documentation officielle).
2. Exécuter `npm install` puis `npm run build`.
3. **Sauvegarder** `C:\Users\jerem\.gemini\config\mcp_config.json` et `C:\Users\jerem\.gemini\antigravity\mcp_config.json` avant modification.
4. Ajouter l'entrée MCP `flow` pointant vers `node C:\Users\jerem\flow-mcp\dist\index.js`.
5. Vérifier le démarrage du serveur MCP (`initialize` + `tools/list`).
6. *(Action manuelle unique requise côté utilisateur)* : lancer `.\start.ps1 -Mode FlowLogin` (ou `npm run login` dans `C:\Users\jerem\flow-mcp`) pour se connecter à son compte Google personnel dans Chrome.

### Étape 5 — Scripts reproductibles et documentation
Créer dans `C:\Users\jerem\vidéo ia` :
- `PLAN_INSTALLATION.md`
- `install.ps1`
- `configure.ps1`
- `test.ps1`
- `start.ps1`
- `INSTALLATION_LOG.md`
- `README.md` (guide complet en français incluant les 3 workflows du tutoriel + `/grill-me` + Nano Banana 3 + modèle de Master Prompt de rétro-ingénierie)

### Étape 6 — Tests de fonctionnement de bout en bout
1. Vérifier tous les binaires (`node`, `npm`, `ffmpeg`, `ffprobe`, `yt-dlp`, `hyperframes`, `rea-video`, `playwright`).
2. Vérifier tous les skills installés (`SKILL.md` valides).
3. Initialiser un projet HyperFrames de démonstration (`demo-hyperframes`), exécuter `hyperframes lint` et `hyperframes render` pour produire un vrai fichier `demo.mp4` validé par `ffprobe`.
4. Vérifier la réponse MCP stdio de `flow-mcp` (`initialize` + liste des outils exposés).
