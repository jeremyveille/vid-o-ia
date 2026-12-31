# RAPPORT D'AUDIT V9 & STORYBOARDS V10 — *L'Abeille Voyageuse*

> **Date :** `2026-12-30`  
> **Matériel réel vérifié :** Windows 11, Intel Core i7-13700K, `47,77 Go` RAM physique, **AMD Radeon RX 6700 XT** (**`12,0 Go` VRAM dédiée GDDR6**, mémoire GPU partagée jamais assimilée à de la VRAM rapide), **ComfyUI `v0.50.0`** (`PyTorch 2.12.0+rocm7.14.0`, `http://127.0.0.1:8188`).  
> **Règle absolue d'identité :** `lili_pollen.png`, `lili_fly.png`, `lili_lantern.png` — petite abeille chibi jaune/noire, grands yeux bruns brillants originaux, zéro cheveu/oreille humaine.  
> **Règle vocale verrouillée :** **français natif à accent parisien** (`Qwen3-TTS 1.7B VoiceDesign`, `language: "French"`).

---

## 1. Inventaire & Audit Image par Image des 6 Rendus V9

| Fichier | Résolution / FPS | Durée / Frames | Flux Audio | Verdict Artistique (hors fluidité technique) |
|---|---|---|---|---|
| `Pilote_Coquelicots_V9_Audio_1080p30.mp4` | `1920×1080` @ `30/1` | `26,80 s` (`804 f`) | AAC `48 kHz` stéréo | Propre techniquement et très fidèle aux yeux, mais **jeu corporel trop rigide** (silhouettes proches d'un rig découpé sur `S04–S09`). |
| `Pilote_Coquelicots_V9_Silent_1080p30.mp4` | `1920×1080` @ `30/1` | `26,80 s` (`804 f`) | `0` (muet) | Intentions lisibles à `0 dB`, mais l'atterrissage (`S06`) manque de véritable déformation corporelle organique. |
| `Pilote_Coquelicots_V9_ComfyUI_1080p30.mp4` | `1920×1080` @ `30/1` | `26,80 s` (`804 f`) | AAC `48 kHz` stéréo | **Meilleur mouvement**, MAIS **défauts critiques sur `8–19 s`** détaillés ci-dessous. |
| `Pilote_Fleur_Fatiguee_V9_Audio_1080p30.mp4` | `1920×1080` @ `30/1` | `24,20 s` (`726 f`) | AAC `48 kHz` stéréo | Découpage net (contrechamp d'écoute réussi !), mais l'aura dorée de `S06` reste un fondu hybride visible et Lili bouge peu. |
| `Pilote_Fleur_Fatiguee_V9_Silent_1080p30.mp4` | `1920×1080` @ `30/1` | `24,20 s` (`726 f`) | `0` (muet) | Tendresse perceptible, mais gestes de réconfort absents (pas de contact avec la fleur). |
| `Pilote_Fleur_Fatiguee_V9_ComfyUI_1080p30.mp4` | `1920×1080` @ `30/1` | `24,20 s` (`726 f`) | AAC `48 kHz` stéréo | Approche très émouvante, MAIS **défauts critiques sur `10–20 s`** détaillés ci-dessous. |

### Défauts critiques observés sur **Coquelicots V9 ComfyUI (`8–19 s`)** (`audit/poppy_v9_comfy_8_19s.jpg`)
1. **`8–10,4 s` (`ltx2_poppy_react`) — Dérive des yeux & sur-zoom** : en fin de clip, les grands yeux ronds originaux de Lili rétrécissent et se plissent excessivement lors du *dolly-in* trop serré.
2. **`10,4–15,0 s` (`ltx2_poppy_land`) — Ralenti artificiel `1,58×` (`2,92 s → 4,60 s`)** : le `setpts` ralentit la gravité et la vitesse des ailes, rendant la chute molle et créant des répétitions d'images perceptibles.
3. **`15,0–19,6 s` (`ltx2_poppy_forage`) — Ralenti `1,58×` + raccord d'échelle brutal + pollen soudain** : saut d'échelle violent entre fin d'atterrissage et macro, et éclat de pollen jaune qui « pop » d'un coup dans sa patte au lieu de provenir lisiblement des étamines.

### Défauts critiques observés sur **Fleur Fatiguée V9 ComfyUI (`10–20 s`)** (`audit/flower_v9_comfy_10_20s.jpg`)
1. **`10,0–15,7 s` (`ltx2_tired_listen` → `S05` rig)** : **double saut de raccord** (position, éclairage, échelle) entre le clip IA `listen`, le rig déterministe `S05`, puis le clip IA `awaken`.
2. **`15,7–19,0 s` (`ltx2_tired_awaken`) — Pollen vert fluo + tête dans la fleur + tige coupée en haut** : le nuage vire au vert-jaune néon (hors charte dorée), Lili traverse brièvement la clochette rose à `~17 s`, et la fleur épanouie monte trop haut jusqu'à être coupée par le bord supérieur !
3. **Ralenti destructeur `2,02×` (`2,92 s → 5,90 s`)** : crée une sensation saccadée et molle indigne d'un film d'animation.
4. **Absence de gros plan d'inquiétude** : manque le moment silencieux *Ma* sur les grands yeux compatissants de Lili avant qu'elle ne parle.

---

## 2. Règles Techniques V10 (Zéro Ralenti Artificiel, 100 % Fidélité Canonique)

1. **Vitesse native LTX-2 (`1,0×` strict — zéro `setpts > 1,12×` !)** : un clip de `2,92 s` (`73 f @ 25 fps`) occupe au maximum **`2,92–3,20 s`**. Fini la mollesse !
2. **Cadence d'animation traditionnelle maîtrisée** : poses clés & breakdowns pensés sur **2s (`15 fps`) / 1s (`30 fps` actions rapides)** avec export final **`30/1 FPS` CFR**.
3. **Choix hybride par plan** :
   - **LTX-2 `1,0×`** uniquement là où le mouvement organique brille (`vol courbe`, `atterrissage avec poids`, `butinage macro`, `approche et réconfort`), **systématiquement inspecté et rogné avant toute dérive d'yeux**.
   - **Moteur multiplan 2,5D + `LiliCinemaRigV8` pixel-locked** pour : *gros plans émotionnels & lip-sync FR parisien*, *découverte du parfum*, *inquiétude*, *don du pollen doré (sans néon vert !)* et *renaissance progressive botanique (tige, volume des pétales, ouverture, retour des couleurs, zéro clipping bord haut !)*.
4. **Remontage exact des 2 pilotes en 7 plans complémentaires** (conformes aux sections 6 et 7 du cahier des charges V10).

---

## 3. Storyboards V10 — 7 Plans Complémentaires par Scène

### A. *Les Coquelicots* V10 (`Pilote_Coquelicots_V10_Cinema_1080p30.mp4` — `24,60 s`, `738 f`)
| # | Intervalle | Plan & Mouvement Caméra | Source / Moteur retenu | Intention & Jeu de Lili | Audio / Raccord |
|---|---|---|---|---|---|
| **P1** | `0,00–3,30 s` | Grand plan d'établissement grue → panoramique multiplan | Multiplan V10 (`ghibli_bg_02` collines/rivière) | Arc en S dynamique → **vol plané** miyazakien, swallows & brise | Brise + ailes pan G→D |
| **P2** | `3,30–6,10 s` | Gros plan découverte du parfum (85 mm bokeh) | Rig V10 pixel-locked (yeux originaux **intacts**) | Silence *Ma* → regard + antennes → inhalation parfum → **`« Oh ! »`** | **`lili_oh_gasp_qwen3_48k.wav`** à `4,65 s` |
| **P3** | `6,10–9,02 s` | Vol immersif entre les coquelicots (tracking 3/4→profil) | **LTX-2 `1,0×` (`ltx2_poppy_fly.mp4`, `2,92 s` natif !)** | Vrai vol en profondeur, parallaxe rouge, antennes au vent | Ailes rapides + vent |
| **P4** | `9,02–11,94 s` | Atterrissage progressif sur pétale (match-on-action) | **LTX-2 `1,0×` (`ltx2_poppy_land.mp4`, `2,92 s` natif !)** | Pattes tendues, freinage, touchdown, crouch & flexion pétale réelle | Contact pétale à `10,7 s` |
| **P5** | `11,94–14,86 s` | Récolte du pollen (gestes lisibles, macro) | **LTX-2 `1,0×` (`ltx2_poppy_forage.mp4`, `2,92 s` natif !)** | Main puise **pollen doré depuis le cœur** → panier tressé continu | Froissement + carillon fin |
| **P6** | `14,86–20,20 s` | Gros plan émotionnel Lili émerveillée (85 mm bokeh) | Rig V10 pixel-locked + lip-sync FR parisien | Inhalation pré-parole, clignements irréguliers, tenue souriante `0,9 s` | **`02_lili_coquelicots_emerveillement_qwen3_vd.wav`** (`15,40 s`) |
| **P7** | `20,20–24,60 s` | Décollage & départ cinématographique arc-en-ciel | Multiplan V10 *rebound* + **crouch → clap → arc S** (zéro déformation visage!) | Flexion/rebond élastique du coquelicot, pétales rouges soufflés, respiration finale | Clap d'envol + sweep D |

*(Note sur P7 : sur `ltx2_poppy_takeoff`, la déformation de la tête lointaine lors de la montée nous a conduits à privilégier un décollage **hybride propre à visage verrouillé** — ou un re-test LTX-2 dans les extraits de validation A/B/C !)*

### B. *La Fleur Fatiguée près de l'eau* V10 (`Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4` — `24,60 s`, `738 f`)
| # | Intervalle | Plan & Mouvement Caméra | Source / Moteur retenu | Intention & Jeu de Lili | Audio / Raccord |
|---|---|---|---|---|---|
| **F1** | `0,00–3,60 s` | Découverte au bord de l'eau (travelling doux) | Multiplan V10 riverain (roseaux FG + reflets eau) | Arrivée douce, ralentissement vers la clochette rose fanée | **`tts_s13_narratrice_1.wav`** (`0,35 s`) + ruisseau |
| **F2** | `3,60–6,40 s` | **Gros plan sur l'inquiétude de Lili** (85 mm bokeh) | Rig V10 pixel-locked (**grands yeux originaux intacts**) | `soft_concern`, antennes tombantes, clignement lent, hochement doux | Fin narratrice + silence *Ma* |
| **F3** | `6,40–9,60 s` | Observation de la fleur affaiblie (CU) | Multiplan V10 `tired_cu` + respiration tige souple | La fleur soupire faiblement au vent au-dessus de l'eau | **`tts_s13_fleur_fatiguee.wav`** (`6,50 s`) |
| **F4** | `9,60–12,52 s` | **Approche et geste de réconfort** | **LTX-2 `1,0×` (`ltx2_tired_approach.mp4`, `2,92 s` natif !)** | Lili plane, ralentit et **tend les pattes pour réconforter la fleur** | Fin voix fleur + ailes douces |
| **F5** | `12,52–17,10 s` | **Don du pollen** (plan moyen rapproché) | Rig V10 pixel-locked + lip-sync FR + arc doré chaud | Inhalation, regard doux, panier incliné versant **or chaud** (zéro néon vert !) | **`tts_s13_lili_aide.wav`** (`12,70 s`) |
| **F6** | `17,10–20,30 s` | **Renaissance progressive de la fleur** (sans pop ni clipping!) | **Animation botanique V10 (`stem_lift` + `petal_inflate` + `color_bloom`)** | Redressement de la tige, reprise de volume des pétales, ouverture & retour des couleurs | Carillon doux + brise |
| **F7** | `20,30–24,60 s` | Réaction heureuse & conclusion poétique | Multiplan V10 riverain pull-back doux + reflets | Lili sourit *vers le haut* face à la fleur radieuse, pause contemplative | **`tts_s13_fleur_merci.wav`** (`20,55 s`) + eau |
