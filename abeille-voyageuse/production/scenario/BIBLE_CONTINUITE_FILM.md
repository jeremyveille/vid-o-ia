# BIBLE DE CONTINUITÉ CINÉMATOGRAPHIQUE — *L'ABEILLE VOYAGEUSE* (V6)

> **Version :** 6.0 (Long-métrage 2D animé complet : Scènes 01–20 + Générique officiel)  
> **Format maître :** 1920×1080 (16:9), **30 FPS constants (CFR)**, H.264 High `yuv420p` (`bt709`), AAC 48 kHz stéréo (`-16.0 LUFS ± 1.5 LU`, `TP <= -1.0 dBTP`).  
> **Source canonique :** `C:\Users\jerem\Downloads\l'Abeille Voyageuse....pdf` (15 pages intégrales) & `production/scenario/DECOUPAGE_20_SCENES_FINAL.json`.

---

## 1. Proportions, Échelles & Règle de Verrouillage Visuel

### 1.1 Identité canonique de Lili (Échelle de référence = `1.00`)
- **Silhouette chibi** : ~2 têtes de haut, ratio tête / abdomen ≈ `1.15 : 1`.
- **Visage immuable (`eyes_visible: true`)** : grands yeux brun ambré foncé avec double reflet blanc net, cils courbes, sourcils fins, joues rosées avec petits traits blancs. **Zéro remplacement géométrique** (aucun ovale PIL/OpenCV sur le visage).
- **Éléments permanents** :
  - Pelage jaune miel (`#F6C84C`) à 2–3 rayures brun velours (`#342318`).
  - Collerette duveteuse crème (`#F4E9CF`).
  - Chapeau de paille tressé (`#DFB062`) à ruban et fleur rose (`#EA8CA8`) **sur le côté droit du chapeau** (attention à ne jamais symétriser par miroir un sprite asymétrique : utiliser les vues dédiées `three_quarter_l`, `profile_l`, `three_quarter_back_l`).
  - Deux antennes fines courbées brun foncé, animées en chevauchement (`Spring1D`).
  - Ailes translucides opalescentes (`#DCEBF7`, double paire supérieure + inférieure) animées à fréquences musicales non-aliasées (`3.2–6.4 Hz`) + voile de flou directionnel lors des battements descendants.
  - Sac à dos cuir noisette (`#7B4E2D`) à boucle laiton sur le dos.
- **Exception vestimentaire unique** :
  - **Scène 19 — Séquence Hiver (BD p. 13)** : le chapeau de paille est remplacé **uniquement pendant le plan neigeux** par le **bonnet bleu en laine tricotée** et une écharpe bleue assortie (`variant="winter_bonnet"`). Le visage, les yeux, les rayures, le sac et les proportions restent verrouillés à 100 %. Dès le plan final de la Scène 19 dans les coquelicots, le chapeau de paille fleuri est restauré.

### 1.2 Accessoires contextuels & Continuité des objets
| Objet | Scènes où il apparaît | Règle de continuité |
|---|---|---|
| **Panier de pollen tressé** | Scènes 02 (départ), 06 (remplissage coquelicots), 13–14 (distribution aux fleurs fatiguées), 19 (printemps/automne) | Vide au départ de la Scène 06 ; se remplit visiblement d'or (`pollen_fill: 0.0 -> 1.0`) au Plan 6 du Pilote V6 ; plein au début des Scènes 13–14. |
| **Carte froissée de voyage** | Scènes 02 (table), 11 (cascade), 18 (vol crépusculaire + nature morte p. 12) | Toujours tenue à deux pattes ou posée à côté du chapeau et du pot de miel en nature morte. |
| **Pot de miel doré** | Scènes 02 (table), 12 (pique-nique), 16 (goutte de miel sur pétale rose), 18 (nature morte *Miel de fleurs*) | Verre transparent ambré, étiquette beige lisible. |
| **Lanterne dorée** | Scène 18 (vol nocturne sous la pleine lune) | Tenue par la patte avant ; oscille comme un pendule amorti en fonction de l'accélération de Lili et diffuse un halo chaud radial (`#FFD066`). |

### 1.3 Échelles relatives du casting secondaire (Lili = `1.00`)
| Personnage | Échelle | États d'expression requis |
|---|---:|---|
| `bee_friend` (abeille amie) | `0.62` | Neutre / vol joyeux |
| `butterfly_orange` | `0.58` | Vol 2 phases |
| `butterfly_purple` (papillon perdu) | `0.78` | Triste/larmes (`closed`/`talk`) -> joyeux |
| `coccinelle` | `0.30` | Pose fixe / pattes |
| `poussin` | `0.75` | `closed` / `talk` / `blink` |
| `oiseau_bleu` | `0.90` | `closed` / `talk` / `blink` |
| `ecureuil` (automne) | `1.40` | `closed` / `blink` |
| `lapin` (pique-nique) | `1.50` | `closed` / `talk` / `blink` |
| `tulipes` / `marguerites` / `roses` / `fleur_rose` / `coquelicots` | `1.70–2.40` | `closed` / `talk` / `blink` (+ état fatigué vs éveillé pour `fleur_rose` et `marguerites`) |
| `vieux_tournesol` | `4.50` | `closed` / `talk` (lunettes rondes + moustache blanche obligatoires) |

---

## 2. Progression Chromatique, Heures du Jour & Saisons

Le film suit un arc lumineux continu du lever du jour à la nuit étoilée, suivi du cycle poétique des quatre saisons :

1. **Aube & Matin frais (Scènes 01–04, 08h00–11h30)** :
   - Ciel azur pâle (`#7EB8E2`), brume rosée-dorée matinale, verts tendres (`#6EA64B`), rayons solaires obliques dans la maison-ruche puis reflets argentés sur la rivière et la fontaine.
2. **Zénith & Plein Soleil (Scènes 05–10, 12h30–16h45)** :
   - Saturation chaleureuse des coquelicots (`#D93B30`), tulipes multicolores, marguerites pastel, roseraie perlée de rosée, et contre-jour d'or majestueux autour du Vieux Tournesol.
3. **Après-midi d'or & Compassion (Scènes 11–15, 17h00–18h30)** :
   - Éclat irisé de la cascade, nappe chaude du pique-nique, lumière douce puis pluie d'or magique (`#FFE373`) réveillant la fleur rose et les marguerites, lueur ambrée pour le retour du papillon violet.
4. **Coucher de soleil & Crépuscule (Scènes 16–17, 19h30–20h00)** :
   - Ambre, corail et lilas (`#F29F58`, `#C95D63`), soleil bas derrière le grand pétale rose, arc-en-ciel doré et cœur rouge des coquelicots.
5. **Nuit Étoilée (Scène 18, 22h00)** :
   - Indigo velours (`#1F2D59`), pleine lune nacrée, étoile filante, 3 médaillons dorés en suspension et halo chaud de la lanterne (`#FFD066`).
6. **Cycle des Quatre Saisons (Scène 19)** :
   - Printemps (rose cerisier pastel) -> Été (turquoise marin & soleil éclatant) -> Automne (cuivre, ambre & feuilles rousses) -> Hiver (bleu glacier, neige blanche & lumière chaude des ruches) -> Retour au coucher doré des coquelicots.
7. **Épilogue & Générique (Scène 20 + Générique)** :
   - Coucher de soleil d'or apaisé traçant un cœur lumineux, glissant vers la nuit étoilée et le parchemin crème officiel de la BD p. 15.

---

## 3. Directions d'Écran & Raccord des Mouvements (Règle des 180°)

- **Sens de voyage principal (L'Aventure)** : **Gauche → Droite (`G→D`)** tout au long de la progression vers l'extérieur (Scènes 01 à 11 : ruches -> porte -> collines -> fontaine -> Pilote V6 coquelicots -> tulipes -> marguerites -> roses -> tournesol -> cascade).
- **Retours & Rencontres en face-à-face** :
  - Lors des dialogues (coquelicots, tulipes, marguerites, Vieux Tournesol, fleur rose, papillon violet), Lili occupe le tiers gauche en regardant vers la droite (`three_quarter_r`), et l'interlocuteur occupe le tiers droit en regardant vers la gauche.
  - Exception volontaire : lors du guidage du papillon perdu (Scène 15 plan 2), Lili mène le trajet **Droite → Gauche** (ou en diagonale vers la vallée retrouvée) et jette des coups d'œil en arrière (`three_quarter_l`) pour rassurer le papillon.
- **Plans contemplatifs de dos (`back`)** :
  - Scène 01 (rêve devant les collines), Scène 16 (assise de dos sur le grand pétale rose au coucher de soleil), Scène 18 (assise de dos devant la rivière nocturne sous la lune) — créent une respiration Ghibli en invitant le spectateur à regarder le monde *avec* Lili.
- **Intégration sans duplication du Pilote V6** :
  - **Scène 05** = `Pilote V6` Plans 1–4 (`sc_05_raw.mp4`) ; entrée cadre G→D depuis la fontaine (Scène 04), sortie en immersion au cœur des coquelicots.
  - **Scène 06** = `Pilote V6` Plans 5–7 (`sc_06_raw.mp4`) ; dialogue puis atterrissage/butinage validé au Test 5s puis envol vers les tulipes (Scène 07). Aucun autre plan du film ne répète cette découverte ou ce butinage des coquelicots.

---

## 4. Arc Émotionnel, Jeu d'Acteur & Cadence 1s/2s/3s

- **Cadence hybride stricte à 30 FPS constants** :
  - *En continu (`On 1s`, 30 Hz)* : trajectoires Hermite $C^2$, caméra multiplan, ailes (`3.2–6.4 Hz` + voile de flou), clignements nets opaques (2f fermeture / 2f tenu / 3f ouverture), inertie secondaire (`Spring1D`) des antennes, du chapeau, de la fleur, du sac, du panier et de la lanterne.
  - *Poses d'acting (`On 2s` / `On 3s`)* : changements d'expression corporelle, inclinaisons de tête, gestes de pattes, puisage de pollen, rires et visèmes de bouche (jamais de robotisme continu sur les poses de jeu).
- **Courbe émotionnelle du récit** :
  1. *Curiosité & Élan* (Scènes 01–04)
  2. *Émerveillement & Éveil sensoriel* (Scènes 05–06 — Pilote V6)
  3. *Comédie & Tendresse* (Scènes 07–09 — Tulipes, Marguerites, Roses)
  4. *Sagesse & Camaraderie* (Scènes 10–12 — Vieux Tournesol, Cascade, Pique-nique)
  5. *Compassion & Générosité* (Scènes 13–15 — Fleur rose, Marguerites, Papillon perdu)
  6. *Plénitude & Poésie intérieure* (Scènes 16–18 — Pétale couchant, Secret des coquelicots, Nuit étoilée & 3 médaillons)
  7. *Pérennité & Joie partagée* (Scène 19–20 + Générique — Quatre saisons, Cœur d'or, Morale & Crédits p. 15)

---

## 5. Continuité Musicale & Design Sonore

- **Thème d'ouverture** : `opening_final_48k.wav` (Sol majeur, 112 BPM — flûte, harpe, célesta) ouvre la Scène 01 puis cède en douceur au thème de prairie (`bgm_meadow.mp3`) sous la narration.
- **Motif de prairie & exploration** : `bgm_meadow.mp3` modulé dynamiquement (`ducking` doux `-6 dB` sous les voix) avec nappes contextuelles :
  - *Matin / Prairie* : oiseaux, brise légère, bourdonnement doux.
  - *Eau* : fontaine (Scène 04), cascade (Scène 11), ruisseau (Scènes 13–14), mer estivale (Scène 19).
  - *Magie du pollen & émerveillement* : carillon harpe/célesta (`chime_magic`, Scènes 05–06, 13–14, 17–18).
  - *Soir / Nuit* : grillons discrets, carillon stellaire, léger cliquetis de lanterne (Scènes 16–18).
  - *Saisons* : vagues d'été, feuilles d'automne, vent neigeux doux (Scène 19).
- **Thème final & Générique** : `ending_final_48k.wav` (Fa majeur, 84 BPM) entre en Scène 20 sur la morale finale et porte tout le Générique officiel jusqu'à l'extinction musicale naturelle.
- **Voix canoniques** :
  - *Lili* : enfantine, vive, chaleureuse (`01_lili_pollen_magique_qwen3_vd.wav`, `02_lili_coquelicots_emerveillement_qwen3_vd.wav` + répliques Qwen3-TTS 1.7B VoiceDesign).
  - *Narratrice* : conteuse douce et posée (`04_narratrice_conte_prairie_qwen3_vd.wav` + extensions Qwen3-TTS).
  - *Vieux Tournesol* : grave, paternel, bienveillant (`03_vieux_tournesol_sagesse_qwen3_vd.wav`).
  - *Fleurs / Amis / Papillon* : `05_fleurs_merci_chatterbox23l_v3.wav`, `fleurs_bienvenue_48k.wav`, plus prises locales Qwen3-TTS / ChatterBox 23-Lang (`device="cpu"`).
