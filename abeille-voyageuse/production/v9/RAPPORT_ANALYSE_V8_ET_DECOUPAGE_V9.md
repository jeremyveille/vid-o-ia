# RAPPORT D'ANALYSE V8 & NOUVEAU DÉCOUPAGE CINÉMATOGRAPHIQUE V9 — *L'Abeille Voyageuse*

> **Projet :** `abeille-voyageuse/`  
> **Film de référence (préservé intact) :** `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30_Partage.mp4` (`567,53 s`, `17 026` images, 21 chapitres, `1920×1080` @ `30/1 FPS` CFR, `-16,0 LUFS`)  
> **Objectif V9 :** Passer d'une esthétique illustrée « techniquement valide » à un **véritable film d'animation 2D cinématographique** inspiré par les principes de mouvement, de poids, de mise en scène et de silence du *Château ambulant* de Hayao Miyazaki (sans jamais copier aucun personnage, plan, décor ou musique).

---

## 1. Diagnostic critique de la V8 (Images réelles inspectées)

La V8 réussit tous ses tests numériques (`hat_max_diff = 0`, `max_jerk <= 0.92`, `lag = 0 f`, `decode_ok = True`), mais **l'impression visuelle reste trop rigide et statique** sur plusieurs séquences clés.

### A. Focus prioritaire 1 — Scène des Coquelicots (`1 min 52` à `1 min 56`, `sc_05` → `sc_06`)
- **Constat image par image (`v8_1m52_to_1m56_detail.jpg`) :**
  1. **Coupe sèche brutale** à `~1 min 53,5` : Lili passe sans transition cinématographique d'un gros plan bokeh flou à un plan large fixe (`ghibli_bg_08.png`) où elle apparaît minuscule en haut à gauche.
  2. **Glissement diagonal rigide** : elle descend en ligne quasi droite vers le coquelicot en conservant presque exactement la même silhouette PNG tournée/réduite.
  3. **Absence de freinage aérien, de crouch d'impact et de downwash** : ses pattes ne s'allongent pas franchement avant contact, les ailes ne passent pas en battement de freinage ample (*brake flare*), et la fleur ne réagit pas au souffle avant le contact.
  4. **Plan large 100 % figé pendant ~10 s (`B06–B08`)** : caméra immobile, aucun changement d'échelle ni de point de vue POV, aucune dynamique de profondeur avant/arrière-plan.

### B. Focus prioritaire 2 — La Fleur Fatiguée près de l'eau (`4 min 56`, `sc_13`)
- **Constat image par image (`v8_sc13_overview.jpg`, `v8_4m53_to_4m59_detail.jpg`) :**
  1. **Plan unique figé pendant ~22 secondes** (`lx = 1140.0`, `ly = 490.0 ± 8 px`) : aucune coupe, aucun gros plan sur la fleur fanée, aucun **contrechamp d'écoute** sur Lili pendant que la fleur parle (*« Je suis si fatiguée... »*).
  2. **Silhouette gelée** : Lili oscille légèrement verticalement dans une seule pose `three_quarter_l`, sans véritable geste d'empathie ni changement d'attitude corporelle.
  3. **Transition abrupte de la fleur** : la fleur fanée passe à la fleur éveillée via un simple fondu localisé accompagné d'une ligne de points droite artificielle depuis le panier.
  4. **Eau et roseaux peu vivants** : la rivière manque de reflets miroirs fluides et les grands roseaux gauches ne cadrent pas l'action avec une véritable parallaxe multiplan.

### C. Défauts systémiques relevés sur l'ensemble des 21 scènes V8
- **Permanence des plans larges fixes** avec léger *pan/zoom* homogène au lieu de véritables mouvements multiplan 2,5D et de raccords d'échelles (Wide → POV → Tracking → Reaction CU → Macro → Pull-Back).
- **Battement d'ailes monocorde** (une seule sinusoïde modulée) au lieu de véritables régimes aérodynamiques (*fast*, *glide* plané miyazakien, *brake flare*, *clap* d'envol, *rest* posé avec tressaillements).
- **Jeu d'écoute sous-exploité** : Lili attend passivement pendant les répliques des autres personnages sans anticipation respiratoire ni réaction faciale/antennes avant de répondre.
- **Absence de déformation de transition (*smear/anticipation*)** lors des changements d'orientation (`profile ↔ 3/4 ↔ landing_prep`).

---

## 2. Architecture Hybride V9 (ComfyUI + Moteur 2D Cinéma Déterministe)

| Couche | Outil / Fichier | Rôle dans V9 |
|---|---|---|
| **Moteur Multiplan 2,5D & Physique** | `production/v9/engine/world_v9.py` | Caméra depth-sliced (`far/mid/hero/fg`), **plongée POV cinétique** entre coquelicots peints, occultation réelle avant/arrière, flexion élastique pétale **`~22 px`**, **souffle d'ailes (*downwash*)**, reflets rivière animés, **réveil organique** de la tige (onde dorée + redressement élastique sans pop) |
| **Moteur d'Animation & Acting 12 Principes** | `production/v9/engine/animator_v9.py` | `WingDriverV9` (7 modes : `fast`, `flutter`, `glide`, `brake`, `clap`, `gentle`, `rest`), `SecondaryChainV9` (ressorts amortis indépendants chapeau/fleur/sac/antennes/panier), `pose_switch_smear`, `pre_speech_inhale`, regard directionnel borné `<= 3,5 px` |
| **Rig Canonique Verrouillé (Read-Only)** | `production/v8/rig/lili_rig_v8.py` | Identité abeille chibi canonique 100 % préservée (`hat_max_diff = 0`, yeux originaux intacts, zéro cheveu/oreille humaine, panier continu sur `forage_reach`) |
| **Animation IA Locale I2V/FL2VA (Complément Héros)** | ComfyUI Desktop (`http://127.0.0.1:8188`) — **`video_pika_h3_flex_fl2va`** | Workflows locaux gratuits 6 étapes (`wf_poppy_land`, `wf_poppy_react`, `wf_poppy_forage`, `wf_poppy_takeoff`, `wf_poppy_fly`, `wf_tired_approach`, `wf_tired_awaken`) à partir de **14 keyframes canoniques Start/End** (`production/v9/comfy/keyframes/`) — *file d'attente ComfyUI respectée : job `ef99738f` non annulé à la demande utilisateur ; notre test `14e498d5` est en position 2.* |
| **Matériel & VRAM (AMD Radeon RX 6700 XT)** | `12 Go` VRAM dédiée GDDR6 / `47,77 Go` RAM | Mémoire GPU partagée jamais comptée comme VRAM rapide. Rendu CPU parallèle plafonné à `5` workers (`FFV1` sans perte -> `H.264 CRF 16 bt709`). Zéro service cloud payant. |

---

## 3. Nouveau Découpage Technique — Pilotes Prioritaires V9

### Pilote 1 — *Les Coquelicots* V9 (`26,80 s`, `804` images, `10` plans)
| Plan | Intervalle | Cadrage & Mouvement de caméra | Animation / Jeu de Lili & Physique | Son / Raccord |
|---|---|---|---|---|
| **S01** | `0,00–3,20 s` | Plan général grue → panoramique multiplan (collines/rivière) | Arc en S rapide → **vol plané (*glide*)** miyazakien, virement `profile_r → 3/4R`, regard vers la prairie rouge | Brise + ailes en pan gauche→droite |
| **S02** | `3,20–5,30 s` | **Plan subjectif (POV) plongeant** entre les coquelicots peints | Vitesse perspective exponentielle, roulis de virage doux, pétales/pollen filant devant l'objectif | Souffle d'air + froissements pétales G/D |
| **S03** | `5,30–7,50 s` | Travelling latéral moyen + **occultation végétale Z** | Slalom derrière/devant les coquelicots, **freinage aérien (*brake flare*)** + vortex pollen | Ailes de freinage + vent |
| **S04** | `7,50–10,00 s` | Gros plan réaction 85 mm bokeh | **Silence contemplatif (`7,50–9,00 s`)**, déclenchement décalé regard→antennes→tête→corps, inhalation pré-son, **`« Oh ! »`** | Musique basse, **`lili_oh_gasp_qwen3_48k.wav`** à `9,10 s` |
| **S05** | `10,00–12,20 s` | **Contre-plongée** d'approche | `landing_prep`, pattes tendues vers le pétale, ailes en *brake*, **frémissement downwash** sous Lili | Ailes graves ralenties |
| **S06** | `12,20–14,30 s` | Gros plan *match-on-action* atterrissage | Contact à `12,42 s` → **crouch squash `0,84`** → **flexion pétale ~22 px** → burst pollen/pétales → rebond joyeux | Bruitage contact pétale à `12,40 s` |
| **S07** | `14,30–16,60 s` | **Très gros plan macro** | Test ludique de souplesse du pétale, regard curieux vers les étamines dorées | Léger froissement |
| **S08** | `16,60–19,60 s` | Gros plan d'action (`forage_reach`) | 3 gestes rythmiques de récolte, **panier pendulaire continu (`0,15 → 0,90`)**, flux d'or courbé | Froissement + carillon doux |
| **S09** | `19,60–23,40 s` | Gros plan émotionnel 85 mm bokeh | Inhalation pré-parole + **lip-sync spectral FR** + clin d'œil doux + tenue souriante `0,6 s` | **`02_lili_coquelicots_emerveillement_qwen3_vd.wav`** (`20,00 s`) |
| **S10** | `23,40–26,80 s` | Plan moyen → **recul large (*pull-back*)** arc-en-ciel | **Anticipation crouch** → **wing clap** → **rebond élastique du pétale** + nuage de pollen → arc plané + `0,9 s` de respiration | Clap d'envol + sweep droite |

### Pilote 2 — *La Fleur Fatiguée près de l'eau* V9 (`24,20 s`, `726` images, `8` plans)
| Plan | Intervalle | Cadrage & Mouvement de caméra | Animation / Jeu de Lili & Physique | Son / Raccord |
|---|---|---|---|---|
| **S01** | `0,00–3,30 s` | Plan large contemplatif riverain | Arrivée douce depuis la droite (*glide → brake*), reflets eau animés, roseaux en parallaxe | **`tts_s13_narratrice_1.wav`** + ruisseau + brise |
| **S02** | `3,30–5,90 s` | Plan moyen à deux + roseaux premier plan | Descente douce face à la fleur (`3/4L`), tête penchée compatissante, antennes légèrement baissées | Ailes très calmes |
| **S03** | `5,90–8,60 s` | **Gros plan sur la fleur fanée** | Respiration faible & soupir de la clochette rose dans la brise riveraine | **`tts_s13_fleur_fatiguee.wav`** (`6,00 s`) |
| **S04** | `8,60–11,20 s` | **Contrechamp d'écoute CU sur Lili (Miyazaki)** | Jeu silencieux d'empathie : sourcils/paupières `soft_concern`, antennes tombantes, hochement doux, clignement calme | Suite voix fleur + silence doux |
| **S05** | `11,20–15,70 s` | Plan moyen rapproché | Inhalation pré-parole, regard bienveillant, **lip-sync FR**, avancée rassurante | **`tts_s13_lili_aide.wav`** (`11,40 s`) |
| **S06** | `15,70–18,80 s` | Plan d'action rapproché + **réveil organique** | Panier incliné (`0,90 → 0,45`), **flux de pollen en arc parabolique**, onde dorée & **redressement élastique de la tige** | Carillon doré à `16,55 s` et `17,35 s` |
| **S07** | `18,80–21,60 s` | Plan à deux lumineux (fleur éveillée) | Fleur radieuse se balançant joyeusement, Lili regarde *vers le haut* avec fierté et yeux souriants | **`tts_s13_fleur_merci.wav`** (`19,00 s`) |
| **S08** | `21,60–24,20 s` | **Plan large fixe/recul contemplatif** | Moment de calme poétique au bord de l'eau scintillante, grains d'or montants | Ruisseau + brise finale |

---

## 4. Plan de déploiement V9 sur les 21 scènes (après validation des 2 pilotes)

1. **`sc_01`–`sc_02` (Ruche & Départ)** : plans d'échelle de la vallée au lever du jour, préparation dans l'atelier avec véritable portée de la carte et anticipation franche devant la porte « À l'aventure ! ».
2. **`sc_03`–`sc_04` (Collines & Fontaine)** : vols planés en S avec occultations d'herbes/branches, plans de reflets aquatiques et réaction de curiosité près de la fontaine.
3. **`sc_05`–`sc_06` (Coquelicots)** : intégration directe du **Pilote 1 V9** (+ contrechamp bienvenue des coquelicots souriants).
4. **`sc_07`–`sc_09` (Tulipes, Marguerites, Roses)** : alternance champ/contrechamp sur chaque groupe de fleurs, jeu d'écoute de Lili, mouvements de danse/balancement individuels déphasés.
5. **`sc_10` (Vieux Tournesol)** : contre-plongée respectueuse pour le géant solaire, plans de réaction de Lili qui boit ses paroles, brise douce dans les pétales dorés.
6. **`sc_11`–`sc_12` (Cascade, Carte & Pique-Nique)** : suivi oculaire réaliste sur la carte, rires et micro-interactions entre amis.
7. **`sc_13`–`sc_14` (Fleur Fatiguée & Marguerites)** : intégration directe du **Pilote 2 V9** pour `sc_13`, et même qualité de réveil organique + jeu d'empathie pour `sc_14`.
8. **`sc_15`–`sc_17` (Papillon perdu, Coucher de soleil, Secret des coquelicots)** : vol d'escorte avec regards en arrière de Lili, goutte de miel en gros plan macro chaud, révélation poétique arc-en-ciel.
9. **`sc_18`–`sc_20` & `credits_final` (Nuit, Quatre Saisons, Épilogue)** : balancement physique réel de la lanterne + halo dynamique, changements de saisons fluides (`winter_bonnet` strictement borné au plan neige), retour tendre à la ruche et générique étoilé.
