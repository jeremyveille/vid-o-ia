# Environnement Vidéo IA sur Google Antigravity

Reproduction complète et automatisée du tutoriel d'Alejavi Rivera :
**« Google acaba de Cambiar los VÍDEOS GRATIS con Antigravity »** (`https://youtu.be/whXvNH1cXv4`).

Cet environnement transforme **Google Antigravity** en studio complet de création, d'édition et de rétro-ingénierie vidéo piloté en langage naturel, sans API payante obligatoire.

---

## Architecture installée

| Couche | Outils / Composants | Rôle |
|---|---|---|
| **Orchestrateur IA** | Google Antigravity (IDE + CLI), `/grill-me`, Nano Banana 3 | Pilotage autonome, interviews de marque, génération d'images cohérentes |
| **Moteur vidéo par code** | **HyperFrames** (CLI + Studio), **FFmpeg** / **FFprobe**, **Chrome**, **Node.js** | Création, prévisualisation sur timeline et rendu MP4 déterministe |
| **Alternative React** | **Remotion Agent Skills** (`remotion-dev/skills`) | Alternative React/TypeScript à HyperFrames |
| **Skills de qualité visuelle** | **Three.js Skills** (13 skills), **Cinematic Skills** (`shot-director`, `still-to-film`), **Webapp Testing** (Playwright + Chromium) | Animations 3D, direction de caméra cinématographique, QA visuelle automatisée |
| **Rétro-ingénierie virale** | **yt-dlp** (+ Deno), **Watch** (`bradautomates/claude-video`), **REA Video** (`JuneYaooo/rea-video` + CLI Python) | Téléchargement, extraction d'images/transcriptions et décomposition plan par plan (`VIDEO.md`) |
| **Génération IA vidéo/image** | **Flow MCP** (`C:\Users\jerem\flow-mcp`, connecté à `mcp_config.json`) | Pilotage de Google Flow (Nano Banana 3, Veo 3.1 / Omni 1.2) avec les 50 crédits gratuits/jour |

---

## Démarrage rapide

### 1. Vérifier tout l'environnement
```powershell
.\test.ps1
# Pour inclure un rendu MP4 complet avec HyperFrames :
.\test.ps1 -RunRenderTest
```

### 2. Lancer HyperFrames Studio (timeline interactive locale)
```powershell
.\start.ps1 -Mode Studio
# Ou sur un projet spécifique :
.\start.ps1 -Mode Studio -ProjectDir ".\mon-projet-video"
```

### 3. Connecter Google Flow (action manuelle unique requise)
Pour utiliser le serveur MCP **Flow** depuis Antigravity (génération d'images gratuites avec Nano Banana 3 et clips vidéo IA avec vos 50 crédits gratuits/jour sur Google Flow) :

1. Lancez la fenêtre Chrome dédiée de connexion :
   ```powershell
   .\start.ps1 -Mode FlowLogin
   ```
2. Connectez-vous manuellement à votre compte Google dans cette fenêtre Chrome, ouvrez ou créez un projet dans Google Flow, puis laissez la fenêtre ouverte (le profil Chrome est isolé dans `~\.flow-mcp\chrome-profile`).
3. **Redémarrez Google Antigravity** (IDE ou CLI) afin qu'il charge la nouvelle entrée `flow` de `mcp_config.json`.
4. Dans une nouvelle conversation Antigravity, testez avec :
   > *« Vérifie ma session Google Flow et indique-moi mon solde de crédits. »*

Vous pouvez aussi utiliser l'interface web locale **Flow Studio** (sans agent) :
```powershell
.\start.ps1 -Mode FlowStudio
# Ouvrir http://127.0.0.1:8787
```

---

## Les 4 workflows du tutoriel dans Antigravity

### Workflow 1 — Motion Graphics & Cinématique (HyperFrames + Three.js + Cinematic + Webapp Testing)
Ouvrez ce dossier (`C:\Users\jerem\vidéo ia`) ou un nouveau sous-dossier dans Antigravity et demandez par exemple :
> *« Crée une vidéo cinématique de 30 secondes au format 16:9 avec HyperFrames et Three.js illustrant l'évolution technologique de l'humanité, du feu jusqu'à l'IA. Utilise `shot-director` pour la mise en scène, vérifie le rendu visuel avec `webapp-testing` / `hyperframes check`, puis exporte en MP4. »*

Une fois le rendu terminé, éditez les titres, sous-titres, pistes audio ou découpes dans la timeline sans dépenser de tokens :
```powershell
.\start.ps1 -Mode Studio -ProjectDir ".\chemin-du-projet"
```

### Workflow 2 — Définir sa charte visuelle avec `/grill-me`
Dans une nouvelle conversation Antigravity, tapez `/grill-me` suivi de :
> *« Pose-moi toutes les questions nécessaires pour définir un système complet de design et de montage vidéo pour ma marque (format, rythme, palette, typographie, style d'animation). »*

### Workflow 3 — Rétro-ingénierie d'un style viral (`yt-dlp` + `watch` + `rea-video`)
Créez un dossier dédié par style (pour ne pas mélanger les styles), puis donnez à Antigravity les URLs de 1 à 3 vidéos de référence :
> *« Agis comme un directeur créatif. Télécharge ces vidéos avec `yt-dlp`, analyse-les avec `watch` et `rea-video` (éclairage, caméra, animations, rythme de montage, son, technique), extrais 20 à 30 captures clés dans `references/`, puis crée un nouveau skill dédié dans `.agents/skills/mon-style/SKILL.md` pour reproduire ce style avec Three.js et HyperFrames. »*

### Workflow 4 — Images cohérentes (Nano Banana 3) & Clips IA (Google Flow MCP)
- **Dans Antigravity directement :** demandez de générer un produit / personnage sous plusieurs angles cohérents et sur fond transparent (Nano Banana 3 intégré), puis de l'animer dans HyperFrames (`still-to-film`).
- **Via Google Flow MCP :** une fois connecté via `.\start.ps1 -Mode FlowLogin`, demandez à Antigravity de créer des personnages, des images clés gratuites et des séquences vidéo IA (ex. 360p pour économiser les 50 crédits quotidiens gratuits), puis d'assembler le film final.

---

## Maintenance et scripts inclus

| Fichier | Usage |
|---|---|
| `PLAN_INSTALLATION.md` | Plan détaillé et audit matériel/logiciel initial |
| `install.ps1` | Installation idempotente (`.\install.ps1 -Update` pour mettre à jour) |
| `configure.ps1` | Synchronisation des 42 skills et enregistrement sécurisé du MCP `flow` (avec sauvegardes `.bak`) |
| `test.ps1` | Validation complète des binaires, `.venv`, Playwright, skills, MCP et rendu MP4 (`-RunRenderTest`) |
| `start.ps1` | Lancement rapide : `Studio`, `FlowLogin`, `FlowStudio`, `Shell` |
| `INSTALLATION_LOG.md` | Journal horodaté de toutes les opérations effectuées |

---

## Sécurité et confidentialité

- **Aucune clé API ni mot de passe** n'est stocké dans ce projet.
- Les fichiers `mcp_config.json` originaux ont été sauvegardés avec le suffixe `.bak-<date>` avant toute modification.
- `flow-mcp` n'enregistre jamais vos identifiants Google : il réutilise uniquement la session Chrome locale dans `~\.flow-mcp\chrome-profile`.
- Les outils de rendu (HyperFrames, FFmpeg, Playwright, rea-video) fonctionnent **100 % en local**.
