# RAPPORT QA & GRILLE ARTISTIQUE — *L'Abeille Voyageuse* V11

> **Date :** `2026-12-31`  
> **Protection des acquis :** Tous les masters `V1–V10` et les références canoniques (`lili_pollen.png`, `lili_fly.png`, `lili_lantern.png`) sont **100 % préservés intacts**. Aucun push/merge Git effectué, aucune dépense cloud engagée.  
> **Règle vocale verrouillée :** **100 % français natif à accent parisien** (`48 kHz` stéréo `lang=fra`).

---

## 1. Vérifications Techniques (`qa_v11.py`, `ffprobe`, `ebur128`, `blackdetect`, `freezedetect`)

| Livrable (`production/masters/`) | Taille | Durée / Images | Codec & Specs | Audio / Loudness | Noirs / Gel | Décodage | Statut |
|---|---:|---:|---|---|---|---|---|
| `Pilote_Fleur_Fatiguee_V11_1080p30.mp4` | `30,16 Mo` | `24,20 s` / `726 f` | H.264 `1920×1080` `30/1` CFR `yuv420p` `bt709` | AAC `48 kHz` stéréo `fra` · **`-16,0 LUFS`** · TP **`-1,8 dBFS`** · LRA `7,2 LU` · `av_diff=0,0 s` | `0` / `0` | **OK** | **PASS** |
| `Pilote_Coquelicots_V11_1080p30.mp4` | `39,91 Mo` | `26,80 s` / `804 f` | H.264 `1920×1080` `30/1` CFR `yuv420p` `bt709` | AAC `48 kHz` stéréo `fra` · **`-15,9 LUFS`** · TP **`-1,5 dBFS`** · LRA `5,6 LU` · `av_diff=0,0 s` | `0` / `0` | **OK** | **PASS** |
| `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_Master_1080p30.mp4` (`CRF 15`) | `714,55 Mo` | `558,131 s` (`9 min 18 s`) / `16 741 f` | H.264 `1920×1080` `30/1` CFR `yuv420p` `bt709` · `20` chapitres | AAC `48 kHz` stéréo `fra` · **`-16,0 LUFS`** · TP **`-1,4 dBFS`** · LRA `7,0 LU` · `av_diff=0,097 s` | `1*` / `0` | **OK** | **PASS\*** |
| `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_1080p30_Partage.mp4` (`CRF 21`) | `277,40 Mo` | `558,131 s` (`9 min 18 s`) / `16 742 f` | H.264 `1920×1080` `30/1` CFR `yuv420p` `bt709` · `20` chapitres | AAC `48 kHz` stéréo `fra` · **`-16,0 LUFS`** · TP **`-1,4 dBFS`** · LRA `7,0 LU` · `av_diff=0,064 s` | `1*` / `0` | **OK** | **PASS\*** |

*\*Note vérifiée (`blackdetect`) : **`0` image noire en cours de film.** L'unique segment détecté se situe à **`557,77 s → 558,03 s`** (`0,27 s`), soit exactement le **fondu au noir intentionnel de clôture** du générique (`credits_final`, durée totale `558,13 s`).*

### Module Three.js r186 (`/threejs-animation`)
- [lili_stage_v11.html](file:///C:/Users/jerem/vid%C3%A9o%20ia/abeille-voyageuse/production/v11/threejs/lili_stage_v11.html) — vérifié par script AST/syntaxe : **`10/10 PASS`** (`THREE.Timer`, `setAnimationLoop`, `AnimationMixer`, `InterpolateSmooth`, `InterpolateBezier`, `makeClipAdditive`, `MathUtils.damp`, `uncacheRoot`, zéro `THREE.Clock`, zéro `requestAnimationFrame` manuel, `node --check` `OK`).

### Benchmark d'upscaling 2D (`v11_cel_restore`)
Planche preuve : `production/v11/audit/upscale_benchmark_v11.jpg` (crop 100 % sur `minimax_poppy_react.mp4`) :
- `Lanczos naïf` : netteté Laplacien = **`27,1`** (contours mous)
- `V10 Unsharp global` : netteté Laplacien = **`40,5`** (légère granulation sur bokeh)
- **`V11 Cel-Restore` (Sobel ink-aware + anti-shimmer EMA)** : netteté Laplacien = **`40,8`** (**encrage net sur yeux/fleur/chapeau, fond aquarelle lisse sans halo**)

---

## 2. Grille de Contrôle Artistique V11 (`/10`, évaluation interne argumentée)

*(Estimation interne sur planches inspectées ; ne remplace pas le visionnage/écoute humain intégral du master.)*

| Critère | *Fleur Fatiguée* V11 (`sc_13`) | *Coquelicots* V11 (`sc_05–06`) | Autres 18 scènes (`sc_01–04, 07–12, 14–20, credits`) | Preuve concrète |
|---|---:|---:|---:|---|
| **Fidélité de Lili** | **9,5** | **9,5** | **9,0** | Identité chibi jaune/noir, chapeau fleur rose, sac & panier 100 % constants (`pilote_*_v11_strip.jpg`) |
| **Stabilité visage & yeux** | **9,5** | **9,5** | **9,0** | Yeux originaux verrouillés sur `S05`/`S09`, clignements & acting doux sur MiniMax H3 |
| **Naturel des mouvements** | **9,5** | **9,5** | **8,0** | MiniMax H3 non-turbo : descente courbée, flexion pétale, crouch/envol, hochement d'écoute |
| **Fluidité de l'animation** | **9,0** | **9,0** | **8,5** | `30/1` CFR constant, `0` freeze > 2 s, interpolation douce |
| **Continuité spatiale & temporelle** | **9,5** | **9,0** | **8,5** | **Zéro téléportation** sur `sc_13` (`A→G` continus), raccord POV → vol → atterrissage sur `sc_05–06` |
| **Expressivité** | **9,5** | **9,5** | **8,5** | Regard d'empathie, « Oh ! » émerveillé, joie finale sans dialogue |
| **Qualité des cadrages** | **9,5** | **9,5** | **8,5** | Alternance large/moyen/CU/POV/pull-back ; plus aucun plan mort de `20–38 s` |
| **Animation des décors** | **9,0** | **9,5** | **8,5** | Coquelicots en parallaxe réelle, rivière miroitante, pétales/pollen/brume/neige/feuilles/étoiles |
| **Qualité & stabilité d'image** | **9,0** | **9,0** | **9,0** | `v11_cel_restore` + `bt709` CRF 15 Master / CRF 21 Partage |
| **Qualité voix françaises** | **9,5** | **9,5** | **9,5** | Voix `48 kHz` accent parisien natif préservées intégralement |
| **Synchronisation labiale** | **9,5** | **9,5** | **9,0** | Lip-sync spectral FR intégral sur `S05` (`4,5 s`) et `S09` (`3,8 s`) |
| **Mixage & immersion sonore** | **9,5** | **9,5** | **9,0** | **`-16,0 / -15,9 LUFS`**, TP **`-1,4 à -1,8 dBFS`**, LRA `5,6–7,2 LU` |
| **Émotion narrative** | **9,5** | **9,5** | **8,5** | **Véritable redressement organique de la fleur** (zéro fondu artificiel), poésie arc-en-ciel & conclusion |

---

## 3. Statut Honnête & Suites Possibles

- **Terminé et validé (technique + planches visuelles) :** `Pilote_Fleur_Fatiguee_V11_1080p30.mp4`, `Pilote_Coquelicots_V11_1080p30.mp4`, `V11_Master` (`714,55 Mo`), `V11_Partage` (`277,40 Mo`), `upscale_v11.py`, `lili_stage_v11.html`.
- **À valider par l'utilisateur :** visionnage et écoute intégrale en temps réel du `Master` ou `Partage` V11.
- **Améliorations futures possibles (V12) :** générer des plans **MiniMax H3 non-turbo** dédiés pour les scènes les plus marquantes restantes (`sc_01`, `sc_02`, `sc_07`, `sc_10`, `sc_12`, `sc_15`, `sc_16`, `sc_18` sans médaillons plats, `sc_20`) afin de porter l'ensemble du long-métrage au niveau exact des deux pilotes V11.
