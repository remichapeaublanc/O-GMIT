# Demande de Recherche - Filtrage Rushes Exhaustif Multi-Fabricants

**Date** : 6 décembre 2025
**Type** : Recherche technique approfondie
**Priorité** : Haute

---

## Objectif de la Recherche Approfondie

**Titre** : Structures de Fichiers et Protocoles de Filtrage pour l'Ensemble des Caméras et Appareils d'Acquisition Vidéo Professionnels et Grand Public

**Cible** : Fournir un rapport technique exhaustif couvrant TOUS les fabricants et types d'appareils susceptibles de générer des fichiers vidéo, avec pour chaque écosystème : la structure des dossiers, les conventions de nommage, l'identification des fichiers exploitables (masters) vs parasites, et les fichiers de métadonnées critiques à conserver.

**Contexte d'utilisation** : Système automatisé d'ingestion de médias vidéo provenant de sources très diverses. Le système doit pouvoir recevoir des cartes mémoire ou des fichiers de n'importe quel appareil d'acquisition vidéo, identifier automatiquement le fabricant/modèle, et appliquer les règles de filtrage appropriées pour distinguer les vrais rushes des fichiers système, miniatures, proxies caméra, et bases de données internes.

**Contrainte critique** : Le système est utilisé par des équipes de production où des "invités" (cadreurs freelance, réalisateurs avec leur propre matériel) peuvent connecter des cartes de caméras non prévues initialement. L'exhaustivité est donc essentielle.

---

## Fabricants et Appareils à Couvrir

### Section 1 : Caméras Cinéma Professionnelles

#### 1.1 RED Digital Cinema

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| RED Komodo / Komodo-X | REDCODE RAW (.R3D) | Structure dossiers, fichiers .RMD, proxies |
| RED V-Raptor / V-Raptor XL | REDCODE RAW (.R3D) | Idem |
| RED Ranger | REDCODE RAW (.R3D) | Idem |
| RED DSMC2 (Helium, Monstro, Gemini) | REDCODE RAW (.R3D) | Idem |

**Questions spécifiques RED** :
- Structure du dossier .RDC (RED Digital Cinema)
- Rôle des fichiers .RMD (RED Metadata) - sont-ils critiques ?
- Fichiers proxy générés par la caméra (.mov) - convention de nommage
- Fichiers .RSX, .RSM (RED Side Data) - nécessaires pour le montage ?

#### 1.2 ARRI

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| ARRI Alexa 35 | ARRIRAW, ProRes | Structure dossiers |
| ARRI Alexa Mini / Mini LF | ARRIRAW, ProRes | Idem |
| ARRI Alexa Classic/XT/SXT | ARRIRAW, ProRes | Idem |
| ARRI AMIRA | ProRes, DNxHD | Idem |

**Questions spécifiques ARRI** :
- Structure ARRIRAW vs structure ProRes
- Fichiers .ARI vs clips packagés
- Métadonnées ARRI (fichiers XML spécifiques)
- Reel/Clip naming convention ARRI

#### 1.3 Blackmagic Design

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Blackmagic Pocket Cinema 4K/6K/6K Pro | BRAW, ProRes | Structure dossiers |
| Blackmagic URSA Mini Pro 4.6K/12K | BRAW, ProRes | Idem |
| Blackmagic URSA Broadcast | ProRes, DNx | Idem |
| Blackmagic Cinema Camera 6K | BRAW | Idem |
| Blackmagic Micro Cinema Camera | RAW, ProRes | Idem |

**Questions spécifiques Blackmagic** :
- Structure BRAW (.braw) - fichiers fragmentés ou monolithiques ?
- Fichiers sidecar Blackmagic
- Dossiers système Blackmagic à ignorer
- Proxies internes ?

#### 1.4 Panavision / Sony Venice

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Sony Venice / Venice 2 | X-OCN, XAVC | Structure spécifique Venice |
| Panavision DXL / DXL2 | RED-based | Variantes structure |

---

### Section 2 : Caméras Broadcast et Documentaire

#### 2.1 Panasonic

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Panasonic EVA1 | V-RAW, ProRes (externe) | Structure dossiers |
| Panasonic AU-EVA1 | AVC-Intra, AVC-LongG | Idem |
| Panasonic VariCam LT/35/Pure | AVC-Intra, V-RAW | Idem |
| Panasonic AG-CX350 | HEVC, AVC | Idem |
| Panasonic HC-X1/X2 | HEVC, AVC | Idem |

**Questions spécifiques Panasonic** :
- Structure P2 (cartes P2) vs SDXC
- Fichiers .MXF Panasonic - différences avec Sony ?
- Dossiers CONTENTS/AVCLIP structure
- Fichiers proxy Panasonic - convention ?

#### 2.2 JVC

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| JVC GY-HC500/550 | ProRes, H.264 | Structure dossiers |
| JVC GY-HM250/180 | AVCHD, MP4 | Idem |

#### 2.3 Z CAM

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Z CAM E2 / E2-S6/F6/F8 | ZRAW, ProRes, H.265 | Structure dossiers |
| Z CAM E2-M4 | ZRAW, H.265 | Idem |

**Questions spécifiques Z CAM** :
- Format ZRAW (.zraw) - structure
- Fichiers sidecar Z CAM

---

### Section 3 : Appareils Photo/Vidéo Hybrides

#### 3.1 Sony (Alpha et autres)

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Sony A1 | XAVC HS/S, ProRes RAW (externe) | Variantes structure |
| Sony A7S III / A7S II | XAVC S, XAVC HS | M4ROOT confirmé |
| Sony A7 IV / A7 III / A7 II | XAVC S | Idem |
| Sony A7R V / A7R IV | XAVC S | Idem |
| Sony A7C / A7C II | XAVC S | Idem |
| Sony A9 III / A9 II | XAVC S | Idem |
| Sony A6700 / A6600 / A6400 | XAVC S | Idem |
| Sony ZV-E1 / ZV-E10 | XAVC S | Idem |
| Sony RX100 VII / RX10 IV | XAVC S | Structure simplifiée ? |

#### 3.2 Canon

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Canon EOS R5 / R5 C | Cinema RAW Light, HEVC, ProRes (externe) | CONTENTS vs DCIM |
| Canon EOS R6 II / R6 | HEVC, H.264 | DCIM standard |
| Canon EOS R3 | HEVC, H.264, RAW (externe) | Idem |
| Canon EOS R7 / R10 | HEVC, H.264 | Idem |
| Canon EOS R8 / R50 / R100 | HEVC, H.264 | Idem |
| Canon EOS C70 | XF-AVC, Cinema RAW Light | CONTENTS |
| Canon EOS C300 Mark III | XF-AVC, Cinema RAW Light | Idem |
| Canon EOS C500 Mark II | Cinema RAW, XF-AVC | Idem |
| Canon EOS C200 | Cinema RAW Light, MP4 | Idem |
| Canon XA55/XA50 | XF-AVC, MP4 | Idem |
| Canon XF705/XF605 | XF-AVC | Idem |

#### 3.3 Nikon

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Nikon Z9 | N-RAW, ProRes RAW (externe), H.265 | Structure dossiers Nikon |
| Nikon Z8 | N-RAW, H.265 | Idem |
| Nikon Z6 III | N-RAW, H.265 | Idem |
| Nikon Z6 II / Z7 II | H.264, ProRes RAW (externe) | Idem |
| Nikon Z5 / Zf / Zfc | H.264, H.265 | Idem |
| Nikon Z30 | H.264 | Idem |

**Questions spécifiques Nikon** :
- Format N-RAW (.nef vidéo ?) - structure
- Dossiers NIKON vs DCIM
- Fichiers sidecar Nikon
- Proxies Nikon ?

#### 3.4 Fujifilm

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Fujifilm X-H2S / X-H2 | ProRes (interne!), H.265, H.264 | Structure dossiers |
| Fujifilm X-T5 / X-T4 / X-T3 | H.265, H.264 | Idem |
| Fujifilm X-S20 / X-S10 | H.265, H.264 | Idem |
| Fujifilm GFX100 II / GFX100S | ProRes, H.265 | Idem |

**Questions spécifiques Fujifilm** :
- Fujifilm enregistre en ProRes interne - structure particulière ?
- F-Log metadata - où stockée ?
- Dossiers FUJIFILM spécifiques

#### 3.5 Panasonic Lumix

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Panasonic S5 II / S5 IIX | ProRes (externe), H.265, H.264 | Structure dossiers |
| Panasonic S1H | ProRes RAW (externe), H.265 | Idem |
| Panasonic S1 / S1R | H.265, H.264 | Idem |
| Panasonic GH6 | ProRes (interne!), H.265 | Structure spécifique ? |
| Panasonic GH5 II / GH5S / GH5 | H.265, H.264 | Idem |
| Panasonic G9 II | H.265 | Idem |

**Questions spécifiques Lumix** :
- GH6 avec ProRes interne - même structure que externe ?
- Dossiers PRIVATE/PANA_GRP structure
- V-Log metadata

#### 3.6 OM System / Olympus

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| OM System OM-1 / OM-1 Mark II | H.264, ProRes RAW (externe) | Structure dossiers |
| OM System OM-5 | H.264 | Idem |

#### 3.7 Leica

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Leica SL2-S / SL2 | ProRes (externe), H.265, H.264 | Structure dossiers |
| Leica Q3 | H.264 | Idem |

#### 3.8 Hasselblad

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Hasselblad X2D 100C | H.265 (2.7K) | Structure dossiers |

#### 3.9 Sigma

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Sigma fp / fp L | Cinema DNG, H.264 | Structure dossiers |

**Questions spécifiques Sigma** :
- Cinema DNG (.dng séquence) - structure
- Sigma fp en mode CinemaDNG - fichiers par frame ?

---

### Section 4 : Drones

#### 4.1 DJI (extension de la couverture existante)

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| DJI Mavic 3 Pro / Cine | ProRes (Cine), H.265, H.264 | Différences SSD vs SD |
| DJI Mavic 3 Classic | H.265, H.264 | Structure standard |
| DJI Air 3 / Air 2S / Air 2 | H.265, H.264 | Idem |
| DJI Mini 4 Pro / Mini 3 Pro | H.265, H.264 | Idem |
| DJI Inspire 3 | ProRes, H.265 | Structure SSD |
| DJI Inspire 2 | ProRes, CinemaDNG, H.265 | Zenmuse X5S/X7 |
| DJI Ronin 4D | ProRes, H.265 | Structure interne |
| DJI Osmo Pocket 3 | H.265 | Structure micro SD |
| DJI Osmo Action 4/5 | H.265 | Confirmé |
| DJI Avata 2 / Avata | H.265 | Structure FPV |
| DJI FPV | H.265 | Idem |

**Questions spécifiques DJI supplémentaires** :
- DJI avec CinemaDNG (Inspire 2 + X7) - structure séquence d'images
- Fichiers .DAT de télémétrie avancée
- DJI avec enregistreur externe

#### 4.2 Autel

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Autel EVO II Pro V3 / V2 | H.265, H.264 | Structure dossiers |
| Autel EVO Nano+ | H.264 | Idem |
| Autel EVO Lite+ | H.265 | Idem |

#### 4.3 Parrot

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Parrot Anafi AI / Anafi | H.265, H.264 | Structure dossiers |

#### 4.4 Skydio

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Skydio 2+ / X2 | H.265 | Structure dossiers |

#### 4.5 FPV / Autres

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Caddx (Tarsier, Nebula) | H.265, H.264 | Structure micro SD |
| RunCam | H.264 | Idem |
| GoPro (utilisé en FPV) | Cf. GoPro | Idem |

---

### Section 5 : Action Cams

#### 5.1 GoPro (extension)

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| GoPro Hero 13 Black | H.265, H.264, GP-Log | Nouvelles fonctionnalités ? |
| GoPro Hero 12 Black | H.265, H.264 | Structure confirmée |
| GoPro Hero 11 Black / Mini | H.265, H.264 | Idem |
| GoPro Hero 10 Black | H.265, H.264 | Idem |
| GoPro Hero 9 Black | H.265, H.264 | Idem |
| GoPro Max | H.265 (360°) | Structure spécifique 360 |
| GoPro Fusion | Vidéo 360 | Structure dual-lens |

**Questions spécifiques GoPro 360** :
- GoPro Max/Fusion - fichiers dual-lens (.360, .LRV)
- Fichiers de calibration pour stitching

#### 5.2 Insta360

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Insta360 X4 / X3 | H.265 (360°), ProRes (export) | Structure dossiers |
| Insta360 One RS / One X2 | H.265 (360°) | Idem |
| Insta360 GO 3 / GO 2 | H.264 | Micro structure |
| Insta360 Ace Pro / Ace | H.265 (action cam plate) | Structure standard ? |

**Questions spécifiques Insta360** :
- Fichiers .insv (format propriétaire 360)
- Fichiers .insp (photos 360)
- Fichiers de calibration gyro
- Export vs fichiers bruts

#### 5.3 DJI Action (complément)

Déjà couvert dans la section DJI.

#### 5.4 Sony Action Cam

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Sony FDR-X3000 | H.264 | Structure MP_ROOT |

#### 5.5 Autres Action Cams

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Akaso Brave 7/8 | H.265, H.264 | Structure standard |
| SJCAM | H.264 | Idem |

---

### Section 6 : Smartphones

#### 6.1 Apple iPhone

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| iPhone 15 Pro / Pro Max | ProRes, Apple Log, H.265, H.264 | Structure DCIM Apple |
| iPhone 14 Pro / Pro Max | ProRes, H.265, H.264 | Idem |
| iPhone 13 Pro / Pro Max | ProRes, H.265 | Idem |
| iPhone 12-15 (non-Pro) | H.265, H.264 | Structure standard |
| iPad Pro (M1/M2/M4) | ProRes, H.265 | Idem iPhone |

**Questions spécifiques iPhone** :
- Structure DCIM Apple (100APPLE, 101APPLE...)
- Fichiers .MOV vs .MP4 selon réglages
- Fichiers AAE (sidecar d'édition) - parasites ?
- Cinematic Mode - fichiers de profondeur
- Apple Log - métadonnées
- ProRes iPhone - différences avec ProRes caméra ?
- Live Photos vidéo - fichiers .MOV courts à ignorer ?

#### 6.2 Samsung Galaxy

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Samsung Galaxy S24 Ultra/+/base | H.265 (8K), H.264 | Structure DCIM Samsung |
| Samsung Galaxy S23 série | H.265, H.264 | Idem |
| Samsung Galaxy S22 série | H.265, H.264 | Idem |
| Samsung Galaxy Z Fold/Flip | H.265, H.264 | Idem |

**Questions spécifiques Samsung** :
- Expert RAW video mode
- Dossiers DCIM/Camera vs autres apps
- Fichiers HDR10+ metadata

#### 6.3 Google Pixel

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Google Pixel 8 Pro / 8 | H.265, H.264 | Structure DCIM Google |
| Google Pixel 7 série | H.265, H.264 | Idem |
| Google Pixel 6 série | H.265, H.264 | Idem |

**Questions spécifiques Pixel** :
- Mode cinématique Pixel
- Night Sight vidéo
- Structure dossiers Google

#### 6.4 Autres Android

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Xiaomi 14 Ultra / 13 Ultra | H.265, Leica Log | Structure DCIM |
| OnePlus 12 / 11 | H.265, LOG mode | Idem |
| Oppo Find X7 Ultra | H.265 | Idem |
| Vivo X100 Pro | H.265, Zeiss Log | Idem |
| Sony Xperia 1 V / 1 IV | H.265, S-Log (!) | Idem |

**Questions spécifiques Android** :
- Structure DCIM standard Android
- Apps tierces (Filmic Pro, Blackmagic Camera) - où stockent-elles ?
- Fichiers .nomedia à ignorer

---

### Section 7 : Enregistreurs Externes

#### 7.1 Atomos

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Atomos Ninja V / V+ | ProRes, ProRes RAW, H.265 | Structure SSD |
| Atomos Ninja Ultra | ProRes, ProRes RAW | Idem |
| Atomos Shogun 7 | ProRes, ProRes RAW, DNx | Idem |
| Atomos Shogun Ultra | ProRes, ProRes RAW | Idem |

**Questions spécifiques Atomos** :
- Structure dossiers Atomos (dates, clips)
- ProRes RAW Atomos - fichiers .MOV spéciaux ?
- Fichiers de métadonnées Atomos
- Fichiers .XML AtomOS

#### 7.2 Blackmagic Video Assist

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Blackmagic Video Assist 12G / 7" | BRAW, ProRes | Structure SSD |
| Blackmagic Video Assist 5" | ProRes, DNx | Idem |

#### 7.3 Sound Devices

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Sound Devices PIX-E5 / E7 | ProRes | Structure SSD |

#### 7.4 Convergent Design

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Convergent Design Odyssey 7Q+ | ProRes, ARRIRAW, CDNG | Structure SSD |

---

### Section 8 : Enregistreurs Audio (pour matching)

#### 8.1 Sound Devices

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Sound Devices MixPre-3/6/10 II | WAV (BWF) | Structure SD, métadonnées |
| Sound Devices 888 / 833 | WAV (BWF) | Idem |
| Sound Devices Scorpio | WAV (BWF) | Idem |

**Questions spécifiques audio** :
- Structure dossiers enregistreurs audio
- Fichiers WAV avec timecode
- Métadonnées iXML / BWF
- Fichiers .CSV de rapport son

#### 8.2 Zoom

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Zoom F8n Pro / F8n / F6 | WAV (BWF) | Structure SD |
| Zoom H8 / H6 / H5 | WAV, MP3 | Idem |

#### 8.3 Tascam

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Tascam DR-701D | WAV (BWF) | Structure SD |
| Tascam Portacapture X8 | WAV | Idem |

---

### Section 9 : Caméras Spécialisées

#### 9.1 Caméras Haute Vitesse

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Phantom Flex4K / VEO4K | Cine RAW | Structure propriétaire |
| Chronos 2.1-HD / 1.4 | H.264, RAW | Structure SD |
| Sony RX0 II (slow-mo) | H.264 | Structure standard |

#### 9.2 Caméras Thermiques

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| FLIR (intégré drones) | RJPEG, SEQ | Structure spécifique |
| DJI Zenmuse H20T | H.265 + thermique | Double flux |

#### 9.3 Webcams / Streaming

| Modèle | Format d'enregistrement | À documenter |
|--------|------------------------|--------------|
| Elgato Facecam | Via logiciel | N/A (pas de carte) |
| Blackmagic Web Presenter | Via logiciel | Idem |

---

## Questions Transversales à Adresser

### Pour CHAQUE fabricant/écosystème, documenter :

1. **Structure de dossiers racine**
   - Nom du dossier principal (DCIM, PRIVATE, CONTENTS, etc.)
   - Sous-dossiers et leur rôle

2. **Fichiers vidéo exploitables (Masters)**
   - Extensions (.MOV, .MP4, .MXF, .R3D, .BRAW, .ARI, etc.)
   - Chemin typique
   - Convention de nommage

3. **Fichiers proxy générés par l'appareil**
   - Existent-ils ?
   - Extension et convention de nommage
   - Emplacement (même dossier, sous-dossier ?)

4. **Fichiers de métadonnées critiques**
   - Fichiers XML sidecar
   - Fichiers de spanning/segmentation
   - Fichiers de timecode
   - Fichiers de calibration (360°, RAW)

5. **Fichiers parasites à ignorer**
   - Vignettes/thumbnails
   - Bases de données internes
   - Index de la caméra
   - Fichiers système

6. **Fichiers ambigus**
   - Comment distinguer un master d'un proxy quand même extension ?
   - Critères : résolution, chemin, nom, taille ?

7. **Cas particuliers**
   - Spanning (clips segmentés) - comment les regrouper ?
   - Dual-slot recording - correspondance des noms ?
   - RAW vs proxy simultané

---

## Format de Réponse Souhaité

### Pour chaque fabricant/écosystème

```
## [Fabricant] - [Gamme]

### Structure de dossiers
[Arborescence ASCII]

### Fichiers Masters
| Extension | Chemin | Convention nommage | Notes |
|-----------|--------|-------------------|-------|

### Fichiers Proxy
| Extension | Chemin | Convention nommage | Renommage suggéré |
|-----------|--------|-------------------|-------------------|

### Métadonnées Critiques
| Extension | Rôle | Conserver ? |
|-----------|------|-------------|

### Parasites
| Pattern | Type | Action |
|---------|------|--------|

### Cas Particuliers
[Notes spécifiques]
```

### Tableaux Récapitulatifs Souhaités

1. **Matrice Fabricant × Type de fichier** : Master, Proxy, Metadata, Parasite
2. **Tableau des extensions** : Extension → Fabricant(s) → Classification
3. **Regex de détection** : Patterns pour identifier le fabricant depuis la structure

---

## Priorités de Documentation

| Priorité | Fabricants | Raison |
|----------|------------|--------|
| **P0 - Critique** | RED, ARRI, Blackmagic | Caméras cinéma pros courantes |
| **P0 - Critique** | iPhone (ProRes/Log), Samsung, Pixel | Smartphones omniprésents |
| **P1 - Haute** | Panasonic (EVA1, GH6), Nikon, Fujifilm | Hybrides pro populaires |
| **P1 - Haute** | Atomos, Blackmagic Video Assist | Enregistreurs externes courants |
| **P2 - Moyenne** | Insta360, GoPro 360 | Caméras 360° |
| **P2 - Moyenne** | Autel, autres drones | Drones alternatifs |
| **P3 - Basse** | Z CAM, Sigma, OM System | Niches |
| **P3 - Basse** | Enregistreurs audio | Pour info/matching |

---

## Annexe : Extensions Vidéo Connues à Classifier

Liste des extensions à documenter (fabricant, type) :

| Extension | Fabricant(s) connus | Classification probable |
|-----------|--------------------|-----------------------|
| .MOV | Apple, ProRes universel | Master |
| .MP4 | Universel | Master ou Proxy (selon résolution) |
| .MXF | Sony, Panasonic, Canon, ARRI | Master |
| .R3D | RED | Master (RAW) |
| .BRAW | Blackmagic | Master (RAW) |
| .ARI | ARRI | Master (RAW) |
| .CRM | Canon | Master (Cinema RAW Light) |
| .NRW / .NEF | Nikon | Master (N-RAW) ? |
| .RAF | Fujifilm | Master (RAW vidéo ?) |
| .DNG | Cinema DNG (Sigma, etc.) | Master (séquence) |
| .INSV | Insta360 | Master (360°) |
| .360 | GoPro | Master (360°) |
| .LRF | DJI | Proxy |
| .LRV | GoPro | Proxy |
| .THM | GoPro, Canon, Sony | Parasite (vignette) |
| .BIM | Sony | Parasite (index) |
| .XML | Multiple | Metadata (à évaluer) |
| .SRT | DJI | Telemetry |
| .GPX | Multiple | Telemetry GPS |

---

*Demande de recherche générée le 6 décembre 2025*
