# COMPARATIF V11 vs V12 — *L'Abeille Voyageuse*

> **Date :** `2026-12-31`  
> **V11 (préservée) :** `V11_Partage` (`277,40 Mo`, `558,131 s`, 8 plans MiniMax H3, 15 fondus fantômes hérités).  
> **V12 (nouvelle) :** `V12_Master` (`714,87 Mo`, `CRF 15`) & `V12_Partage` (`278,93 Mo`, `CRF 21`, `558,131 s`, **13 plans MiniMax H3 non-turbo**, **0 fondu fantôme**).

| Domaine | V11 | V12 | Progrès visible / audible |
|---|---|---|---|
| **Plans `MiniMax H3 non-turbo`** | `8` plans (`sc_05–06`, `sc_13`) | **`13` plans** (+`sc_09` Roses, +2 `sc_10` Vieux Tournesol, +`sc_12` Pique-Nique, +`sc_16` Repos coucher de soleil) | 4 scènes majeures supplémentaires passent en véritable animation 2D vivante façon Studio Ghibli |
| **Dédoublements / fondus fantômes** | Présents (`sc_15` @ **`05:50`**, `sc_01`, `sc_02`, `sc_09`, `sc_10×4`, `sc_17`, `sc_18×2`, `sc_19×4`) | **`0` fantôme** (`engine/deghost_v12.py`, 15 plages nettoyées en coupes franches propres) | Disparition totale de la double silhouette translucide de Lili à `05:50` et dans tout le film |
| **Scène Vieux Tournesol (`sc_10`)** | 2 cadrages fixes + 4 fondus fantômes | **`Pilote_Vieux_Tournesol_V12_1080p30.mp4`** : rire chaleureux yeux plissés, pétales ondulants, écoute attentive de Lili, 0 fantôme | Véritable dialogue vivant entre deux personnages expressifs |
| **Roses Confiture (`sc_09`)** | Approche rigide sans réaction sensorielle forte | **`minimax_v12_roses_scent`** : pétales roses flottants, yeux fermés de bonheur devant la confiture | Émotion sensorielle lisible sans dialogue |
| **Pique-Nique (`sc_12`)** | Oiseau, poussin et lapin quasi immobiles | **`minimax_v12_picnic_alive`** : oiseau sautillant, lapin clignant des yeux/oreilles, coccinelle mobile | Scène de groupe vivante et chaleureuse |
| **Coucher de soleil & repos (`sc_16`)** | Pose fixe prolongée | **`minimax_v12_sunset_sleep`** : ailes repliées, souffle lent, yeux qui se ferment paisiblement | Poésie nocturne authentique |
| **Narratrice française parisienne** | Voix existantes conservées sans test comparatif | **Test Qwen3-TTS 3 essais écouté** (`Test_Narratrice_Accent_Parisien_V12.wav`) + rejet honnête des prises à nasales altérées → préservation de `04_narratrice_conte_prairie_qwen3_vd.wav` | Cohérence et naturel parisien garantis |
| **Documentation de direction** | Diagnostic V10 → V11 | **`Bible_Artistique_V12.md`** complète (4 films étudiés par principes, identité, 12 principes, lumière, règles anti-fantôme) | Référentiel studio réutilisable |
| **QA Technique** | `blk=1` (fondu final) | **`overall_pass = true` (`5/5 PASS`), `mid_blk=0`, `frz=0`, `-16,0 LUFS`, TP `-1,4 dBFS`** | 100 % conforme livraison |

## Preuves comparatives générées (`production/v12/comparisons/` & `qa/`)
- [Comparatif_5m50_V11_vs_V12_NoGhost.mp4](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v12/comparisons/Comparatif_5m50_V11_vs_V12_NoGhost.mp4)
- [Comparatif_Vieux_Tournesol_V11_vs_V12_1080p30.mp4](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v12/comparisons/Comparatif_Vieux_Tournesol_V11_vs_V12_1080p30.mp4)
- [v12_proof_5m50_no_ghost.jpg](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v12/qa/v12_proof_5m50_no_ghost.jpg)
- [pilote_vieux_tournesol_v12_strip.jpg](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v12/comparisons/pilote_vieux_tournesol_v12_strip.jpg)
- [v12_full_part1.jpg](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v12/qa/v12_full_part1.jpg) · [v12_full_part2.jpg](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v12/qa/v12_full_part2.jpg)
