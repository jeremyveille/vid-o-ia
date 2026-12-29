# DIAGNOSTIC DES DÉFAUTS V4 & ARCHITECTURE DE RECONSTRUCTION V5

> **Date :** 22/12/2026  
> **Objet :** Correction majeure de `Pilote_Coquelicots_7Plans_1080p30_V4.mp4` suite au retour utilisateur.

## 1. Causes exactes identifiées dans le code et les images V4

### A. Dégradation du regard (`lili_rig_v4.py`)
- `_make_blank_face()` (L.225–245) **effaçait intégralement** les yeux, sourcils et bouche peints à la main de Lili pour les recouvrir d'un dégradé jaune plat.
- `_draw_face()` (L.260–345) **superposait des formes géométriques PIL génériques** (`dr.ellipse`, `dr.arc`, `dr.chord`) incompatible avec la richesse des iris ambre-chocolat, cils courbés et reflets d'origine.
- De plus, la zone d'effacement de l'antenne gauche créait une légère trace sur la couronne du chapeau de paille (`comparatif_yeux_orig_v3_v4_v5.png`, vignette 3).

### B. Saccades et rigidité des mouvements (`render_pilote_v4.py` — mesuré sur 1 050 images)
| Défaut V4 mesuré | Valeur / Localisation | Cause exacte dans le code |
|---|---|---|
| **Secousses violentes Plan 5** | **`p95_jerk = 8,592`**, **`max_jerk = 13,113`** | `sway_y = 6.0 * fl_val * sin(t*8.5)` faisait trembler **toute la caméra** sur l'enveloppe vocale des fleurs + bascule sèche `bg_pop_talk`/`closed` sans hystérésis |
| **Rupture Plan 2** | **`max_jerk = 9,177`** (`4,80–5,13 s`, top 10 pics du film) | Fondu enchaîné trop court et transition brutale de coordonnées à `t_in=1,80 s` |
| **Aliasing stroboscopique des ailes** | `14,5–16 Hz` sur sortie `30 FPS` | **Limite de Nyquist = `15 Hz`** → à `16 Hz`, `sin(2π·16t)` subit un repliement inverse à `-2 Hz`, rendant les battements saccadés et à l'envers ! |
| **Pop visuel Plan 4** | `u = 0,56` | `use_rig = rig_f if u < 0.56 else rig_p` changeait toute la pose, les bras et le panier en **1 seule image** |
| **Transitions binaires Plan 3 / 6** | `p95_jerk = 2,139` (P3), `max_jerk = 2,960` (P6) | Branches `if/elif` créant des sauts instantanés d'inclinaison, de bouche, de clignement et d'échelle |

## 2. Corrections structurelles intégrées dans V5

1. **Restauration intégrale des yeux originaux (`lili_rig_v5.py`)** :
   - Suppression totale de `_make_blank_face()` et des ellipses PIL.
   - Exploitation directe du triplet HD pixel-locked réel (`lili_pollen`, `lili_fly` + `edit_closed` + `edit_blink`, `mouth_delta=1.000`, `eye_delta=1.000`).
   - **Clignements cel opaques non-fantômes** : rideau de paupière opaque descendant proprement sur les yeux originaux vers la vraie fermeture dessinée à la main (`edit_blink`), sans aucune transparence double-image.
   - Protection renforcée du chapeau de paille et de la fleur rose lors de la séparation des ailes et antennes.
2. **Fluidité continue $C^2$ & physique naturelle (`render_pilote_v5.py`)** :
   - **Ailes sans aliasing Nyquist** : phase intégrée continûment entre **`2,6 et 6,2 Hz`** (bien sous les `15 Hz`) + voile de flou de mouvement directionnel translucide.
   - **Courbes cubiques de Hermite $C^2$ (`hermite_eval`)** : continuité de position, vitesse et accélération sur tous les vols, décollages et atterrissages.
   - **Ressorts harmoniques amortis (`Spring1D`)** : antennes et inclinaison du corps réagissant physiquement à l'accélération réelle.
   - **Plan 2** : fondu enchaîné adouci à **`0,85 s` `smootherstep`**.
   - **Plan 4** : suppression totale du swap binaire `fly ↔ pollen` (slalom continu `lili_pollen`).
   - **Plan 5** : caméra cinéma parfaitement stable + **hystérésis passe-bas** sur l'ouverture de bouche des coquelicots (zéro scintillement, zéro tremblement).
   - **Plan 6** : descente Hermite vers pétale rouge pur sans visage dupliqué, flexion élastique amortie, ombre de contact et yeux heureux fermés d'origine (`edit_blink`).

## 3. Statut de consultation d'ATOM
- Aucun agent/MCP interactif ATOM n'est disponible dans cet environnement ; sa méthodologie documentée (`osszLHv_ayw`, `qa_ghibli_cadence.py`) est appliquée intégralement.
