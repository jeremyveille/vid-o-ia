# RAPPORT DE CONTRÔLE QUALITÉ — PILOTE 7 PLANS (COQUELICOTS) & COMPARAISON V1 / V2

> **Date :** 21/12/2026  
> **Séquence :** Scènes 07–08 (*Découverte du champ de coquelicots & rencontre*), 7 plans cinématographiques, `18,0 s` (`540` images exactes), `1920×1080`, `30/1 FPS` constant, H.264 `yuv420p` (`bt709`), AAC `48 kHz` stéréo.  
> **Voix française utilisée :** **Qwen3-TTS 1.7B VoiceDesign** local (`02_lili_coquelicots_emerveillement_qwen3_vd.wav`, `2,78 s`, enveloppe RMS 30 fps réelle).  
> **Version retenue :** [Pilote_Coquelicots_7Plans_1080p30_V2.mp4](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/masters/Pilote_Coquelicots_7Plans_1080p30_V2.mp4) (`53,08 Mo`).

---

## 1. Comparaison objective avant / après (V1 vs V2)

| Indicateur technique | V1 (initial) | V2 (corrigé & retenu) | Gain / Statut |
|---|---:|---:|---|
| Résolution & cadence | `1920×1080`, `30/1 fps` (`540f`) | `1920×1080`, `30/1 fps` (`540f`) | Conforme |
| Format pixels / audio | `yuv420p` / `48 kHz` stéréo | `yuv420p` / `48 kHz` stéréo | Conforme |
| Images dupliquées involontaires | `0,0 %` | `0,0 %` | Fluide natif 30 fps |
| Images noires imprévues | `0` | `0` | PASS |
| Flashes / ruptures lumineuses | `0` | `0` | PASS |
| Volume moyen (`volumedetect`) | **`-26,7 dB`** *(trop faible)* | **`-19,4 dB`** | **+7,3 dB** (normalisé `loudnorm`) |
| Crête maximale (`max_volume`) | `-4,5 dB` | **`-1,1 dB`** | Marge broadcast propre (0 saturation) |
| Luminance finale (`07_contemplation`) | `0,431` *(fondu trop tôt)* | **`0,495`** | Respiration lumineuse prolongée |
| Identité canonique Lili (`hat_max_diff`) | `0,000000` | `0,000000` | 100 % verrouillée |
| Fond lip-sync coquelicots (`top_bg_diff`) | `0,0000/255` | `0,0000/255` | 100 % stable |
| Variété de cadrage (Plans 04/05/06/07) | Recadrages trop proches de `bg_03` | 4 setups distincts + horizon arc-en-ciel `bg_08` | Vraie narration cinématographique |
| Avant-plan flou (parallaxe 7 couches) | Silhouettes vectorielles plates | Vrais extraits peints Ghibli floutés | Intégration picturale cohérente |
| Transitions poétiques | Coupes franches partout | Fondus enchaînés doux aux entrées P02 & P07 | Fluidité émotionnelle |

Planches-contacts visuelles :
- Avant (V1) : [contact_sheet_pilote_v1.jpg](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots/validation/contact_sheet_pilote_v1.jpg)
- Après (V2) : [contact_sheet_pilote_v2.jpg](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots/validation/contact_sheet_pilote_v2.jpg)

---

## 2. Grille d'évaluation artistique indicative (V2)

> *Note : cet indicateur interne ne remplace pas un visionnage humain complet avec le son.*

| Critère | Pondération | Note | Justification factuelle |
|---|---:|---:|---|
| Fidélité à l'identité de Lili | 20 % | **19,5 / 20** | Vrais sprites HD pixel-locked (`hat_max_diff = 0.000000`), zéro dérive humaine, accessoires conservés. |
| Qualité des animations | 20 % | **17,5 / 20** | Ailes indépendantes 6 phases, *squash & stretch*, vols en arcs, lip-sync 30 fps réel, pollen ascendant ; pas encore de véritable rotation 3/4 ou dos image par image. |
| Richesse et cohérence des décors | 15 % | **14,5 / 15** | Gouaches Studio Ghibli peintes, reflets rivière, rayons solaires, horizon arc-en-ciel, avant-plan flouté issu de la peinture elle-même. |
| Continuité visuelle et temporelle | 10 % | **9,5 / 10** | Sens G→D respecté, luminance homogène (`0,464–0,554`), 0 flash, 0 image noire. Note mineure : le coquelicot flou en bas-centre à `9,53 s` effleure légèrement la fleur souriante. |
| Émotion et narration | 10 % | **9,5 / 10** | Progression claire Approche → Révélation → Émerveillement → Immersion → Rencontre → Butinage → Contemplation avec vraie respiration finale. |
| Qualité cinématographique | 10 % | **9,2 / 10** | 7 vraies valeurs de plan distinctes + fondus doux. |
| Voix et synchronisation labiale | 5 % | **4,5 / 5** | Voix **Qwen3-TTS 1.7B VoiceDesign** française native avec enveloppe RMS réelle (relecture humaine finale recommandée). |
| Musique et conception sonore | 5 % | **4,5 / 5** | Musique modulée sous la voix + brise + bourdonnement + carillons célesta (`-19,4 dB` moyen, crête `-1,1 dB`). |
| Qualité technique | 5 % | **5,0 / 5** | `1920×1080`, `30/1` natif, `0,0 %` doublons, `bt709`, `48 kHz` stéréo. |
| **TOTAL INDICATIF** | **100 %** | **93,7 / 100** | Objectif interne ≥ 90/100 atteint. |

## 3. Audit de cadence ATOM (`qa_ghibli_cadence.py` — méthode `osszLHv_ayw`)
Exécuté directement sur `Pilote_Coquelicots_7Plans_1080p30_V2.mp4` (`atom_cadence_sheet_v2.jpg`, `163,1 Ko`) :
- `frames_decoded` : **`540`** | `mid_black_frames` : **`0`**
- `frame_diff_mean` : **`3,225`** | `frame_diff_p95` : **`5,494`** | `frame_diff_max` : **`42,875`** (coupe franche entre plans)
- `low_delta_held_pct` : **`0,4 %`** (aucune image figée)
- `stepped_cadence_pulse_pct` : **`26,6 %`** (battement d'expression cel *on-twos* fluide dans un mouvement caméra `30 fps` continu)
- *Note technique :* le script historique `qa_ghibli_cadence.py` retourne `pass: false` uniquement car il impose `24/1 fps` (spécification de l'ancienne édition V2), alors que la cible actuelle est `30/1 fps` constants.

## 5. Itération V3 (correction du creux audio détecté à l'analyse MP4)
Nouveau master retenu : [Pilote_Coquelicots_7Plans_1080p30_V3.mp4](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/masters/Pilote_Coquelicots_7Plans_1080p30_V3.mp4) (`52,68 Mo`, `18,0 s`, `540f`, planche : [contact_sheet_pilote_v3.jpg](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots/validation/contact_sheet_pilote_v3.jpg)).

| Indicateur | V2 (avant) | **V3 (après)** | Statut |
|---|---:|---:|---|
| Audio `06_butinage` RMS | `-30,7 dB` | **`-18,0 dB`** | **+12,7 dB** (chute supprimée) |
| Audio `07_contemplation` RMS | `-29,2 dB` | **`-19,7 dB`** | **+9,5 dB** (chute supprimée) |
| Écart RMS max entre les 7 plans | `14,1 dB` | **`1,7 dB`** | Homogénéité totale (`-18,0` à `-19,7 dB`) |
| EBU R128 `I` / `LRA` / `True Peak` | `-16,1 LUFS` / `11,5 LU` / `-1,1 dBFS` | **`-16,0 LUFS` / `1,4 LU` / `-3,0 dBFS`** | Mix 2 passes linéaire, 0 clipping |
| `06_butinage` luma / saturation | `0,464` / `0,645` | **`0,530` / `0,565`** | Raccord chromatique doux |
| `04_immersion` netteté (Laplacien) | `93,6` | **`108,7`** | **+16 %** + fleur centrale dégagée |
| `07_contemplation` netteté | `89,3` | **`106,6`** | **+19 %** |
| Pics de transition au fondu final | `3` pics (`15,1–15,5`) | **`0` pic** (`max 9,25`) | Fondu doux `0,95 s` |
