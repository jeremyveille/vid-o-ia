# RAPPORT QA & CONTRÔLE ARTISTIQUE — *L'Abeille Voyageuse* V12

> **Date :** `2026-12-31`  
> **Verdict technique global (`qa_v12.py`) :** **`overall_pass = true` (`5/5 PASS`)**  
> **Préservation :** Tous les masters `V1–V11` et les références canoniques (`lili_pollen.png`, `lili_fly.png`, `lili_lantern.png`) sont **100 % préservés intacts**. Aucun push/merge Git effectué, aucune dépense cloud engagée.

---

## 1. Métriques Techniques Vérifiées (`qa/qa_v12_report.json`)

| Livrable (`production/masters/`) | Taille | Durée | Specs | Audio / Loudness | `mid_blk` / `frz` | Statut |
|---|---:|---:|---|---|---|---|
| `Pilote_Coquelicots_V12_1080p30.mp4` | `39,91 Mo` | `26,80 s` | `1920×1080@30` CFR H.264 `yuv420p` `bt709` | AAC `48 kHz` `fra` · **`-15,9 LUFS`** · TP **`-1,5 dBFS`** | `0` / `0` | **PASS** |
| `Pilote_Fleur_Fatiguee_V12_1080p30.mp4` | `30,16 Mo` | `24,20 s` | `1920×1080@30` CFR H.264 `yuv420p` `bt709` | AAC `48 kHz` `fra` · **`-16,0 LUFS`** · TP **`-1,8 dBFS`** | `0` / `0` | **PASS** |
| `Pilote_Vieux_Tournesol_V12_1080p30.mp4` | `38,07 Mo` | `32,00 s` | `1920×1080@30` CFR H.264 `yuv420p` `bt709` | AAC `48 kHz` `fra` · **`-16,1 LUFS`** · TP **`-1,5 dBFS`** | `0` / `0` | **PASS** |
| `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V12_Master_1080p30.mp4` (`CRF 15`) | `714,87 Mo` | `558,131 s` (`9 min 18 s`) | `1920×1080@30` CFR `bt709` · `20` chapitres | AAC `48 kHz` `fra` · **`-16,0 LUFS`** · TP **`-1,4 dBFS`** | `0` / `0` | **PASS** |
| `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V12_1080p30_Partage.mp4` (`CRF 21`) | `278,93 Mo` | `558,131 s` (`9 min 18 s`) | `1920×1080@30` CFR `bt709` · `20` chapitres | AAC `48 kHz` `fra` · **`-16,0 LUFS`** · TP **`-1,4 dBFS`** | `0` / `0` | **PASS** |

- **Audio de test narratrice :** `production/v12/audio/Test_Narratrice_Accent_Parisien_V12.wav` (`6 902 Ko`, `48 kHz` stéréo `-16 LUFS`).

---

## 2. Audit Honnête de la Voix de la Narratrice Parisienne (Section 11 — Écoute Réelle)

Écoute comparée effectuée avec `read_file` sur :
1. **Référence validée existante** (`04_narratrice_conte_prairie_qwen3_vd.wav` / `tts_s01_narratrice_1.wav`) : **voix féminine adulte française parisienne naturelle, chaleureuse, limpide, liaisons et nasales exactes.**
2. **Nouveaux essais `Qwen3-TTS 1.7B VoiceDesign`** (prompt Section 10, `language="French"`, seed `5201`) :
   - `essai_1_douceur_48k.wav` : **rejeté** (*« déploie »* → *« déplace »*, *« matin »* → *« matam »*, *« rêve »* → *« lève »*).
   - `essai_2_emerveillement_48k.wav` : **rejeté** (*« cet instant »* → *« cet enstante »*, *« les yeux »* → *« les yo »*).
   - `essai_3_emotion_48k.wav` : très doux et naturel en français, mais timbre légèrement différent des autres essais.
3. **Autres voix vérifiées :** `tts_s10_tournesol_1.wav` (voix paternelle sage, **validée et préservée**) ; `tts_s13_narratrice_1.wav` (légèrement plus grave/feutrée que `s01`).
- **Décision conforme à la Section 11 :** **aucune régénération destructrice**. `Test_Narratrice_Accent_Parisien_V12.wav` est livré comme archive de test, et le film V12 préserve l'identité vocale française parisienne déjà validée (`04_narratrice_conte_prairie_qwen3_vd.wav` et voix associées).

---

## 3. Résolution des Dédoublements / Images Fantômes (`05:50` & tout le film)

- **Cause racine identifiée (`audit/v11_5m49_to_5m51_exact.jpg`) :** fondu enchaîné interne de 7 frames (`568–574` dans `sc_15.mp4`, soit **`05:49.93 → 05:50.20`**) superposant deux silhouettes translucides de Lili entre le lac crépusculaire et la prairie des ruches.
- **Scan complet (`audit/scan_all_crossfades.py`) :** **15 plages de fondus fantômes** corrigées par `engine/deghost_v12.py` (coupe franche nette au point médian, zéro décalage audio) : `sc_01`, `sc_02`, `sc_09`, `sc_10` (×4), `sc_15` (`05:50`), `sc_17`, `sc_18` (×2), `sc_19` (×4).
- **Preuve visuelle vérifiée (`qa/v12_proof_5m50_no_ghost.jpg`) :** **`1.000000` (lac doré, Lili nette unique) → `1.166667` (prairie verte, Lili nette unique) — 0 fantôme.**

---

## 4. Les 13 Plans Héros `MiniMax H3 non-turbo` (20 étapes, `v11_cel_restore`)

| Scène | Plan | Statut & qualité inspectée |
|---|---|---|
| `sc_05–06` | `minimax_poppy_fly`, `react`, `land`, `forage`, `takeoff` (5 plans) | **Validés** (V11 conservés, identité 100 %, parallaxe & envol arc-en-ciel) |
| `sc_09` | `minimax_v12_roses_scent.mp4` (`762,2 s`, `0,75 Mo`) | **Validé** (pétales roses flottants + yeux fermés de bonheur devant la confiture de roses) |
| `sc_10` | `minimax_v12_sunflower_listen.mp4` (`756,5 s`, `0,58 Mo`) + `minimax_v12_sunflower_talk.mp4` (`766,6 s`, `0,53 Mo`) | **Validés** (rire chaleureux du vieux tournesol aux yeux plissés, pétales ondulants, écoute attentive de Lili) |
| `sc_12` | `minimax_v12_picnic_alive.mp4` (`767,0 s`, `0,51 Mo`) | **Validé** (oiseau bleu sautillant, lapin clignant des yeux/oreilles, poussin, coccinelle, Lili joyeuse) |
| `sc_13` | `minimax_tired_approach`, `listen`, `awaken` (3 plans) | **Validés** (7 plans `A→G` continus, zéro téléportation, vrai redressement organique de la tige) |
| `sc_16` | `minimax_v12_sunset_sleep.mp4` (`761,8 s`, `0,32 Mo`) | **Validé** (Lili se blottit dans la fleur rose, plie ses ailes et s'endort paisiblement) |

---

## 5. Statut Honnête & Validation Finale

- **Terminé et vérifié (technique + planches visuelles + écoute des essais vocaux) :** `Bible_Artistique_V12.md`, `Test_Narratrice_Accent_Parisien_V12.wav`, 3 pilotes V12, `V12_Master` (`714,87 Mo`), `V12_Partage` (`278,93 Mo`), preuve anti-fantôme `05:50`, `qa_v12_report.json` (`overall_pass = true`).
- **En attente de validation humaine :** visionnage et écoute intégrale en temps réel du `Master` ou `Partage` V12.
- **Améliorations possibles futures (V13) :** étendre `MiniMax H3 non-turbo` à `sc_01`, `sc_02`, `sc_07` (tulipes), `sc_08` (marguerites), `sc_15` (papillon violet), `sc_18` (lanterne sans médaillons plats) et `sc_20` (retour ruches).
