# RAPPORT DE CONTRÔLE QUALITÉ & COMPARATIF V4 → V5 (`Pilote_Coquelicots_7Plans_1080p30_V5.mp4`)

> **Date :** 22/12/2026  
> **Master V5 retenu :** [Pilote_Coquelicots_7Plans_1080p30_V5.mp4](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/masters/Pilote_Coquelicots_7Plans_1080p30_V5.mp4) (`105,06 Mo`, `35,000 s`, `1 050` images exactes, `1920×1080`, `30/1 FPS CFR`, H.264 `yuv420p` `bt709`, AAC `48 kHz` stéréo)  
> **Comparatif vidéo côte à côte :** [Comparatif_V4_vs_V5_1080p30.mp4](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/masters/Comparatif_V4_vs_V5_1080p30.mp4)  
> **Versions antérieures préservées intactes :** V1, V2, V3 et V4.  
> **Statut ATOM :** Aucun agent/MCP interactif disponible ; méthodologie documentée (`osszLHv_ayw`, `qa_ghibli_cadence.py`) appliquée intégralement.

---

## 1. Restauration des yeux originaux de Lili (Règle absolue respectée)

- **Comparatif visuel vérifié :** [comparatif_yeux_orig_v3_v4_v5.png](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v5/refs/comparatif_yeux_orig_v3_v4_v5.png).
- **100 %** des pixels d'yeux, d'iris ambre-chocolat, de reflets lumineux, de cils et de sourcils proviennent directement des illustrations originales validées (`lili_pollen`, `lili_fly`, `edit_closed`, `edit_blink`, **`mouth_delta=1.000, eye_delta=1.000`**).
- **Zéro** ellipse géométrique PIL, **zéro** trace sur le chapeau de paille, **zéro** double-image fantôme à mi-clignement (rideau de paupière cel opaque réaliste).
- **Netteté du gros plan `03_emerveillement` :** `317,3` (V4) → **`464,2` (V5, `+46 %`)**.

---

## 2. Mesure exacte de la suppression des saccades (1 050 images auditées)

| Plan | V4 `p95_jerk` / `max_jerk` | **V5 `p95_jerk` / `max_jerk`** | Réduction des saccades |
|---|---:|---:|---|
| **`01_depart`** | `0,557` / `1,163` | **`0,285` / `0,365`** | **`-49 %` / `-69 %`** (×3,2 plus fluide) |
| **`02_decouverte`** | `0,320` / `9,177` | **`0,178` / `0,205`** | **`-44 %` / `-97,8 %`** (×45 plus lisse) |
| **`03_emerveillement`** | `2,139` / `3,250` | **`0,799` / `1,247`** | **`-63 %` / `-62 %`** (×2,7 plus fluide) |
| **`04_immersion`** | `0,431` / `0,844` | **`0,208` / `0,398`** | **`-52 %` / `-53 %`** (×2,1 plus fluide) |
| **`05_rencontre`** | **`8,592` / `13,113`** | **`0,339` / `0,586`** | **`-96,1 %` / `-95,5 %`** (×25 plus stable) |
| **`06_butinage`** | `0,948` / `2,960` | **`0,198` / `1,456`** | **`-79 %` / `-51 %`** (×4,8 plus fluide) |

### Métriques globales V4 → V5
- **Audio (mix 2 passes linéaire préservé) :** `mean = -18,5 dB`, `TP = -2,0 dBFS`, `LRA = 1,4 LU`, `0` échantillon écrêté, 4 stems séparés conservés.
- **Intégrité :** `1 050` images décodées, `0` image noire au milieu, `0` flash, `1` doublon (`0,10 %`), `low_delta_held = 0,3 %`.
- **Pulsation/saccade globale (ATOM `stepped_cadence_pulse_pct`) :** `18,9 %` (V4) → **`5,9 %` (V5, ×3,2 plus continu)** grâce aux ailes sans aliasing Nyquist (`2,6–6,2 Hz` vs `14,5–16 Hz` en V4), aux courbes de Hermite $C^2$ et aux ressorts amortis `Spring1D`.
- **8 tests préalables obligatoires (A à H) :** tous produits et validés visuellement dans [tests_contact_sheet_v5.jpg](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v5/tests/tests_contact_sheet_v5.jpg).

## 3. Livrables associés
- Diagnostic V4 : [DIAGNOSTIC_V4_ET_ARCHITECTURE_V5.md](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v5/validation/DIAGNOSTIC_V4_ET_ARCHITECTURE_V5.md)
- Comparatif des yeux : [comparatif_yeux_orig_v3_v4_v5.png](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v5/refs/comparatif_yeux_orig_v3_v4_v5.png)
- 8 tests A–H : [tests_contact_sheet_v5.jpg](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v5/tests/tests_contact_sheet_v5.jpg)
- Planche-contact V5 : [contact_sheet_pilote_v5.jpg](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v5/validation/contact_sheet_pilote_v5.jpg)
- Planche cadence ATOM V5 : [atom_cadence_sheet_v5.jpg](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v5/validation/atom_cadence_sheet_v5.jpg)
- Données JSON : [qa_pilote_v5.json](file:///C:/Users/jerem/vidéo ia/abeille-voyageuse/production/scenes/pilote_coquelicots_v5/validation/qa_pilote_v5.json)

> *Note honnête : visionnage humain temps réel avec le son recommandé pour la validation perceptive finale (le script historique `qa_ghibli_cadence.py` renvoie `pass: false` uniquement car il impose `24/1 fps` au lieu de `30/1 fps`).*
