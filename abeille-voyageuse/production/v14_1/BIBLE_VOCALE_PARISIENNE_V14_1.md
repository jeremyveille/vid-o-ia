# BIBLE VOCALE FRANÇAISE PARISIENNE — *L'Abeille Voyageuse* V14.1

> **Objectif absolu :** 100 % des voix interprétées en **français natif de France métropolitaine**, prononciation **parisienne contemporaine, naturelle, spontanée et non caricaturale**, **ET une identité vocale 100 % identique et verrouillée pour chaque personnage tout au long du film.**  
> **Architecture de verrouillage en 2 étapes (zéro dérive de timbre) :**  
> 1. **Étape A — Casting (`Qwen3-TTS 1.7B VoiceDesign`, déjà installé)** : créer **1 référence maître approuvée** (*anchor WAV* 48 kHz) par personnage à partir d'essais comparatifs écoutés.  
> 2. **Étape B — Production intégrale (`Qwen3-TTS Base 1.7B — Voice Clone`, GPU ROCm RX 6700 XT, Apache 2.0)** : **cloner strictement la référence maître unique** de chaque personnage (`reference_audio` + `reference_text`) pour **100 % de ses répliques**, y compris lors des changements d'émotion (ex. : *Fleur fatiguée* faible → soulagée → joyeuse). *(Le mode `VoiceDesign` seul avec `seed` ne garantit pas un timbre parfaitement identique d'une phrase à l'autre.)*  
> *(Note benchmark vérifiée : `ChatterBox Official 23-Lang v3` impose `device="cpu"` sous ROCm pour éviter le crash MIOpen et dépasse >17 min/réplique. `Qwen3-TTS Base 1.7B Voice Clone` est disponible nativement dans `Qwen3TTSEngineNode`, nécessite seulement le téléchargement de ses poids ~3,6 Go Apache 2.0 après votre accord — aucune dépense.)*  
> **Règle de validation :** l'ASR seul ne valide jamais un accent. Chaque échantillon est **écouté directement** avant sélection, puis soumis à la **validation humaine** avant toute régénération intégrale des 67 répliques du film.

---

## 1. Rôles principaux (RÉFÉRENCES MAÎTRES VERROUILLÉES — validation utilisateur 02/01/2027)

### Narratrice — Conteuse professionnelle ✅ VERROUILLÉE : `narratrice_essai_3.wav`
- **Référence maître unique :** `production/v14_1/audio_samples/locked_anchors/anchor_narratrice_v141.wav` (copie de `narratrice_essai_3.wav`, seed `14131`, `10,14 s`, `48 kHz` stéréo).
- **Profil :** Femme adulte ~34–38 ans, française native de Paris, timbre chaud, enveloppant, doux et intime.
- **Diction :** Articulation limpide, R uvulaire parisien naturel, voyelles nasales exactes (`an`, `on`, `in`, `un`), liaisons élégantes sans affectation théâtrale, respirations discrètes.
- **Rythme :** Posé, poétique, rassurant, adapté à un long-métrage familial d'animation.

### Lili — Héroïne curieuse et tendre ✅ VERROUILLÉE : `lili_essai_2.wav`
- **Référence maître unique :** `production/v14_1/audio_samples/locked_anchors/anchor_lili_v141.wav` (copie de `lili_essai_2.wav`, seed `14219`, `9,10 s`, `48 kHz` stéréo).
- **Profil :** Jeune voix féminine (~10–11 ans), française native de Paris, douce, chaleureuse, tendre et sincère.
- **Garde-fou :** **Zéro voix criarde, suraiguë, nasillarde ou bébé artificiel.** Diction spontanée, réactions émotionnelles vraies (émerveillement, curiosité, inquiétude, tendresse, courage).

---

## 2. Personnages secondaires (timbres distincts, accent parisien natif constant)

| Personnage | Âge / Registre | Timbre & jeu | Seed cible |
|---|---|---|---|
| **Vieux Tournesol** | Homme ~72 ans | Baryton grave chaleureux, paternel, sage, apaisé, pauses naturelles | `14303` |
| **Fleur fatiguée (affaiblie)** | Femme ~22 ans | Fragile, douce, essoufflée sans excès, touchante | `14351` |
| **Fleur fatiguée (guérie)** | Même identité vocale | Soulagée, lumineuse, reconnaissante et joyeuse | `14351` |
| **Coquelicot** | Jeune femme ~24 ans | Lumineuse, souriante, enthousiaste et généreuse | `14401` |
| **Rose** | Femme ~30 ans | Délicate, soyeuse, chaleureuse et raffinée | `14421` |
| **Marguerite** | Jeune femme ~21 ans | Douce, fraîche, reconnaissante et sincère | `14441` |
| **Lapin** | Jeune homme ~25 ans | Vif, sympathique, amical, parler parisien quotidien naturel | `14501` |
| **Oiseau** | Jeune femme ~20 ans | Légère, aérienne, expressive et joyeuse | `14521` |
| **Poussin** | Voix très jeune ~8 ans | Spontané, curieux, adorable, jamais strident | `14541` |
| **Coccinelle** | Jeune femme ~23 ans | Espiègle, malicieuse, rythmée et attachante | `14561` |
| **Papillon** | Jeune femme ~26 ans | Calme, poétique, aérienne et rêveuse | `14581` |

---

## 3. Règles de prononciation & synchronisation labiale française

- **Voyelles nasales** : vérifier systématiquement *matin, pollen, parfum, vent, chanson, doux, un*.
- **Liaisons & élisions naturelles** : *les yeux*, *un petit instant*, *tout à coup*, *j'arrive*.
- **Éviter les anglicismes phonétiques** : interdire *« Hi-hee »* (écrire *« Ihi, ihi ! »* si rire léger), surveiller les mots transparents (*pollen, rose, aventure, tunnel*).
- **Lip-sync & jeu corporel** : synchroniser les 8 visèmes (`M_B_P`, `A`, `E_I`, `O`, `U_OU`, `F_V`, `L_N_T`, `REST`) avec les hochements de tête, paupières, antennes et posture corporelle.
