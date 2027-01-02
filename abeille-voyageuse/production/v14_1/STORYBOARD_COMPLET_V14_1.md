# STORYBOARD COMPLET & PLANNING DE PRODUCTION — *L'Abeille Voyageuse* V14.1

> **Garde-fou production :** Le lancement des 23 scènes complètes attend la validation humaine du pilote V14.1 corrigé, du pilote émotionnel *La Fleur Fatiguée* et des voix françaises parisiennes.

## Synthèse chiffrée (basée sur mesures réelles RX 6700 XT)

- **Scènes officielles préservées :** `23` (`S01`–`S23`, `0` événement supprimé)
- **Plans découpés :** `59` | **Répliques :** `67`
- **Durée estimée :** `484.0 s` (`~8.1 min`)
- **Segments `MiniMax H3` (`56f @ 24fps`, `~12,7 min/clip`) :** `125` | **Keyframes `Qwen 2.1` (`~3,5 min/img`) :** `125`
- **Budget GPU total estimé :** **`~33.8 h`** en calcul local 100 % gratuit (réparti en 4 lots reprenables par checkpoints).

## Découpage par scène (23 scènes)

| Scène | Titre | Durée est. | Plans | Voix | H3 (`56f`) | Keyframes | GPU est. | Statut |
|---|---|---:|---:|---|---:|---:|---:|---|
| `S01` | **Opening & Prairie des Ruches** | 27s | 3 | Narratrice | 6 | 6 | 1.6h | `planned` |
| `S02` | **Le Réveil de Lili & Préparation du Départ** | 24s | 3 | Lili, Narratrice | 6 | 6 | 1.6h | `pilot_v14_1_corrected` |
| `S03` | **Le Départ & Envol sur les Collines** | 18s | 3 | Narratrice | 5 | 5 | 1.4h | `planned` |
| `S04` | **Jardins Parfumés & Ancienne Fontaine** | 18s | 2 | Lili, Narratrice | 5 | 5 | 1.4h | `planned` |
| `S05` | **Découverte du Champ de Coquelicots** | 18s | 3 | Lili | 5 | 5 | 1.4h | `pilot_v14_done` |
| `S06` | **Rencontre, Atterrissage & Butinage Coquelicots** | 23s | 3 | Coquelicot 1, Coquelicot 2, Lili | 6 | 6 | 1.6h | `pilot_v14_1_corrected` |
| `S07` | **Les Tulipes Ballerines** | 20s | 2 | Lili, Narratrice, Tulipe 1, Tulipe 2, Tulipe 3 | 5 | 5 | 1.4h | `planned` |
| `S08` | **Les Marguerites Timides** | 17s | 2 | Lili, Marguerite 1, Marguerite 2, Narratrice | 4 | 4 | 1.1h | `planned` |
| `S09` | **Les Roses Confiture** | 15s | 2 | Lili, Narratrice, Roses | 4 | 4 | 1.1h | `planned` |
| `S10` | **Le Vieux Tournesol** | 26s | 4 | Lili, Narratrice, Vieux Tournesol | 7 | 7 | 1.9h | `planned` |
| `S11` | **Belles Découvertes : Cascade & Carte** | 15s | 2 | Lili, Narratrice | 4 | 4 | 1.1h | `planned` |
| `S12` | **Les Nouveaux Amis & Pique-Nique** | 27s | 3 | Coccinelle, Lapin, Lili, Narratrice, Oiseau bleu, Poussin | 7 | 7 | 1.9h | `planned` |
| `S13` | **La Fleur Fatiguée (Fleur Rose)** | 22s | 3 | Fleur rose fatiguée, Lili, Narratrice | 6 | 6 | 1.6h | `pilot_emotional_v14_1` |
| `S14` | **Les Fleurs Sauvées (Marguerite & Prairie)** | 17s | 2 | Fleurs de la prairie, Lili, Marguerite fanée | 4 | 4 | 1.1h | `planned` |
| `S15` | **Le Papillon Violet Perdu** | 22s | 3 | Lili, Narratrice, Papillon violet | 6 | 6 | 1.6h | `planned` |
| `S16` | **Le Secret des Coquelicots** | 23s | 3 | Lili, Narratrice | 6 | 6 | 1.6h | `planned` |
| `S17` | **Le Coucher de Soleil** | 18s | 2 | Lili, Narratrice | 4 | 4 | 1.1h | `planned` |
| `S18` | **Le Repos** | 14s | 2 | Narratrice | 4 | 4 | 1.1h | `planned` |
| `S19` | **La Nuit Étoilée & Lanterne** | 26s | 3 | Lili, Narratrice | 7 | 7 | 1.9h | `planned` |
| `S20` | **Les Aventures aux Quatre Saisons** | 28s | 4 | Lili, Narratrice, Écureuil | 8 | 8 | 2.2h | `planned` |
| `S21` | **Le Retour à la Ruche** | 17s | 2 | Abeille amie, Lili, Narratrice | 5 | 5 | 1.4h | `planned` |
| `S22` | **Épilogue & Morale Finale** | 25s | 2 | Lili, Narratrice | 7 | 7 | 1.9h | `planned` |
| `S23` | **Générique Officiel V13** | 24s | 1 | *(silencieux)* | 4 | 4 | 1.1h | `planned` |

## Critères de validation obligatoires par plan

### Porte obligatoire AVANT toute génération vidéo `MiniMax H3` (vérification & correction des keyframes)
1. **Identité canonique Lili** : zéro cheveu/oreille humaine, proportions identiques, yeux originaux, collerette crème, 2 antennes courbées, 4 ailes translucides cohérentes.
2. **Continuité des accessoires entre `start` et `end` (FL2VA)** : **fleur rose unique fixée du même côté du chapeau**, **sac à dos marron visible et distinct du panier de pollen** sur les DEUX keyframes (sinon `MiniMax H3` tente de dédoubler ou d'absorber l'accessoire).
3. **Verrouillage caméra & décor** : même cadrage, même lumière, mêmes repères d'arrière-plan entre `start` et `end` ; **corriger et régénérer toute keyframe imparfaite AVANT de lancer la vidéo**.
4. **Intégration picturale** : gouache/aquarelle + encre sépia 100 % unifiées (zéro SVG procédural), ombres de contact physiques et lumière ambiante partagée.

### Porte de validation APRÈS génération vidéo & audio
5. Zéro dédoublement d'accessoire en demi-tour, zéro morphing parasite, zéro fondu fantôme.
6. Voix française métropolitaine parisienne **clonée depuis la référence maître unique verrouillée du personnage** + synchronisation labiale / jeu corporel naturel.
