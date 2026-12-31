# BIBLE ARTISTIQUE & TECHNIQUE V12 — *L'Abeille Voyageuse*

> **Date :** `2026-12-31`  
> **Objectif V12 :** Passer d'une édition hybride techniquement solide (V11) à une **œuvre d'animation 2D cinématographique cohérente**, vivante, poétique, fidèle à Lili et dotée d'une **narratrice française parisienne exemplaire**.  
> **Sources d'étude (principes uniquement, zéro copie) :** *Le Château ambulant* (silences, gestes quotidiens, composition, profondeur), *Kiki la petite sorcière* (vol, inertie, équilibre, freinage), *Mon voisin Totoro* (vent, végétation, simplicité expressive), *Arrietty* (échelle miniature, premiers plans végétaux, immersion sonore).

---

## 1. Identité absolue & canonique de Lili

**Références officielles exclusives :**
- `assets/actors/lili_pollen.png`
- `assets/actors/lili_fly.png`
- `assets/actors/lili_lantern.png`
- Variantes HD rig validées (`production/v8/assets/variants_rig/` : `fly`, `forage_reach`, `hold_lantern`, `hug_poppy`, `landing_prep`, `laugh`, `read_map`, `sleep`, `winter_bonnet`).

| Attribut | Règle verrouillée | Interdit absolu |
|---|---|---|
| **Morphologie** | Petite abeille chibi ronde, rayée jaune miel & brun-noir doux | Petite fille humaine déguisée, membres allongés humains |
| **Visage & yeux** | Grands yeux bruns brillants originaux (reflet chaud unique), petit sourire tendre | Yeux génériques manga, déformation ou plissement incohérent entre plans |
| **Tête & cou** | Collerette crème duveteuse, 2 antennes noires courbées expressives | Cheveux humains, oreilles humaines |
| **Coiffure & accessoires** | Chapeau de paille avec fleur rose à 5 pétales (`winter_bonnet` **strictement** sur plan neige `sc_19`), sac à dos cuir marron, panier en osier quand la scène le justifie | Disparition/apparition arbitraire des accessoires entre 2 images |
| **Ailes** | 2 ailes translucides bleu-blanc nacré (flou doux selon régime de vol) | Ailes rigides plastiques ou opaques |

---

## 2. Expressions canoniques, postures & gestuelle (12 principes)

Chaque action importante suit le cycle : **Anticipation → Mouvement principal → Réaction secondaire (chapeau/antennes/sac/panier) → Amortissement → Retour au repos**.

- **Régimes d'ailes :** `fast` (envol/croisière), `glide` (vol plané miyazakien), `brake` (freinage ample avant contact), `clap` (battement explosif de décollage), `gentle` (surplace calme d'écoute), `rest` (posée, micro-tressaillements).
- **Écoute active (*Ma*) :** pendant qu'un autre personnage parle (Fleur fatiguée, Vieux Tournesol, Tulipes, Papillon), Lili ne reste jamais gelée : clignement calme (`2f/2f/3f`), légère inclinaison de tête, réaction des antennes, inhalation pré-parole (`pre_speech_inhale`).
- **Poses clés de référence :** Face (dialogue chaleureux), Trois-quarts G/D (écoute & vol), Profil G/D (travelling aérien), Dos (uniquement pour départ/découverte motivée), Pose assise/pelotonnée (repos & butinage).

---

## 3. Palette, éclairage & harmonisation visuelle

- **Aube / Prairie (`sc_01–04, 07–08, 12, 14`) :** verts sauge/mousse, jaune soleil matinal `#FFD95A`, ciel azur pastel, poussière dorée douce.
- **Coquelicots (`sc_05–06, 17`) :** rouge vermillon velours, cœur charbon/or, contre-jour ambré chaud, bokeh crémeux.
- **Roses & Tournesol (`sc_09–10`) :** rose confiture chaleureux, or tournesol `#F2B830`, lumière rasante douce d'après-midi.
- **Coucher de soleil (`sc_15–16`) :** pêche/ambre/or rosé, reflets miroir sur l'eau calme, transitions **nettes motivées** (interdiction absolue des fondus dédoublant Lili).
- **Nuit & Générique (`sc_18, credits_final`) :** bleu nuit velouté, halo lanterne miel chaud `#FFD272`, étoiles scintillantes subtiles.
- **Quatre saisons (`sc_19`) :** pétales cerisiers (printemps) → pollen doré (été) → feuilles ambrées (automne) → flocons doux (hiver).
- **Pipeline d'upscaling & homogénéité :** `v11_cel_restore` (dénoising bilatéral + Lanczos 2 passes + netteté d'encrage Sobel masquée + stabilisation temporelle EMA) + encodage `bt709 yuv420p` homogène (`CRF 15` Master / `CRF 21` Partage).

---

## 4. Langage cinématographique & règles de continuité

- Alterner consciemment : **plan général d'établissement → plan moyen de trajet → gros plan émotionnel → champ/contrechamp d'écoute → plan macro plante → élargissement contemplatif (*Ma*)**.
- **Règle anti-fantôme V12 (suite à l'audit `05:50` V11) :** **aucun fondu enchaîné interne** ne doit superposer deux silhouettes translucides de Lili dans le même plan. Tout changement de décor passe par un **raccord franc motivé** (regard, direction de vol, sortie de champ) ou une coupe d'action.
- **Zéro zoom automatique mécanique** : chaque mouvement d'appareil (Hermite C1, push-in lent, travelling, pull-back) est motivé par une émotion ou un déplacement.

---

## 5. Identité vocale & sonore (NON NÉGOCIABLE)

- **Narratrice :** femme adulte native de **France métropolitaine, accent parisien naturel, contemporain et non caricatural**, timbre chaleureux, doux et expressif de comédienne de conte.
  - Référence prioritaire validée à l'écoute : **`tts-audio-suite-studio/outputs_abeille_voyageuse/04_narratrice_conte_prairie_qwen3_vd.wav`**.
  - **Audit comparatif V12 :** `tts_s01_narratrice_1.wav` est identique à la référence claire et lumineuse ; `tts_s13_narratrice_1.wav` est légèrement plus feutré/grave — **test comparatif V12 (`Test_Narratrice_Accent_Parisien_V12.wav`) obligatoire avant toute régénération.**
- **Vieux Tournesol :** `tts_s10_tournesol_1.wav` / `03_vieux_tournesol_sagesse_qwen3_vd.wav` — voix grave, paternelle, posée et sage (**validée à l'écoute, préservée**).
- **Lili & autres personnages :** voix françaises natives déjà validées préservées intégralement.
- **Cible mixage :** `48 kHz` stéréo `lang=fra`, **`-16,0 LUFS`** intégrés, **True Peak `<= -1,0 dBTP`**, ducking musical doux, lip-sync spectral calé sur les phonèmes français.
