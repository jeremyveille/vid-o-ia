# RAPPORT FINAL & COMPARATIF V6 / V7 — FILM COMPLET (21 SCÈNES)

> **Date :** 27/12/2026  
> **Master V6 préservé intact :** `production/masters/L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6.mp4` (`1 786,96 Mo`, `568,933 s`, `17 068` images) + `V6_Partage` (`336,81 Mo`)  
> **Nouveau Master V7 Cinéma d'Animation 2D :** `production/masters/L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V7_1080p30.mp4` (**`715,93 Mo`**, **`565,033 s` / `9 min 25,03 s`**, **`16 951` images**, `21` chapitres MP4)

---

## 1. Vérifications techniques (`qa_full_film_v7_report.json`)

| Critère | Master V6 | Master V7 Cinéma 2D | Statut |
|---|---:|---:|---|
| Résolution & ratio | 1920×1080 (16:9) | **1920×1080 (16:9)** | PASS |
| Fréquence | 30/1 FPS CFR | **30/1 FPS CFR (`avg=30/1`)** | PASS |
| Codec / espace couleur | H.264 `yuv420p` `bt709` | **H.264 High L4.1 `yuv420p` `bt709`** | PASS |
| Audio | AAC 48 kHz stéréo | **AAC 48 kHz stéréo (`lang=fra`)** | PASS |
| Décalage A/V | `0,000 s` | **`0,0213 s` (< 1 image)** | PASS |
| Décodage intégral FFmpeg | OK | **`decode_ok = true` (0 erreur)** | PASS |
| Loudness intégré (EBU R128) | `-16,0 LUFS` | **`-16,0 LUFS`** | PASS |
| Dynamique LRA | `11,7 LU` | **`9,7 LU`** | PASS |
| True Peak | `-1,1 dBFS` | **`-0,9 dBFS`** | PASS |
| Chapitrage MP4 | 21 chapitres | **21 chapitres recalculés** | PASS |
| Poids du master | `1 786,96 Mo` | **`715,93 Mo`** | PASS |
| Sous-titres incrustés | Aucun | **Aucun** | PASS |
| Pixel-lock Lili (`hat` / `eyes`) | Verrouillé | **`0,000000` / `0,000000`** | PASS |

---

## 2. Preuves visuelles inspectées (`production/v7/qa/`)

- **Comparatif avant/après film complet :** `COMPARATIF_FILM_COMPLET_V6_VS_V7.jpg` (8 scènes majeures côte à côte)
- **Planches intégrales 21 scènes V7 :** `full_film_v7_part1.jpg` (`SC01–11`) & `full_film_v7_part2.jpg` (`SC12–21`)
- **Pilote V7 (SC05–06) & correction panier P6 :** `COMPARATIF_V6_VS_V7_PLANS.jpg`, `strip_v7_p3_wonder.jpg`, `strip_v7_p5a_visemes.jpg`, `strip_v7_p6_fixed.jpg`
- **Planche canonique & Storyboard :** `PLANCHE_CANONIQUE_LILI_V7.jpg`, `STORYBOARD_PILOTE_V7_SC05_06.jpg`

---

## 3. Synthèse des améliorations démontrées sur les 21 scènes

1. **Direction artistique épurée (fin des effets synthétiques)** : suppression totale des rayons blancs radiaux `draw_sunbeams()` et des fleurs procédurales plates sur **l’intégralité des 21 scènes**. Les décors peints Studio Ghibli respirent grâce aux vagues de vent organiques, aux nuages dérivants doux, aux reflets d’eau, aux hirondelles et à une halation/grain 35 mm pondérés.
2. **Intégration lumineuse contextuelle de Lili (fin de l’effet autocollant)** : palettes `LIGHT_DAWN`, `LIGHT_ATELIER`, `LIGHT_MORNING_HILLS`, `LIGHT_FOUNTAIN_SHADE`, `LIGHT_POPPY_DAY`, `LIGHT_POPPY_CLOSEUP`, `LIGHT_WATERFALL_MIST`, `LIGHT_GOLDEN_HOUR`, `LIGHT_AUTUMN`, `LIGHT_WINTER`, `LIGHT_NIGHT_MOON` et `LIGHT_NIGHT_LANTERN` (avec véritable halo de bougie éclairant la scène nocturne `SC18`).
3. **Continuité narrative & découpage cinématographique** :
   - Suppression du retour erroné à la maison-arbre en `SC03` et `SC05 P1`.
   - `SC02` : Lili posée sur la table en bois avec ombre de contact lisant sa vraie carte (`read_map`).
   - `SC05–SC06` : intégration directe sans duplication du pilote V7 validé (vrai bokeh, occultation réelle au premier plan, champ-contrechamp dialogue, atterrissage/butinage sur le **vrai coquelicot peint de `ghibli_bg_08.png`** avec **panier présent en continu**).
   - `SC09` : nouveau gros plan intime où Lili ferme les yeux pour savourer le parfum des roses.
   - `SC10` : vrai champ-contrechamp cinéma avec le Vieux Tournesol.
   - `SC11` : vraie pose `read_map` et ambiance brumeuse bleutée devant la cascade.
   - `SC13–SC14` : éveil progressif localisé par onde dorée (plus naturel que le fondu global V6).
   - `SC16` : véritable pose `sleep` blottie dans le pétale au coucher du soleil.
   - `SC19` : transitions saisonnières cohérentes avec `winter_bonnet` sur le plan neige uniquement.
   - `SC21` : refonte complète du générique (ciel nocturne animé, dégradé indigo doux, typographie serif or/ivoire masquée proprement sans boîte beige opaque ni texte rogné, Lili nocturne harmonisée).
4. **Animation & lip-sync** : poses canoniques détourées sans couture (artefact blanc neutralisé sur `full_closed`/`full_blink`), ailes séparées et animées indépendamment avec léger déphasage, clignement opaque naturel, **8 visèmes français spectraux** pilotés par analyse FFT des 50 voix WAV locales validées, spatialisation stéréo G/D.

---

## 4. Points d’attention honnêtes & pistes d’amélioration optionnelles

- **Écoute humaine intégrale temps réel** : les niveaux (`-16,0 LUFS`, `LRA 9,7 LU`, `TP -0,9 dBFS`) et la synchro A/V (`0,021 s`) sont validés objectivement ; un visionnage humain complet avec casque/enceintes reste recommandé.
- **Ondulation localisée `SC13–SC14`** : durant ~0,4 s de transition « fanée → éveillée », la frontière de l’onde dorée reste visible entre les deux planches peintes (nettement préférable au double fantôme V6 ; une passe ultérieure avec poses intermédiaires générées via ComfyUI Desktop lorsqu’il sera actif pourra encore la sublimer).
- **Préservation Git & masters** : aucun push/merge Git effectué, aucun master V1–V6 modifié ou supprimé.
