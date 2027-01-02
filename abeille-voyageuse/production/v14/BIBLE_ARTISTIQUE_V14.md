# BIBLE ARTISTIQUE — *L'Abeille Voyageuse* V14
> **Statut :** Pilote artistique de validation (3 scènes critiques, 6 plans cinéma, ~32–38 s) avant toute production longue.  
> **Objectif :** Véritable film d'animation japonaise traditionnelle 2D (gouache/aquarelle + celluloïd peint intégré), **ZÉRO marionnette SVG procédurale**, **ZÉRO personnage autocollant**.

---

## 1. Diagnostic honnête des versions antérieures (preuves visuelles)

- **V13 (rejetée artistiquement malgré `30/30 QA PASS`) :**
  - Les décors gouache étaient réussis, mais **tous les personnages et fleurs étaient générés en SVG vectoriel plat** (`cel_svg_core.py`, `lili_cel_art.py`, `secondary_cel_art.py`) et collés par-dessus des paysages peints réalistes.
  - Rupture visuelle violente sur `S07`, `S08`, `S09`, `S12`, `S20` ; Lili flottait sans lumière ambiante ni ombre de contact ; `S10` oubliait même le Vieux Tournesol dans le cadre à `217,7 s`.
  - Leçon QA : **ne plus jamais valider un film par de seuls scripts techniques.** L'inspection humaine des images clés et des planches animées prime à 100 %.
- **V12 (plus proche, mais incomplète) :**
  - Ses **13 plans `MiniMax H3` non-turbo** prouvaient la supériorité écrasante d'une animation peinte unifiée (lumière partagée, pétales mobiles, clignements naturels, ombres réelles).
  - Limite : trop peu de plans couverts (13 sur tout le film), clips courts de `2,33 s` (`56` frames), aspect encore « livre illustré numérique » sur plusieurs plans fixes.

---

## 2. Principes d'animation japonaise traditionnelle assimilés

*Inspiration de principes de réalisation uniquement — identité artistique originale pour L'Abeille Voyageuse.*

1. **Le Château ambulant & Mon voisin Totoro** : gestuelle quotidienne sincère (s'étirer, respirer l'air du matin), lumière naturelle traversant les intérieurs, vent qui anime herbes/poussières/pétales, temps de silence qui laissent le spectateur ressentir.
2. **Arrietty, le petit monde des chapardeurs** : caméra réellement **à hauteur d'abeille** — tiges immenses, pétales translucides rétroéclairés, gouttes de rosée lourdes, profondeur atmosphérique marquée entre premier plan flou et lointain lavé à l'aquarelle.
3. **Kiki la petite sorcière** : physique du vol lisible — anticipation avant décollage, inclinaison dans les courbes, inertie au freinage, battements d'ailes cohérents avec la poussée, dérive subtile face à la brise.
4. **Ponyo sur la falaise** : souplesse organique dessinée, réactions physiques directes (un pétale fléchit sous le poids de Lili, une tige fanée se redresse vraiment fibre par fibre sans fondu magique).

---

## 3. Charte picturale obligatoire V14

- **Trait :** contours naturels peints brun-sépia / anthracite doux à épaisseur variable (jamais de contour vectoriel noir uniforme).
- **Couleur & ombrage :** aplats de celluloïd à 2 tons (lumière directe + ombre colorée froide/chaude selon l'heure du jour), **aucun reflet plastique 3D**, **aucun halo fluo**.
- **Décors :** gouache et aquarelle mate à grain de papier léger, horizons doux, lumière motivée (aube dorée, contre-jour translucide des coquelicots, lumière apaisée du ruisseau).
- **Intégration absolue :** **Lili, les fleurs, les accessoires et les ombres de contact sont peints dans le MÊME plan unifié** avant l'animation vidéo.
- **Lili canonique (100 % préservée) :** petite abeille ronde jaune et noire (aucun cheveu ni oreille humaine), collerette crème duveteuse, grands yeux brun foncé chaleureux, deux antennes courbées noires, chapeau de paille à ruban et fleur rose à 5 pétales, ailes translucides veinées bleu-blanc, petit sac à dos en cuir marron, panier en osier de pollen lorsque nécessaire.

---

## 4. Pipeline technique V14 (Pilote)

1. **Keyframes unifiés (`Qwen-Image 2.1 Turbo`, 8 steps)** :
   - Plan `start` généré en `1024×576` (16:9) avec référence canonique directe (`lili_fly.png` ou `lili_pollen.png`).
   - Plan `end` (pour les 3 plans **FL2VA**) obtenu par **édition directe du `start`** afin de verrouiller caméra, lumière et décor tout en ne modifiant que l'action physique (éveil/étirement, atterrissage + flexion du pétale, redressement organique de la fleur).
2. **Inspection visuelle obligatoire des 9 keyframes** avant tout calcul vidéo.
3. **Animation vidéo réelle (`MiniMax H3 FL2VA`, 20 steps `res_multistep`, `672×384`)** :
   - `73` frames (`3,04 s` @ 24 fps) ou `56` frames (`2,33 s` @ 24 fps) selon test de débit/VRAM réel.
   - Zéro interpolation optique déformante : conversion temporelle cinématographique propre vers `30/1 FPS CFR`.
4. **Restauration HD (`4x-UltraSharp` / grain pellicule subtil → `1920×1080`)** + coupes franches propres (**0 fondu fantôme**).
5. **Mixage cinéma français** : voix françaises métropolitaines validées (V13) + nappes organiques natives H3 dosées + musiques approuvées (`opening_final_48k.wav`, `bgm_meadow.mp3`), `-16,0 LUFS`, True Peak `≤ -1,0 dBTP`.
