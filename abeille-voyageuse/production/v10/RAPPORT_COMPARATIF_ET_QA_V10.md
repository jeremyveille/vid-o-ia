# RAPPORT COMPARATIF, GRILLE /100 & QA — *L'Abeille Voyageuse* V10

> **Date :** `2026-12-30`  
> **QA automatisée (`qa_and_compare_v10.py`) :** **`OVERALL: PASS` (4/4 exports `1920×1080 @ 30/1 FPS` CFR, `yuv420p`, `h264`, `blk=0`, `fl=0`, `frz<=1`)**  
> **Protection des acquis :** Tous les masters `V1–V9` sont **100 % préservés intacts**. Aucun push/merge Git effectué, aucune dépense cloud engagée.  
> **Voix françaises :** **100 % accent parisien natif** (`TTS-Audio-Suite`, `Qwen3-TTS 1.7B VoiceDesign`, `language: "French"`).

---

## 1. Livrables V10 Vérifiés (`abeille-voyageuse/production/`)

| Fichier | Résolution / FPS | Durée / Images | Poids | Audio | QA |
|---|---|---:|---:|---|---|
| `masters/Pilote_Coquelicots_V10_Cinema_1080p30.mp4` | `1920×1080` @ `30/1` | `24,60 s` (`736 f`) | `39,25 Mo` | AAC `48 kHz` stéréo `fra` (`-16,0 LUFS` cible) | **PASS** |
| `masters/Pilote_Coquelicots_V10_Silent_1080p30.mp4` | `1920×1080` @ `30/1` | `24,63 s` (`739 f`) | `38,52 Mo` | `0` flux (validation émotionnelle `0 dB`) | **PASS** |
| `masters/Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4` | `1920×1080` @ `30/1` | `24,60 s` (`738 f`) | `35,93 Mo` | AAC `48 kHz` stéréo `fra` (`-16,0 LUFS` cible) | **PASS** |
| `masters/Pilote_Fleur_Fatiguee_V10_Silent_1080p30.mp4` | `1920×1080` @ `30/1` | `24,60 s` (`738 f`) | `35,16 Mo` | `0` flux (validation émotionnelle `0 dB`) | **PASS** |
| `v10/comparisons/Comparatif_Coquelicots_V9_vs_V10_1080p30.mp4` | `1920×1080` @ `30/1` | `24,60 s` | — | Côte à côte V9 ComfyUI / V10 Cinéma | **Prêt** |
| `v10/comparisons/Comparatif_Fleur_Fatiguee_V9_vs_V10_1080p30.mp4` | `1920×1080` @ `30/1` | `24,60 s` | — | Côte à côte V9 ComfyUI / V10 Cinéma | **Prêt** |

**Extraits de validation préalables (`v10/extracts/`) :**
- `Extrait_A_Vol_Comparatif_V10.mp4` & `Extrait_A_strip.jpg` (`LTX-2 1,0×` natif retenu pour vol/virage dynamique)
- `Extrait_B_Atterrissage_Pollen_V10.mp4` & `Extrait_B_strip.jpg` (`LTX-2 1,0×` natif retenu pour atterrissage/récolte sans ralenti `1,58×`)
- `Extrait_C_Renaissance_Fleur_V10.mp4` & `Extrait_C_strip.jpg` (V10 botanique or chaud retenu — zéro néon vert, zéro tête/tige coupée)

---

## 2. Grille d'Évaluation Argumentée `/100` (Estimation interne — ne remplace pas la validation humaine!)

### A. *Les Coquelicots* V10 (`Pilote_Coquelicots_V10_Cinema_1080p30.mp4`) — **92 / 100**
| Critère | Barème | Note | Preuve observable |
|---|---:|---:|---|
| **Fidélité à Lili** | /20 | **19** | Yeux bruns brillants originaux **intacts** sur les 7 plans (sur-zoom/plissement de `ltx2_poppy_react` V9 supprimé sur `P2`, visage verrouillé sur `P6`/`P7`, zéro cheveu/oreille humaine). |
| **Naturel corporel** | /20 | **18** | **Vitesse native `1,0×`** sur `P3/P4/P5` (suppression du ralenti mou `1,58×`) : vrai pivot `3/4 → profil`, pattes tendues, crouch/touchdown et récolte macro. |
| **Fluidité & continuité** | /15 | **14** | `736 f`, `blk=0`, `fl=0`, `frz=1`, raccords d'échelle cohérents (`P1` large → `P2` CU → `P3` suivi → `P4` touchdown → `P5` macro → `P6` CU → `P7` large arc-en-ciel). |
| **Réalisation cinématographique** | /15 | **14** | 7 plans complémentaires variés, respiration *Ma* avant `« Oh ! »`, contre-éclairage doré, poésie de l'arc-en-ciel final conservée. |
| **Expression émotionnelle** | /10 | **9** | Découverte parfum, surprise, joie de récolter et émerveillement pleinement lisibles en version **Silent**. |
| **Interactions décor** | /10 | **9** | Flexion réelle du coquelicot sous le poids (`P4`/`P5`), rebond élastique + pétales soufflés au décollage (`P7`). |
| **Audio & lip-sync** | /5 | **4,5** | Voix françaises **accent parisien natif** (`48 kHz`), lip-sync spectral `P2/P6`, mixage spatialisé (`-16 LUFS` cible). |
| **Qualité technique** | /5 | **4,5** | `1920×1080@30` CFR `bt709 yuv420p`, `0` erreur de décodage. *(`P3/P4/P5` upscalés depuis `768×448` LTX-2 : netteté légèrement plus douce que les plans `1080p` natifs).* |

### B. *La Fleur Fatiguée* V10 (`Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4`) — **91 / 100**
| Critère | Barème | Note | Preuve observable |
|---|---:|---:|---|
| **Fidélité à Lili** | /20 | **19** | Identité canonique parfaite sur les 7 plans, grands yeux originaux sur `F2/F5/F6/F7`, **zéro clipping de la tête** dans la clochette rose. |
| **Naturel corporel** | /20 | **17,5** | `F4` **`LTX-2 1,0×` natif** (vrai geste de réconfort des deux pattes, ralenti `2,02×` éliminé), respiration et balancements doux sur `F1/F2/F5/F6/F7`. |
| **Fluidité & continuité** | /15 | **13,5** | `738 f`, `blk=0`, `fl=0`, `frz=1` ; fin des doubles sauts de position/éclairage V9 entre `listen`, `S05` et `awaken`. |
| **Réalisation cinématographique** | /15 | **14** | Ajout du **gros plan d'inquiétude `F2`** manquant en V9 ComfyUI, alternance fluide champ/contrechamp riverain. |
| **Expression émotionnelle** | /10 | **9,5** | Compassion profonde sur `F2`, tendresse sur `F4`, fierté lumineuse et clin d'œil heureux sur `F7` (lisibles à `0 dB`). |
| **Interactions décor** | /10 | **8,5** | **Zéro pollen vert fluo**, flux **or chaud** (`F5/F6`), redressement progressif de la tige et reprise de volume **sans clipping bord haut**. |
| **Audio & lip-sync** | /5 | **4,5** | 4 voix originales **français accent parisien natif**, ruisseau + brise + carillons doux, lip-sync spectral `F5`. |
| **Qualité technique** | /5 | **4,5** | `1920×1080@30` CFR `bt709 yuv420p`, `0` erreur. |

---

## 3. Défauts Restant à Surveiller / Pistes Avant Généralisation aux 21 Scènes

1. **Différence de piqué (`768×448` LTX-2 vs `1080p` natif Rig)** : légère douceur visible sur `P3/P4/P5` et `F4` en plein écran. Solution possible sur la suite : passe d'upscale **`ltx-2-spatial-upscaler-x2-1.0.safetensors`** déjà présente sur disque (ou génération `960×544` si la RAM libre dépasse `30 Go`).
2. **Origine exacte du pollen sur `P5` (`ltx2_poppy_forage`)** : les gestes sont vivants et crédibles, mais la transition d'un très court plan macro étamines (`insert`) avant la prise de pollen renforcerait encore le lien physique fleur → panier.
3. **Transition `F5 → F6`** : la fleur se réveille progressivement et proprement sans pop ni néon vert ; un second passage sur une maillage multi-pétales dédié permettrait un déploiement encore plus sculptural si souhaité.
4. **Validation humaine finale** : le visionnage en temps réel avec le son reste indispensable pour confirmer le ressenti émotionnel, le rythme et les voix parisiennes avant de déployer la méthode hybride V10 sur les 19 autres scènes du long-métrage.
