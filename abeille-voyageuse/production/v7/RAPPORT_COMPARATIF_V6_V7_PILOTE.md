# RAPPORT COMPARATIF V6 / V7 — PILOTE CINÉMA D'ANIMATION 2D (SC05–SC06)

> **Date :** 27/12/2026  
> **Pilote V6 de référence (préservé intact) :** `production/masters/Pilote_Coquelicots_7Plans_1080p30_V6.mp4` (`93,00 Mo`, `35,00 s`, `1 050` images)  
> **Nouveau Pilote V7 Cinéma 2D :** `production/v7/renders/Pilote_Coquelicots_V7_1080p30.mp4` (`44,89 Mo`, `32,00 s`, `960` images)  
> **Comparatif vidéo côte à côte :** `production/v7/renders/Comparatif_Pilote_V6_vs_V7_1080p30.mp4` (`18,73 Mo`)

---

## 1. Vérifications techniques & conformité diffuseur

| Critère | Pilote V6 | Pilote V7 | Statut |
|---|---:|---:|---|
| Résolution & ratio | 1920×1080 (16:9) | 1920×1080 (16:9) | PASS |
| Cadence | 30/1 FPS CFR | 30/1 FPS CFR (`avg=30/1`) | PASS |
| Codec / espace couleur | H.264 `yuv420p` `bt709` | H.264 High L4.1 `yuv420p` `bt709` | PASS |
| Images totales / décodées | 1 050 / 1 050 | 960 / 960 (`0` erreur) | PASS |
| Audio | AAC 48 kHz stéréo | AAC 48 kHz stéréo (`av_diff=0,00000 s`) | PASS |
| Loudness intégré (EBU R128) | `-16,0 LUFS` | **`-16,0 LUFS`** | PASS |
| Dynamique LRA | `9,0 LU` | **`8,3 LU`** | PASS |
| True Peak | `-1,1 dBFS` | **`-1,0 dBFS`** | PASS |
| Images noires intermédiaires | `0` | **`0`** | PASS |
| Flashs imprévus | `0` | **`0`** | PASS |
| Suite max d'images figées | `1` | **`0`** | PASS |
| Identité Lili (`hat_max_diff`) | Verrouillé | **`0,000000`** | PASS |
| Yeux intacts sur visèmes (`eye_max_diff`) | N/A | **`0,000000`** | PASS |

---

## 2. Gains artistiques et de réalisation vérifiés visuellement

Les preuves visuelles sont archivées dans `production/v7/qa/` :
- `COMPARATIF_V6_VS_V7_PLANS.jpg` (avant/après direct sur 6 plans clés)
- `pilot_v7_contact_sheet.jpg` (12 instants clés couvrant P1 à P7)
- `strip_v7_p3_wonder.jpg` (bande séquentielle macro `Oh… !`)
- `strip_v7_p5a_visemes.jpg` (bande séquentielle dialogue et visèmes français)
- `strip_v7_p6_landing_forage.jpg` (bande séquentielle atterrissage & butinage)

| Plan | Défaut majeur V6 constaté | Amélioration démontrée en V7 |
|---|---|---|
| **P1 (Continuité)** | Retour erroné à la maison-arbre (`ghibli_opening_dawn.png`) après la fontaine SC04 + rayons blancs rigides | Recadrage propre de `ghibli_bg_02.png` sur les collines dorées et la rivière (zéro maison), reflets d'eau, hirondelles lointaines, vol `profile_r` spatialisé G→D |
| **P2 (Découverte)** | Rayons blancs radiaux artificiels (`draw_sunbeams`) + fleurs procédurales circulaires plates | Mer de coquelicots peinte intacte, **vagues de vent organiques** sur la végétation, vrais coquelicots extraits de la planche au premier plan, respiration silencieuse avant le carillon |
| **P3 (Macro « Oh… ! »)** | Deux fleurs synthétiques plates dans le bokeh + quasi-immobilité du sprite | Bokeh macro 85 mm **100 % issu de la peinture réelle**, pétale flou dérivant, rebond chromatique rouge sur Lili + *rim light* doré, anticipation avant le `gasp`, clignement opaque sans halo blanc |
| **P4 (Immersion)** | Peu de profondeur réelle | Slalom courbe `C²` (`three_quarter_r → profile_r → three_quarter_l`) avec **occultation réelle devant Lili** par un coquelicot peint extrait du décor |
| **P5a / P5b (Dialogue)** | Plan fixe unique de 7 s sans montage + bouche binaire | **Vrai champ-contrechamp cinéma** (`P5a` Lili parlant avec **visèmes français spectraux** `closed`, `M_B_P`, `E_I`, `A`, `O_U`, `gasp` ; `P5b` contrechamp sur le duo de coquelicots rieurs avec Lili écoutant au bord gauche) |
| **P6 (Atterrissage & Butinage)** | Coquelicot géant procédural en dégradé radial + étamine flottante + glissement des pattes | **Pose et butinage sur le VRAI coquelicot peint de `ghibli_bg_08.png`**, déformation élastique localisée (`cv2.remap`) du vrai pétale peint sous le poids de Lili, ombre de contact douce, suivi exact de la parallaxe, arc de pollen doré vers le panier |
| **P7 (Envol arc-en-ciel)** | Rayons blancs rigides coupant l'arc-en-ciel | Lumière *golden hour* naturelle sans rayons artificiels, arc de départ gracieux, prairie respirant seule ~1,1 s en fin de plan |

---

## 3. Défauts mineurs restants identifiés (honnêteté QA — à corriger avant généralisation)

1. **Continuité du panier en `P6` (`f=782 → f=790`)** : la variante canonique `forage_reach.png` ne porte pas le panier tressé en main, ce qui crée une disparition du panier pendant ~1,7 s lors de la bascule `three_quarter_r → forage_reach`.  
   → *Correction prévue :* produire une variante `forage_reach_basket` (ou incruster proprement le panier tressé sur `forage_reach.png`) et adoucir les transitions de poses par un micro-fondu de 2–3 images.
2. **Temps de rendu séquentiel** : `13 min 08 s` pour 960 images en 1 processus (lié au calcul `_apply_env_light` par image sans cache).  
   → *Optimisation prévue pour les 21 scènes :* pré-calculer les masques `rim`/`bounce` par pose (gain ×3) et paralléliser sur 6–8 workers (`ProcessPoolExecutor`).
3. **Écoute humaine temps réel** : le mixage stéréo spatialisé et la courbe `-16,0 LUFS / -1,0 dBTP` sont vérifiés objectivement par FFmpeg/ebur128, mais **l'écoute humaine finale au casque/enceintes** reste recommandée avant validation artistique définitive.
4. **ComfyUI hors ligne** : aucun nouveau décor ou variante d'image IA n'a été généré durant cette passe (tous les rendus reposent à 100 % sur les actifs canoniques et planches peintes locales déjà validés).

---

## 4. Plan de déploiement vers le film complet V7 (`SC01..SC21`)

Une fois le pilote V7 approuvé (et la correction du panier `P6` intégrée), appliquer le moteur V7 (`lili_cinema_rig_v7.py`, `living_world_v7.py`, `audio_cinema_v7.py`) aux 19 autres scènes en conservant strictement le master V6 intact :
- **Scènes 01–04** : supprimer tous les `draw_sunbeams`, ancrer Lili sur la table en `SC02` avec ombre de contact, supprimer la répétition de la maison-arbre en `SC03`, ajouter gouttes/ondulations sur la fontaine en `SC04`.
- **Scènes 05–06** : intégration directe du pilote V7 finalisé (sans duplication).
- **Scènes 07–10** : découper le dialogue du Vieux Tournesol (`SC10`) en champ-contrechamp cinéma, gros plan parfum des roses (`SC09`), ancrage au sol des tulipes/marguerites.
- **Scènes 11–15** : cohérence chromatique continue vers le coucher de soleil, transitions « fanée → éveillée » progressives localisées (sans fantôme de double exposition), jeux de regard indépendants au pique-nique (`SC12`).
- **Scènes 16–18** : véritable étalonnage nocturne/coucher de soleil sur Lili (`LIGHT_GOLDEN_HOUR` / `LIGHT_NIGHT_LANTERN` déjà validés sur `PLANCHE_CANONIQUE_LILI_V7.jpg`).
- **Scènes 19–21** : transitions saisonnières organiques (conservation de `winter_bonnet` sur l'hiver uniquement), refonte complète du générique `SC21` (typographie élégante intégrée au ciel nocturne animé, sans rectangle beige opaque ni texte rogné).
- **Nouveau livrable final prévu :** `production/masters/L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V7_1080p30.mp4`.
