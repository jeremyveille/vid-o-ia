# RAPPORT QA VISUELLE & TECHNIQUE — JALON M1 (MODEL SHEETS V13)

> **Date :** 2026-12-31  
> **Jalon :** M1 — Reconstruction de Lili & Feuilles de Construction des Personnages Secondaires  
> **Statut final :** **VALIDÉ (PASS)**  
> **Générateur :** `abeille-voyageuse/production/v13/sheets/build_sheets_v13.py`

---

## 1. Synthèse de Production & Contrôles Automatisés

- **Planches *Settei* compilées :** `6` (papier crème grain froid `#F3EBD8`, grilles de proportions, légendes françaises sans chevauchement ni rognage).
- **Actifs transparents cel 2D exportés :** `71` PNG RGBA haute résolution (rendu SVG Bézier organique à contours sépia `#2E1E16` à épaisseur modulée + aplats mats + 1 à 2 zones d'ombre celluloïd via Playwright Chromium sans fond).
- **Contrôle technique alpha & bordures (`71/71`) :**
  - `edge_clipped_count = 0` (aucun personnage ni accessoire coupé au bord de son canevas).
  - `empty_assets_count = 0` (`opaque_px >= 10 357` sur l'ensemble des actifs).
  - `max semi_bright_halo_pct = 0.0 %` (`white_fringe_px = 0`, zéro halo blanc de détourage).

---

## 2. Vérification Canonique & Esthétique 2D Traditionnelle

1. **Identité canonique de Lili (`assets/actors/lili_pollen.png`, `lili_fly.png`, `lili_lantern.png`) :**
   - Proportions rondes d'abeille chibi `~2 têtes` (`tête / abdomen ≈ 1.15 : 1`) vérifiées sur le schéma de construction.
   - Corps jaune miel mat (`#F0C04A`) + ombre cel (`#D49830`) + rayures brun velours (`#3A261B`), collerette crème duveteuse (`#F2E6CB`), deux antennes courbées, sac à dos cuir marron (`#784C2C`) à boucles laiton, ailes opalescentes translucides nervurées (`#DCEBF7`).
   - **Zéro cheveu humain, zéro oreille humaine**, aucune transformation en « petite fille déguisée ».
   - Yeux brun chaud expressifs fidèles aux originaux avec reflet sobre unique (abandon total des reflets plastiques et pastilles brillantes de jeu mobile).
   - **Cohérence 3D stricte de la fleur du chapeau :** fleur rose 5 pétales (`#E3859F`) + 2 feuilles vertes maintenues exclusivement sur le côté droit du chapeau (`front` gauche image, `three_quarter_r` gauche image, `profile_r` face caméra, `three_quarter_l` raccourcie côté opposé, `profile_l` masquée par la calotte, `back` droite image).
   - **Règle d'hiver (`S20`) :** bonnet en laine bleu tricoté + écharpe isolés exclusivement sur la pose `winter_bonnet` (`S20 NEIGE UNIQUEMENT`).

2. **Inventaire complet des livrables vérifiés visuellement (`read_file` haute résolution) :**
   - `sheets/lili/MODEL_SHEET_LILI_VUES_V13.png` (`2480×1754`) — Schéma `2 têtes`, palette cel, règles non négociables, 6 vues (`front`, `three_quarter_r`, `profile_r`, `back` sans yeux, `three_quarter_l`, `profile_l`).
   - `sheets/lili/MODEL_SHEET_LILI_POSES_V13.png` (`2560×1950`) — 14 poses (`fly_up`, `fly_mid`, `fly_down`, `landing_brake`, `landing_contact`, `rest_sit`, `basket_hold`, `basket_forage`, `basket_pour`, `sleep`, `read_map`, `honey_pot`, `hold_lantern`, `winter_bonnet`) + notes de cadence `On-1s/2s/3s`.
   - `sheets/lili/MODEL_SHEET_LILI_EXPRESSIONS_VISEMES_V13.png` (`2560×1860`) — 7 expressions (`joie`, `surprise`, `tristesse`, `inquietude`, `emerveillement`, `fou_rire`, `serenite`) + 8 visèmes français (`M_B_P`, `A`, `E_I`, `O`, `U_OU`, `F_V`, `L_N_T`, `REST`) avec application visage + zoom bouche.
   - `sheets/secondary/SECONDARY_SHEET_FLEURS_V13.png` (`2560×1860`) — `coquelicots` (`1.80–2.40x`), `tulipes` ×3 personnalités (`1.60–2.00x`), `marguerites` ×2 (`1.50–1.90x`), `roses` + pot *Confiture de Roses* (`1.80–2.20x`), `vieux_tournesol` (`4.50x`, lunettes laiton, moustache blanche, main-feuille), `fleur_rose_fatiguee` (`1.80x`, 3 états organiques), `marguerite_fanee` (`1.70x`, 2 états).
   - `sheets/secondary/SECONDARY_SHEET_AMIS_FAUNE_V13.png` (`2560×1860`) — `abeille_amie` (`0.62x`), `hive_bees` (`0.55–0.65x`), `papillon_orange` (`0.58x`), `papillon_violet` (`0.78x`, en larmes & souriant), `meadow_butterflies` (`0.50–0.70x`), `lapin` (`1.50x`), `oiseau_bleu` (`0.90x`), `poussin` (`0.75x`), `coccinelle` (`0.30x`), `ecureuil` (`1.40x`), `winter_snowman` (`2.60x`).
   - `sheets/secondary/PROPORTIONS_CAST_V13.png` (`3360×1520`) — Ligne comparative complète des 16 silhouettes à l'échelle exacte `0.30x → 4.50x` avec référence `LILI = 1.00`.

---

## 3. Anomalies Détectées en Auto-QA Visuelle & Corrections Appliquées

1. **Rognage horizontal sur `PROPORTIONS_CAST_V13.png` (Passe 1 → Corrigé) :**
   - *Constat :* Sur le premier rendu en `2800×1450`, les 4 derniers personnages à droite (`Rose`, `Coquelicot`, `Bonhomme Neige`, `Vieux Tournesol`) sortaient du cadre droit.
   - *Correction :* Passage à `3360×1520` avec calcul automatique d'empaquetage horizontal (`pack_k`) et étiquettes alternées sur 2 niveaux ; la seconde inspection visuelle confirme l'affichage intégral des 16 figures sans aucun chevauchement ni rognage.
2. **Lisibilité du ruban, de la collerette et du panier (Itération Lili) :**
   - Rehaussement du ruban rose du chapeau au-dessus du bord de paille, adoucissement des pointes de la collerette crème (`tension=0.62`), agrandissement des ailes en vol, alignement de la poignée de lanterne (`hold_lantern`) et distinction claire des dents supérieures sur le visème `F_V`.
3. **Détails secondaires (`SECONDARY_SHEET_*`) :**
   - Ajout des nervures fines sur les ailes de papillons, amélioration de la courbure du cou fané sur `fleur_rose_fatiguee` (`wilted`), dégagement du visage de la rose (`roses`) et ajout des orteils/pattes arrière sur `lapin`.

---

## 4. Conclusion

Toutes les planches modèles et feuilles de construction M1 respectent intégralement `SPEC.md` et `BIBLE_ARTISTIQUE_V13.md`. Le jalon **M1** est prêt pour alimenter **M3 (Animatique)** et **M4 (Animation cel 2D)**.
