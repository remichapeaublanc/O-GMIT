# Spécifications Proxy pour Adobe Premiere Pro

**Date** : 6 décembre 2025
**Version** : 1.0
**Objectif** : Contraintes techniques pour la génération de proxies compatibles Premiere Pro

---

## Résumé Exécutif

Ce document synthétise les contraintes techniques critiques pour générer des proxies 100% compatibles avec Adobe Premiere Pro, basé sur une analyse exhaustive des workflows proxy NAS/NLE.

**Points critiques identifiés :**
1. **Correspondance STRICTE des canaux audio** (cause #1 d'échec)
2. **Convention de nommage avec suffixe `_Proxy`**
3. **Structure de dossiers en miroir**
4. **Conteneur MOV recommandé** (pas MP4)
5. **Métadonnées XMP pour liaison robuste**

---

## 1. CONTRAINTE CRITIQUE : Canaux Audio

### Le problème

> **La non-correspondance des canaux audio est la PREMIÈRE cause d'échec de liaison des proxies dans Premiere Pro.**

Premiere Pro exige une **correspondance STRICTE** de la topologie audio entre le Master (original) et le Proxy.

### Scénario d'échec typique

```
Original (Sony FX6, MXF) :
├── Video: 4K S-Log3
└── Audio: 8 canaux (Ch1-2 Micro, Ch3-8 Silence)

Proxy généré (H.264/AAC) :
├── Video: 720p H.265
└── Audio: 2 canaux (Stéréo par défaut)

RÉSULTAT: Premiere REFUSE l'attachement
Message: "Attach Failure" ou échec silencieux
```

### Solution OBLIGATOIRE

**Le proxy DOIT avoir le MÊME nombre de canaux audio que l'original.**

#### Méthode 1 : Copie audio sans réencodage (RECOMMANDÉ)

```bash
ffmpeg -i input.mxf \
  -map 0:v -c:v hevc_qsv [...] \
  -map 0:a -c:a copy \
  output_Proxy.mov
```

- `-map 0:a` : Copie TOUS les flux audio
- `-c:a copy` : Copie bit-à-bit (pas de réencodage)
- Préserve le nombre exact de canaux

#### Méthode 2 : Réencodage avec préservation des canaux

```bash
ffmpeg -i input.mxf \
  -map 0:v -c:v hevc_qsv [...] \
  -map 0:a -c:a pcm_s16le \
  output_Proxy.mov
```

- PCM non compressé, garde la structure originale
- Plus lourd mais 100% compatible

#### Méthode 3 : Génération de pistes silencieuses (fallback)

Si la source n'a pas d'audio mais Premiere attend des pistes :

```bash
ffmpeg -i input.mxf \
  -f lavfi -i anullsrc=channel_layout=7.1:sample_rate=48000 \
  -map 0:v -c:v hevc_qsv [...] \
  -map 1:a -c:a pcm_s16le -t [durée] \
  output_Proxy.mov
```

### Tableau de décision audio

| Source audio | Action proxy | Codec proxy |
|--------------|--------------|-------------|
| 2 canaux | Copier | `copy` ou `aac` |
| 4 canaux | Copier | `copy` ou `pcm_s16le` |
| 8 canaux | **COPIER** | `copy` ou `pcm_s16le` |
| Pas d'audio | Ignorer ou générer silence | - |

**IMPORTANT** : N'utilisez JAMAIS `-c:a aac` sans vérifier le nombre de canaux. AAC par défaut mixe en stéréo.

---

## 2. Convention de nommage

### Règle officielle Adobe

Premiere Pro recommande le suffixe `_Proxy` pour identifier les proxies.

```
Original:  A001_C001_0101AB.MXF
Proxy:     A001_C001_0101AB_Proxy.mov
```

### Algorithme de matching Premiere

1. L'utilisateur sélectionne les clips Masters
2. `Clic-droit > Proxy > Attach Proxies`
3. Premiere demande de localiser UN fichier proxy témoin
4. **Batch Relinking** : Premiere extrapole pour les autres clips
5. Il retire le suffixe `_Proxy` du nom candidat et compare avec le Master

### Risque de collision

Si les Masters et Proxies ont le **même nom** (sans suffixe) dans des dossiers différents, Premiere peut confondre et lier le Master à lui-même comme proxy.

**Solution** : Toujours utiliser le suffixe `_Proxy`.

---

## 3. Structure de dossiers en miroir

### Recommandation

Adopter une structure MIROIR strict entre Masters et Proxies.

```
/volume1/{PROJECT}/
├── RUSHES/                          # Masters (originaux)
│   ├── DAY_01/
│   │   ├── CAM_A/
│   │   │   ├── A001_C001.MXF
│   │   │   └── A001_C002.MXF
│   │   └── DRONE/
│   │       └── DJI_0001.MP4
│   └── DAY_02/
│       └── ...
│
└── PROXIES/                         # Proxies (générés)
    ├── DAY_01/
    │   ├── CAM_A/
    │   │   ├── A001_C001_Proxy.mov
    │   │   └── A001_C002_Proxy.mov
    │   └── DRONE/
    │       └── DJI_0001_Proxy.mov
    └── DAY_02/
        └── ...
```

### Avantages

1. **Reconnexion automatique** : Premiere extrapole les chemins facilement
2. **Évite les collisions de noms** : Deux `C0001.MP4` de caméras différentes restent dans des dossiers différents
3. **Scripting simplifié** : Correspondance path-to-path prévisible
4. **Maintenance aisée** : Structure identique = navigation intuitive

---

## 4. Conteneur recommandé : MOV

### Pourquoi MOV plutôt que MP4

| Critère | MP4 | MOV |
|---------|-----|-----|
| Pistes audio multiples | Limité | **Illimité** |
| Timecode embarqué | Mal supporté | **Natif** |
| Métadonnées XMP | Partiel | **Complet** |
| Compatibilité Premiere | Bonne | **Excellente** |
| Compatibilité macOS | Bonne | **Native** |

### Spécification conteneur O-GMIT

```
Conteneur : QuickTime MOV
Codec vidéo : HEVC (hevc_qsv)
Codec audio : PCM 16-bit ou Copy de l'original
Tag vidéo : hvc1 (compatibilité Apple/Premiere)
```

---

## 5. Métadonnées XMP et UUID

### Mécanisme de liaison robuste

Premiere peut écrire un **UUID** (identifiant unique) dans les fichiers via XMP :

1. **À l'import** : Si "Write XMP ID to files on import" est activé
2. **UUID propagé** : Quand le proxy est créé via Media Encoder, l'UUID est copié
3. **Liaison sécurisée** : Même si le fichier est renommé/déplacé, Premiere retrouve la correspondance

### Limitation NAS

> Si les rushes originaux sont en **lecture seule** sur le NAS, Premiere ne peut PAS écrire l'UUID.

Dans ce cas, la liaison repose uniquement sur :
- Le chemin de fichier
- Le nom de fichier (avec suffixe)

### Recommandation O-GMIT

**Ne pas compter sur XMP UUID** car :
1. Nos rushes sont en lecture seule (sécurité)
2. Les proxies sont générés par FFmpeg (pas Media Encoder)

**Fiabilité assurée par** :
- Nom de fichier avec suffixe `_Proxy`
- Structure miroir des dossiers
- Correspondance exacte des canaux audio

---

## 6. Commande FFmpeg O-GMIT finale

### Commande de référence pour Brique 2

```bash
ffmpeg -y -hide_banner \
  -init_hw_device qsv=hw:/dev/dri/renderD128 \
  -filter_hw_device hw \
  -hwaccel qsv \
  -hwaccel_output_format qsv \
  -i "INPUT.MXF" \
  \
  # Vidéo - HEVC 10-bit 720p
  -vf "vpp_qsv=w=1280:h=720:format=p010le" \
  -c:v hevc_qsv \
  -profile:v main10 \
  -low_power 1 \
  -preset veryfast \
  -global_quality 25 \
  -look_ahead 0 \
  -g 24 \
  \
  # Couleurs - Passthrough S-Log3
  -color_primaries bt2020 \
  -colorspace bt2020nc \
  -color_trc unspecified \
  -tag:v hvc1 \
  \
  # Audio - COPIE INTÉGRALE (CRITIQUE)
  -map 0:a -c:a copy \
  \
  # Sortie MOV
  "OUTPUT_Proxy.mov"
```

### Points critiques de cette commande

| Paramètre | Valeur | Raison |
|-----------|--------|--------|
| `-map 0:a` | Tous flux audio | Copie TOUS les canaux |
| `-c:a copy` | Copy | Préserve structure audio exacte |
| `_Proxy.mov` | Suffixe + MOV | Convention Premiere |
| `-tag:v hvc1` | Tag Apple | Compatibilité QuickTime |

---

## 7. Workflow d'attachement Premiere

### Méthode recommandée : "Attach Proxies"

1. **Importer les rushes originaux** dans Premiere
2. **Sélectionner les clips** dans le bin (tous ou par lot)
3. `Clic-droit > Proxy > Attach Proxies`
4. **Localiser UN proxy témoin** (Premiere demande)
5. **Cocher "Relink others automatically"**
6. Premiere attache automatiquement tous les proxies correspondants

### Automatisation via ExtendScript

Pour les pipelines automatisés, l'API ExtendScript permet l'attachement programmatique :

```javascript
// Syntaxe ExtendScript
app.project.rootItem.children[i].attachProxy(mediaPath, isHiRes)

// Paramètres :
// mediaPath : Chemin complet du proxy (String)
// isHiRes : 0 = Proxy, 1 = High Res
```

**Usage O-GMIT** : La Brique 4 pourra générer un script .jsx qui attache automatiquement les proxies en lisant un fichier JSON de mapping.

---

## 8. Pièges à éviter

### 8.1 Export avec "Use Previews"

> **DANGER** : Ne JAMAIS cocher "Use Previews" lors de l'export final.

Si les prévisualisations ont été générées avec les proxies actifs, l'export final contiendra des blocs basse qualité.

**Règle** : Toujours décocher "Use Previews" pour le master final.

### 8.2 Consolidation de projet

Le Project Manager de Premiere copie à la fois Masters ET Proxies, doublant l'espace.

**Solution** : Détacher les proxies avant consolidation ou utiliser des scripts personnalisés.

### 8.3 Toggle Proxy ≠ Export

Le bouton "Toggle Proxies" dans l'interface n'affecte que le **monitoring**, pas l'export.

Premiere exporte TOUJOURS en Full Res par défaut (sauf si les originaux sont offline).

### 8.4 Symlinks

> **ATTENTION** : Premiere résout les symlinks vers le chemin réel absolu à l'import.

Si le projet est déplacé sur une machine où ce chemin absolu n'existe pas, les médias passent "Offline".

**Conséquence O-GMIT** : Les symlinks créés par la Brique 2 pour organiser les rushes seront résolus par Premiere. Ce n'est pas un problème tant que la structure NAS reste stable.

---

## 9. Checklist pré-génération proxy

Avant de lancer la génération des proxies :

- [ ] Format conteneur = MOV (pas MP4)
- [ ] Suffixe `_Proxy` dans le nom de fichier
- [ ] Structure de dossiers miroir des originaux
- [ ] Audio : `-map 0:a -c:a copy` (copie tous les canaux)
- [ ] Tag vidéo : `-tag:v hvc1` pour compatibilité
- [ ] Test sur un fichier multi-canal avant batch complet

---

## 10. Résumé pour l'implémentation

### Brique 2 (Proxy Factory)

```yaml
proxy_settings:
  container: mov
  suffix: "_Proxy"
  video:
    codec: hevc_qsv
    profile: main10
    resolution: 1280x720
    quality: 25 (CQP)
  audio:
    strategy: copy  # CRITIQUE - ne jamais réencoder
    fallback: pcm_s16le  # Si copy impossible
  structure:
    mirror_original: true  # Même arborescence que RUSHES
```

### Brique 4 (Editor Assistant)

```yaml
premiere_export:
  format: xml_fcp7  # Compatible Premiere + FCPX
  proxy_linking:
    method: extendscript  # Script .jsx pour attachProxy()
    mapping_file: proxy_map.json
  paths:
    use_relative: false  # Chemins absolus (NAS stable)
    proxy_suffix: "_Proxy"
```

---

## Annexe : Tableau récapitulatif

| Aspect | Spécification O-GMIT | Raison |
|--------|---------------------|--------|
| Conteneur | MOV | Multi-canal audio |
| Suffixe | `_Proxy` | Convention Premiere |
| Audio | Copy intégral | **Correspondance stricte** |
| Structure | Miroir | Relinking automatique |
| Résolution | 720p | Ratio préservé (H/V) |
| Codec vidéo | HEVC 10-bit | S-Log3 passthrough |
| Tag | hvc1 | Compatibilité Apple |

---

## Références

- Adobe Help: [Proxy Workflow](https://helpx.adobe.com/premiere-pro/using/proxy-workflow.html)
- Frame.io: [Complete Guide to Premiere Pro Proxies](https://blog.frame.io/2024/07/29/updated-guide-premiere-pro-proxies-and-proxy-workflows/)
- Adobe ExtendScript: [attachProxy API](https://ppro-scripting.docsforadobe.dev/)
- Tests internes O-GMIT

---

*Document créé le 6 décembre 2025*
