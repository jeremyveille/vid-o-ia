# RIG_ARCHITECTURE_V8.md — Architecture Canonique Verrouillée du Rig Hybride V8

> **Statut :** Verrouillée suite au benchmark comparatif 4 voies (`RAPPORT_BENCHMARK_TECHNIQUES_V8.md`) et à l'audit alpha (`audit_alpha_v8.py` : 333/333 assets V8 valides, 0 erreur).  
> **Implémentation de référence :** `abeille-voyageuse/production/v8/rig/lili_rig_v8.py` (`LiliCinemaRigV8`, `LiliPoseV8`).

---

## 1. Principe fondamental de l'architecture hybride retenue (Tech D)

Le moteur V8 combine trois piliers complémentaires :
1. **Rig hiérarchique 13+ parties indépendantes avec recouvrement propre (`production/v8/assets/parts/`) :**
   - Extraction directe depuis les poses canoniques propres (`full_talk.png` / variantes décomposées), en assignant chaque pixel au calque supérieur unique via un graphe d'occultation acyclique (`z_order`) + complétion Voronoi sans trou (`missing_fg < 0.05%`, `rest_mae < 0.0008`).
   - **Zéro `cv2.inpaint` baveux :** les zones recouvertes sont étendues par propagation douce de couleur voisine sur `10–22 px` uniquement sous le calque supérieur, garantissant zéro fente lors des rotations/inclinaisons sans jamais altérer la silhouette visible.
   - **Rendu ROI serré (`_warp_and_alpha_over_roi`) :** chaque transformation affine et composition alpha-over n'opère que sur la boîte englobante transformée de la partie (~6–10× plus rapide que le warping plein cadre `1024×1024`).
2. **Déformation localisée par cage de maillage 2D (`soft_mesh_cage_warp`) :**
   - Grille cubique `17×17` localisée au ROI de la partie (`bbox_hint`) pour la courbure organique du torse (`torso_bend_x`), la cambrure aérodynamique des ailes (`wing_camber`) et la flexion souple des antennes (`ant_l_flex`, `ant_r_flex`), tout en laissant le visage/yeux non déformés.
3. **Commutation de poses clés et intermédiaires (`pose_key`) :**
   - Accès unifié aux **10 orientations** (`three_quarter_r`, `front`, `three_quarter_l`, `profile_r`, `profile_l`, `three_quarter_back_r`, `three_quarter_back_l`, `back`, `high_angle`, `low_angle`) et **9 variantes décomposées** (`fly`, `forage_reach`, `hold_lantern`, `hug_poppy`, `landing_prep`, `laugh`, `read_map`, `sleep`, `winter_bonnet`).

---

## 2. Graphe hiérarchique & contrat des 13 composants obligatoires

```text
root (pelvis_dx, pelvis_dy, body_tilt_deg, squash_y + breath)
└── torso (+ torso_bend_x via soft_mesh_cage_warp)
    ├── wing_lo (wing_lo_deg, wing_camber, directional smear veil)
    ├── wing_up (wing_up_deg, wing_camber, directional smear veil)
    ├── leg_l / leg_r (leg_*_deg, leg_*_extend)
    ├── arm_l / arm_r (arm_*_deg, arm_*_extend)
    ├── collar (collar_dy, collar_squash)
    ├── backpack (backpack_bounce_dy, backpack_tilt_deg)
    ├── basket (basket_attached, basket_tilt_deg, basket_dy, pollen_fill 0..1)
    ├── prop_lantern (lantern_attached, lantern_swing_deg, lantern_flicker, 2D point light)
    ├── prop_map (prop_map_tilt_deg)
    └── head (head_tilt_deg, head_nod_deg, head_dx, head_dy)
        ├── eyes (neutre diff=0.0; regard borné <= 3.5 px dans eye_socket_mask, outer_rim_diff=0.0)
        ├── eyelids (6 états cel opaques + courbe 2f/2f/3f)
        ├── mouth (9 visèmes français strictement sous eye_roi_norm)
        └── hat (hat_bounce_dy, hat_tilt_deg, use_winter_bonnet strictement réservé Scène 19 neige)
            ├── hat_flower (hat_flower_sway_deg, hat_flower_scale)
            └── ant_l / ant_r (ant_*_deg, ant_*_flex)
```

---

## 3. Contrats invariants de fidélité & matériel

- **Identité canonique inviolable :** `hat_max_diff == 0.000000`, `eye_max_diff_on_visemes == 0.000000`, `outer_eye_rim_diff == 0.000000`, `eye_socket_ssim >= 0.927` sur les 7 orientations avec yeux visibles (`<= 1.85 px` de décalage iris/reflets dans `eye_socket_mask` sur `sclera_underpaint`).
- **Continuité des accessoires :** `forage_reach` porte en permanence son panier tressé articulé (`basket_alpha_area = 20498 px`); `landing_prep` est nettoyée de la marguerite parasite tout en gardant les bottines brunes intactes; `hold_lantern` isole proprement la lanterne en laiton avec lumière ponctuelle vacillante sur Lili et le décor.
- **Budget matériel & parallélisme (`hw_profile_v8.json`) :**
  - Rendu vidéo CPU multi-processus plafonné à `5` workers (`<= 16,0 Go` RAM de travail conservatrice, ~`12+ FPS` effectifs en `1080p30`), ComfyUI arrêté avant tout rendu parallèle (`RX 6700 XT` : budget VRAM dédiée `<= 9,98 Go`, mémoire partagée `16,0 Go` jamais comptée comme VRAM rapide).
