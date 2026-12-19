# Journal d'installation — Environnement Vidéo IA (Google Antigravity)

Date : 2026-12-14  
Dossier de travail : `C:\Users\jerem\vidéo ia`  
Tutoriel de référence : https://youtu.be/whXvNH1cXv4 (*Google acaba de Cambiar los VÍDEOS GRATIS con Antigravity* — Alejavi Rivera)

---

## Journal chronologique

- **[18:06]** Analyse de la vidéo YouTube `whXvNH1cXv4` : récupération complète des métadonnées, de la description (14 liens officiels et GitHub) et de la transcription manuelle intégrale (`es-ES`, 304 segments, 25 min 12 s).
- **[18:08]** Audit matériel et logiciel du poste Windows 11 Pro :
  - CPU : Intel Core i7-13700K (16 cœurs / 24 threads)
  - RAM : 31,77 Go
  - GPU : AMD Radeon RX 6700 XT (pilote 32.0.21045.29003) + Intel UHD Graphics 770 (pilote 32.0.101.7088)
  - Disques : C: 1 155,44 Go libres, E: 507,48 Go libres
  - Outils présents : Git 2.45.1, Node.js v22.12.0, npm 11.5.2, pnpm 10.4.1, FFmpeg 9.0.1, Chrome, Python 3.11/3.12.10/3.13.5, Antigravity IDE + CLI.
  - Conflits/manques détectés : `yt-dlp` absent ; alias `WindowsApps\python.exe` masquant Python 3.12 ; `hyperframes@0.10.44` déclare `node >= 22.19.0`.
- **[18:10]** Analyse des 8 dépôts GitHub officiels du tutoriel (`heygen-com/hyperframes`, `remotion-dev/skills`, `cloudai-x/threejs-skills`, `AustinZ21/cinematic-skills`, `anthropics/skills`, `JuneYaooo/rea-video`, `bradautomates/claude-video`, `GTAI-1/flow-mcp`).
- **[18:12]** Création de `PLAN_INSTALLATION.md` et démarrage des installations.
- **[18:12]** Installation de `yt-dlp` 2026.12.12 via WinGet (avec dépendances `Deno` 2.9.9 et `yt-dlp.FFmpeg`).
- **[18:12]** Installation globale de `hyperframes` 0.9.107 via npm (`C:\Users\jerem\AppData\Roaming\npm\hyperframes.ps1`). Vérification réussie via `hyperframes doctor` (Node v22.12.0, FFmpeg 9.0.1, FFprobe, Chrome détectés).
- **[18:13]** Clonage et compilation de `GTAI-1/flow-mcp` (0.1.0) dans `C:\Users\jerem\flow-mcp` (`npm install` + `npm run build` -> `dist\index.js`).
- **[18:14]** Création de l'environnement virtuel Python 3.12.10 dans `C:\Users\jerem\vidéo ia\.venv` (contournement propre du conflit d'alias `WindowsApps\python.exe`), installation de `playwright` 1.66.0 + navigateur Chromium (`chromium-1259`) et de `rea-video` 0.1.0 (`videomd` 1.2.0, `opencv-python-headless`, `onnxruntime`).
- **[18:15]** Installation des skills Antigravity via `npx skills add ... -g -a antigravity -y` pour `heygen-com/hyperframes` (10 skills), `cloudai-x/threejs-skills` (13 skills), `anthropics/skills` (`webapp-testing`, 1 skill), `JuneYaooo/rea-video` (1 skill), `bradautomates/claude-video` (`watch`, 1 skill), `remotion-dev/skills` (14 skills).
- **[18:16]** Résolution automatique d'erreur sur `AustinZ21/cinematic-skills` : `npx skills` n'ayant pas reconnu le frontmatter, clonage direct du dépôt dans `vendor\cinematic-skills` (méthode officielle du README) et copie des 2 skills (`shot-director` et `still-to-film`) — total : **42 skills**.
- **[18:17]** Synchronisation des 42 skills vers `C:\Users\jerem\.agents\skills`, `C:\Users\jerem\.gemini\config\skills` (découverte globale Antigravity) et `C:\Users\jerem\vidéo ia\.agents\skills` (découverte projet).
- **[18:17]** Sauvegarde (`*.bak-20261214-181744`) et mise à jour de `C:\Users\jerem\.gemini\config\mcp_config.json` et `C:\Users\jerem\.gemini\antigravity\mcp_config.json` avec le serveur MCP `flow`.
- **[18:19]** Création des scripts reproductibles (`install.ps1`, `configure.ps1`, `test.ps1`, `start.ps1`) et de `README.md`. Vérification d'idempotence réussie sur `install.ps1` et `configure.ps1`.
- **[18:21]** Exécution de la suite complète `test.ps1 -RunRenderTest` : **26/26 tests réussis** (dont handshake MCP `flow-mcp` avec **23 outils exposés**, lancement Playwright Chromium headless, rendu MP4 réel HyperFrames 1920x1080 30 fps en 7,95 s vers `demo-hyperframes\demo-output.mp4`, et analyse réussie de ce MP4 par `rea-video probe`).
