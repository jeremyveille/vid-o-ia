# WORKFLOW DE PRODUCTION — SCÈNES MANQUANTES (22 SCÈNES / ~14 MIN)

> Ce document prépare la production autonome de tous les décors peints manquants de la BD `l'Abeille Voyageuse....pdf` (pp. 4, 7, 8, 9, 10, 11, 12, 13) via **ComfyUI local** (`qwen_image_2.1_turbo_int8_convrot.safetensors`, ~48 s GPU / image sur AMD Radeon RX 6700 XT, 12 Go VRAM, 0 € de dépense).

## Règles techniques éprouvées
- **Modèle recommandé :** `qwen_image_2.1_turbo_int8_convrot.safetensors`, `ManualSigmas` 8 steps, `euler`, `cfg=1.0`.
- **Gestion mémoire (15,8 Go RAM / 12 Go VRAM) :** appeler `comfy-mcp:free_memory(unload_models=True)` avant de basculer entre `Qwen-Image 2.1 Turbo` et `TTS-Audio-Suite` (`Qwen3-TTS 1.7B VoiceDesign` / `ChatterBox 23-Lang v3`).
- **Identité canonique Lili :** ne **jamais** générer Lili à partir de texte libre (risque d'enfant humaine déguisée). Générer d'abord les **décors peints sans personnage** (*background plates*) + **cartes de profondeur**, puis intégrer les sprites HD pixel-locked (`lili_pollen_hd`, `lili_fly_hd`, `lili_lantern_hd`).
- **Cas particulier Scène 21 (hiver) :** conditionner `lili_canonical_sq_ref.png` en img2img / edit uniquement pour ajouter le petit bonnet bleu de laine (p. 13) tout en verrouillant le visage, les yeux, les proportions et les rayures.

## Liste des 11 nouveaux décors peints à générer (1280×720 → upscale 4x-UltraSharp / 1920×1080)

| ID Plaque | Scène | Page BD | Description gouache Studio Ghibli (sans Lili dans le décor) |
|---|---|---|---|
| `bg_s04_atelier_depart` | S04 | p. 4 | Intérieur chaleureux d'une maison-ruche en bois doré, table ronde en bois, petite carte de voyage froissée, pot de miel ambré étiqueté, fleurs par la fenêtre ensoleillée. |
| `bg_s06_fontaine_jardin` | S06 | p. 4 | Jardin secret parfumé avec ancienne fontaine en pierre moussue, arches fleuries, ruisseau limpide et lumière printanière dorée. |
| `bg_s10_tulipes_ballerines` | S10 | p. 7 | Allée de tulipes géantes multicolores (roses, rouges, jaunes, violettes) penchées comme des danseuses joyeuses sous une douce brise lumineuse. |
| `bg_s12_roses_confiture` | S12 | p. 8 | Roseraie élégante au soleil du matin, grandes roses roses/velours perlées de rosée, petit pot en verre doré de confiture de roses sur une pierre moussue. |
| `bg_s14a_cascade_carte` | S14 | p. 8 | Clairière cachée avec cascade argentée étincelante, arc-en-ciel de brume, rochers moussus et fleurs sauvages. |
| `bg_s14b_piquenique_amis` | S14 | pp. 2 & 8 | Nappe à carreaux rouges et blancs posée dans une prairie fleurie, petite théière porcelaine, tasses, pâtisseries et pot de miel (emplacements libres pour lapin, oiseau bleu, coccinelle). |
| `bg_s15_fleur_rose_fatiguee` | S15 | p. 9 | Prairie calme au bord du ruisseau avec grande fleur rose fatiguée aux pétales retombants (variante éveillée via edit Turbo pour continuité). |
| `bg_s18_coucher_soleil_petale` | S18 | p. 10 | Grand pétale rose velouté au premier plan surplombant une vallée baignée d'or et de corail au coucher du soleil, petit pot de miel luisant posé près du bord. |
| `bg_s21a_printemps_cerisiers` | S21 | p. 13 | Colline printanière pastel parsemée de cerisiers en fleurs et pétales roses emportés par la brise. |
| `bg_s21b_ete_plage_fleurs` | S21 | p. 13 | Bord de mer estival lumineux vu depuis une dune fleurie de coquelicots et de lavande, eau turquoise paisible. |
| `bg_s21c_automne_champignons` | S21 | p. 13 | Forêt dorée d'automne, tapis de feuilles rousses, petits champignons rouges et clairière chaleureuse (emplacement pour écureuil). |
| `bg_s21d_hiver_neige_bonhomme` | S21 | p. 13 | Vallée enneigée paisible au coucher du soleil bleuté, petit bonhomme de neige souriant, flocons doux et lumières chaudes de la ruche au loin. |

## Voix cinéma supplémentaires à générer (`tts-audio-suite-studio/`)
Moteur recommandé : **Qwen3-TTS 1.7B VoiceDesign** (`voice_instruction` en anglais, `language: "French"`).
- **Lili** : S04 (départ enthousiaste), S06 (fontaine), S10 (rire sur la tulipe ballerine), S11 (compliments aux marguerites), S12 (parfum confiture de roses), S17 (réconfort papillon), S18 (goutte de miel), S19 (secret des coquelicots), S20 (monde immense / chaque fleur a une histoire).
- **Tulipes / Marguerites / Roses** : répliques drôles et timides (pp. 7–8), clonables ensuite via **ChatterBox 23-Lang v3** (`device: "cpu"`).
- **Papillon violet** : S17 (« Je suis perdu... » puis « Merci Lili ! Tu es la meilleure ! »).
- **Narratrice** : S02–S03 (ruches), S14 (amis/pique-nique), S19 (fragile, coloré, merveilleux), S20 (3 médaillons), S21 (4 saisons), S22 (morale intégrale p. 14).
