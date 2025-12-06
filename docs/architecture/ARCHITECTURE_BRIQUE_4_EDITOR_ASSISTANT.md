# O-GMIT Brique 4 : Editor Assistant - Rapport d'Architecture

**Version** : 1.0 - Draft
**Date** : 6 décembre 2025
**Auteur** : Rémi Chapeaublanc & Claude Code

---

## Table des matières

1. [Résumé exécutif](#1-résumé-exécutif)
2. [Analyse des besoins](#2-analyse-des-besoins)
3. [Compatibilité NLE](#3-compatibilité-nle)
4. [Architecture technique](#4-architecture-technique)
5. [Génération de projets Premiere Pro](#5-génération-de-projets-premiere-pro)
6. [Multicam et synchronisation](#6-multicam-et-synchronisation)
7. [Gestion des LUTs](#7-gestion-des-luts)
8. [Intégration des métadonnées](#8-intégration-des-métadonnées)
9. [Interface utilisateur](#9-interface-utilisateur)
10. [Intégration inter-briques](#10-intégration-inter-briques)
11. [Extensibilité](#11-extensibilité)
12. [Annexes](#12-annexes)

---

## ⚠️ DOCUMENTS DE RÉFÉRENCE OBLIGATOIRES

**Avant toute implémentation, consulter** :

| Document | Contenu |
|----------|---------|
| `docs/specs/SPECS_PROXY_PREMIERE_PRO.md` | Contraintes proxies (audio, nommage, MOV) |
| `docs/specs/SPECS_XML_FCP7_PREMIERE.md` | Génération XML FCP7 (xmeml) pour Premiere |

**Points critiques XML FCP7** :
- **Format xmeml version 5** (PAS fcpxml)
- **Temps en frames** avec `(out - in) == (end - start)`
- **pathurl** : URI `file://` avec encodage URL et 4 slashes pour UNC Windows
- **Métadonnées** : `<logginginfo>` avec mapping rigide
- **Labels couleur** : Noms anglais uniquement (Violet, Iris, etc.)
- **Audio stéréo** : 2 pistes mono liées via `<link>`

---

## 1. Résumé exécutif

### 1.1 Objectif

La Brique 4 "Editor Assistant" génère automatiquement des projets de montage prêts à l'emploi pour Adobe Premiere Pro, avec :

- Tous les rushes importés et organisés en bins
- Les proxies correctement liés aux originaux
- Les séquences multicam pré-synchronisées (par timecode)
- Les LUTs appropriées appliquées selon le profil caméra
- Les métadonnées et notes des cadreurs dans les markers

### 1.2 Objectif ultime

Le monteur ouvre Premiere Pro et trouve un projet **prêt à monter** :
- Pas d'import manuel de fichiers
- Pas de création manuelle de multicam
- Pas de recherche de LUT
- Les notes des cadreurs sont visibles directement dans la timeline

### 1.3 Priorités

| Priorité | Fonctionnalité | NLE |
|----------|----------------|-----|
| **P0** | Génération projet de base | Premiere Pro |
| **P1** | Liaison proxy ↔ original | Premiere Pro |
| **P2** | Séquences multicam | Premiere Pro |
| **P3** | Application LUTs | Premiere Pro |
| **P4** | Import notes comme markers | Premiere Pro |
| **Futur** | Support DaVinci Resolve | Resolve |
| **Futur** | Support Final Cut Pro | FCPX |

### 1.4 Contraintes critiques Premiere Pro

> **Document de référence** : `docs/specs/SPECS_PROXY_PREMIERE_PRO.md`

Ces contraintes sont **OBLIGATOIRES** pour que la liaison proxy fonctionne :

| Contrainte | Spécification | Impact si non respecté |
|------------|---------------|------------------------|
| **Canaux audio** | Proxy = même nombre que l'original | **Echec d'attachement** (cause #1) |
| **Suffixe fichier** | `_Proxy` (P majuscule) | Relinking automatique cassé |
| **Conteneur** | MOV (pas MP4) | Problèmes audio multi-canal |
| **Structure dossiers** | Miroir de RUSHES | Relinking manuel requis |

**API disponible** : `app.project.rootItem.children[i].attachProxy(mediaPath, 0)`

---

## 2. Analyse des besoins

### 2.1 Workflow actuel (sans O-GMIT)

```
1. Ouvrir Premiere Pro
2. Créer un nouveau projet
3. Créer la structure de bins manuellement
4. Importer les rushes (naviguer dans les dossiers)
5. Importer les proxies
6. Lier proxies aux rushes (Attach Proxies...)
7. Créer les séquences multicam (sync par timecode)
8. Appliquer les LUTs sur chaque clip
9. Relire les notes papier des cadreurs
10. Ajouter des markers manuellement

⏱️ Temps estimé : 2-4 heures pour un projet moyen
```

### 2.2 Workflow avec O-GMIT Brique 4

```
1. Ouvrir le Dashboard O-GMIT
2. Cliquer "Générer projet Premiere"
3. Ouvrir le fichier .prproj dans Premiere

⏱️ Temps estimé : 2 minutes
```

### 2.3 Structure attendue du projet généré

```
Projet Premiere Pro
│
├── 📁 RUSHES
│   ├── 📁 DAY_01
│   │   ├── 📁 REMI_FX3
│   │   │   ├── 🎬 001_C0001.MP4
│   │   │   └── 🎬 002_C0002.MP4
│   │   └── 📁 SANDRO_R4D
│   │       └── 🎬 001_A001.MXF
│   ├── 📁 DAY_02
│   │   └── ...
│   └── 📁 DAY_03
│
├── 📁 SEQUENCES
│   ├── 🎬 MULTICAM_DAY_01_17h30_Moto
│   ├── 🎬 MULTICAM_DAY_01_18h00_Sunset
│   └── ...
│
├── 📁 GRAPHICS
│   └── (placeholder pour titres/logos)
│
└── 📁 AUDIO
    └── (placeholder pour musique/VO)
```

---

## 3. Compatibilité NLE

### 3.1 Adobe Premiere Pro (Priorité P0)

**Format de projet** : `.prproj` (XML compressé depuis CC 2019)

**Méthodes d'intégration** :

| Méthode | Avantages | Inconvénients |
|---------|-----------|---------------|
| **XML FCP7** | Standard ouvert, bien documenté | Fonctionnalités limitées, pas de multicam |
| **EDL** | Simple, universel | Très limité (pas de bins, pas de métadonnées) |
| **AAF/OMF** | Standard broadcast | Complexe, plutôt pour l'audio |
| **ExtendScript** | Accès complet à Premiere | Deprecated en 2026, complexe |
| **CEP/UXP Panel** | Moderne, supporté | Nécessite panneau installé |
| **Direct .prproj** | Contrôle total | Format propriétaire, reverse-engineering |

**Recommandation** : Approche hybride
1. Générer un XML FCP7 pour la structure de base
2. Script ExtendScript/UXP pour les fonctionnalités avancées (multicam, proxies)

### 3.2 DaVinci Resolve (Futur)

**Format** : `.drp` (SQLite) ou XML

**Avantages de Resolve** :
- Format de projet lisible (SQLite)
- API Scripting Python
- Gratuit (version de base)

### 3.3 Final Cut Pro X (Futur)

**Format** : `.fcpxml`

**Avantages** :
- Format XML bien documenté
- Support natif des événements et projets

---

## 4. Architecture technique

### 4.1 Vue d'ensemble

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           BRIQUE 4 : EDITOR ASSISTANT                            │
│                                                                                  │
│   ┌───────────────────────────────────────────────────────────────────────┐     │
│   │                          INPUTS (depuis Briques 1-3)                   │     │
│   │                                                                        │     │
│   │   Brique 1            Brique 2              Brique 3                   │     │
│   │   ─────────           ─────────             ─────────                  │     │
│   │   • Liste rushes      • Métadonnées        • Notes cadreurs            │     │
│   │   • Chemins fichiers  • Proxies générés    • Tags/favoris              │     │
│   │   • Structure dossiers• Symlinks           • Matching                  │     │
│   │                                                                        │     │
│   └────────────────────────────────┬──────────────────────────────────────┘     │
│                                    │                                             │
│                                    ▼                                             │
│   ┌───────────────────────────────────────────────────────────────────────┐     │
│   │                         PROJECT GENERATOR                              │     │
│   │                                                                        │     │
│   │   ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐       │     │
│   │   │  Bin Structure  │  │  Multicam       │  │  LUT Manager    │       │     │
│   │   │  Generator      │  │  Sync Engine    │  │                 │       │     │
│   │   │                 │  │                 │  │  • Détection    │       │     │
│   │   │  • Par jour     │  │  • Timecode     │  │    profil       │       │     │
│   │   │  • Par cadreur  │  │  • Audio sync   │  │  • Application  │       │     │
│   │   │  • Par caméra   │  │  • Manual hints │  │    automatique  │       │     │
│   │   └─────────────────┘  └─────────────────┘  └─────────────────┘       │     │
│   │                                                                        │     │
│   │   ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐       │     │
│   │   │  Proxy Linker   │  │  Marker         │  │  Sequence       │       │     │
│   │   │                 │  │  Generator      │  │  Builder        │       │     │
│   │   │  • Attach       │  │                 │  │                 │       │     │
│   │   │    automatique  │  │  • Notes → Mark │  │  • Assemblage   │       │     │
│   │   │  • Vérification │  │  • Favoris      │  │  • Transitions  │       │     │
│   │   └─────────────────┘  └─────────────────┘  └─────────────────┘       │     │
│   │                                                                        │     │
│   └────────────────────────────────┬──────────────────────────────────────┘     │
│                                    │                                             │
│                                    ▼                                             │
│   ┌───────────────────────────────────────────────────────────────────────┐     │
│   │                           OUTPUT FORMATS                               │     │
│   │                                                                        │     │
│   │   ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐       │     │
│   │   │  Premiere Pro   │  │  DaVinci        │  │  Final Cut      │       │     │
│   │   │  .prproj        │  │  .drp           │  │  .fcpxml        │       │     │
│   │   │  + ExtendScript │  │  (futur)        │  │  (futur)        │       │     │
│   │   └─────────────────┘  └─────────────────┘  └─────────────────┘       │     │
│   │                                                                        │     │
│   └───────────────────────────────────────────────────────────────────────┘     │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Stack technologique

| Composant | Technologie | Justification |
|-----------|-------------|---------------|
| **Générateur** | Python | Cohérent avec les autres briques |
| **Template engine** | Jinja2 | Génération XML/JSON flexible |
| **XML FCP7** | xml.etree | Standard Python |
| **ExtendScript** | JavaScript | Requis par Premiere |
| **API Serveur** | FastAPI | Cohérent |

### 4.3 Flux de génération

```
1. COLLECTE DES DONNÉES
   │
   ├── Lire media_index.db (Brique 2) → Liste des rushes avec métadonnées
   ├── Lire notes.db (Brique 3) → Notes et favoris
   └── Lire config/luts_mapping.yaml → Mapping caméra → LUT
   │
   ▼
2. PRÉPARATION
   │
   ├── Grouper les rushes par jour/cadreur
   ├── Détecter les groupes multicam (même timecode ± tolérance)
   ├── Associer les LUTs selon le profil couleur
   └── Convertir les notes en markers
   │
   ▼
3. GÉNÉRATION XML/PROJET
   │
   ├── Créer la structure de bins
   ├── Ajouter les clips avec chemins absolus
   ├── Créer les séquences multicam
   ├── Ajouter les markers
   └── Appliquer les effets (LUTs)
   │
   ▼
4. POST-TRAITEMENT
   │
   ├── Générer le script ExtendScript pour liaison proxies
   ├── Empaqueter le projet (.prproj ou bundle)
   └── Générer le rapport de création
```

---

## 5. Génération de projets Premiere Pro

### 5.1 Format XML FCP7

Premiere Pro peut importer des fichiers XML au format Final Cut Pro 7 :

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="5">
  <project>
    <name>PROJECT_2026</name>
    <children>

      <!-- BIN : RUSHES -->
      <bin>
        <name>RUSHES</name>
        <children>

          <!-- BIN : DAY_01 -->
          <bin>
            <name>DAY_01</name>
            <children>

              <!-- BIN : REMI_FX3 -->
              <bin>
                <name>REMI_FX3</name>
                <children>

                  <!-- CLIP -->
                  <clip id="clip_001">
                    <name>001_C0001</name>
                    <duration>7200</duration>
                    <rate><timebase>24</timebase></rate>
                    <media>
                      <video>
                        <track>
                          <clipitem>
                            <file id="file_001">
                              <name>C0001.MP4</name>
                              <pathurl>file:///volume1/PROJECT/RUSHES/DAY_01/REMI/C0001.MP4</pathurl>
                              <rate><timebase>24</timebase></rate>
                              <duration>7200</duration>
                              <timecode>
                                <string>17:30:00:00</string>
                                <frame>0</frame>
                                <displayformat>NDF</displayformat>
                                <rate><timebase>24</timebase></rate>
                              </timecode>
                              <media>
                                <video>
                                  <samplecharacteristics>
                                    <width>3840</width>
                                    <height>2160</height>
                                  </samplecharacteristics>
                                </video>
                              </media>
                            </file>
                          </clipitem>
                        </track>
                      </video>
                    </media>
                    <!-- Markers (notes) -->
                    <marker>
                      <name>Note: Super plan moto</name>
                      <comment>Rémi - Favori</comment>
                      <in>0</in>
                      <out>-1</out>
                    </marker>
                  </clip>

                </children>
              </bin>

            </children>
          </bin>

        </children>
      </bin>

    </children>
  </project>
</xmeml>
```

### 5.2 Générateur Python

```python
# src/editor_assistant/premiere_generator.py

from typing import List, Dict, Optional
from dataclasses import dataclass
from jinja2 import Environment, FileSystemLoader
import xml.etree.ElementTree as ET
from pathlib import Path

@dataclass
class ClipInfo:
    id: str
    name: str
    file_path: str
    proxy_path: Optional[str]
    duration_frames: int
    fps: float
    timecode: str
    width: int
    height: int
    color_profile: str
    cadreur: str
    camera: str
    day: str
    notes: List[str]
    is_favorite: bool

@dataclass
class MulticamGroup:
    id: str
    name: str
    timecode: str
    clips: List[ClipInfo]
    duration_frames: int

class PremiereProjectGenerator:
    """Génère des projets Premiere Pro au format XML FCP7."""

    def __init__(self, template_dir: str = "templates"):
        self.env = Environment(loader=FileSystemLoader(template_dir))

    def generate_project(
        self,
        project_name: str,
        clips: List[ClipInfo],
        multicam_groups: List[MulticamGroup],
        output_path: Path,
        options: Dict = None
    ) -> Path:
        """
        Génère un projet Premiere Pro.

        Args:
            project_name: Nom du projet
            clips: Liste des clips avec métadonnées
            multicam_groups: Groupes multicam pré-calculés
            output_path: Chemin de sortie
            options: Options de génération

        Returns:
            Chemin du fichier généré
        """
        options = options or {}

        # Organiser les clips en structure de bins
        bin_structure = self._organize_clips_to_bins(clips)

        # Préparer les données pour le template
        template_data = {
            "project_name": project_name,
            "bins": bin_structure,
            "multicam_sequences": multicam_groups,
            "clips": clips,
            "options": options
        }

        # Générer le XML
        template = self.env.get_template("premiere_project.xml.j2")
        xml_content = template.render(**template_data)

        # Écrire le fichier
        xml_path = output_path / f"{project_name}.xml"
        with open(xml_path, 'w', encoding='utf-8') as f:
            f.write(xml_content)

        # Générer le script ExtendScript pour les proxies
        if options.get("generate_proxy_script", True):
            self._generate_proxy_script(clips, output_path, project_name)

        return xml_path

    def _organize_clips_to_bins(self, clips: List[ClipInfo]) -> Dict:
        """Organise les clips en structure de bins hiérarchique."""
        structure = {}

        for clip in clips:
            day = clip.day or "NO_DATE"
            cadreur = clip.cadreur or "UNKNOWN"

            if day not in structure:
                structure[day] = {}

            if cadreur not in structure[day]:
                structure[day][cadreur] = []

            structure[day][cadreur].append(clip)

        return structure

    def _generate_proxy_script(
        self,
        clips: List[ClipInfo],
        output_path: Path,
        project_name: str
    ):
        """
        Génère un script ExtendScript pour lier les proxies.

        Ce script doit être exécuté dans Premiere Pro après l'import du XML.
        """
        script_template = '''
// O-GMIT Proxy Linker Script
// Généré automatiquement - Ne pas modifier

(function() {
    var project = app.project;
    var rootItem = project.rootItem;

    // Mapping clip -> proxy
    var proxyMapping = {
        %PROXY_MAPPING%
    };

    function findClipByPath(item, targetPath) {
        if (item.type === ProjectItemType.CLIP) {
            var clipPath = item.getMediaPath();
            if (clipPath && clipPath.indexOf(targetPath) !== -1) {
                return item;
            }
        }

        for (var i = 0; i < item.children.numItems; i++) {
            var result = findClipByPath(item.children[i], targetPath);
            if (result) return result;
        }

        return null;
    }

    function attachProxies() {
        var attached = 0;
        var errors = [];

        for (var originalPath in proxyMapping) {
            var proxyPath = proxyMapping[originalPath];
            var clip = findClipByPath(rootItem, originalPath);

            if (clip) {
                try {
                    clip.attachProxy(proxyPath, 0);
                    attached++;
                } catch (e) {
                    errors.push(originalPath + ": " + e.message);
                }
            }
        }

        alert("Proxies attachés: " + attached + "\\nErreurs: " + errors.length);
        if (errors.length > 0) {
            $.writeln("Erreurs:\\n" + errors.join("\\n"));
        }
    }

    attachProxies();
})();
'''

        # Construire le mapping
        proxy_lines = []
        for clip in clips:
            if clip.proxy_path:
                # Échapper les backslashes pour JavaScript
                original = clip.file_path.replace("\\", "\\\\")
                proxy = clip.proxy_path.replace("\\", "\\\\")
                proxy_lines.append(f'        "{original}": "{proxy}"')

        proxy_mapping = ",\n".join(proxy_lines)
        script_content = script_template.replace("%PROXY_MAPPING%", proxy_mapping)

        script_path = output_path / f"{project_name}_attach_proxies.jsx"
        with open(script_path, 'w', encoding='utf-8') as f:
            f.write(script_content)
```

### 5.3 Template Jinja2

```xml
{# templates/premiere_project.xml.j2 #}
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="5">
  <project>
    <name>{{ project_name }}</name>
    <children>

      <!-- Structure des bins -->
      <bin>
        <name>RUSHES</name>
        <children>
          {% for day, cadreurs in bins.items() %}
          <bin>
            <name>{{ day }}</name>
            <children>
              {% for cadreur, clips in cadreurs.items() %}
              <bin>
                <name>{{ cadreur }}</name>
                <children>
                  {% for clip in clips %}
                  {{ render_clip(clip) }}
                  {% endfor %}
                </children>
              </bin>
              {% endfor %}
            </children>
          </bin>
          {% endfor %}
        </children>
      </bin>

      <!-- Séquences Multicam -->
      {% if multicam_sequences %}
      <bin>
        <name>MULTICAM</name>
        <children>
          {% for mc in multicam_sequences %}
          {{ render_multicam_sequence(mc) }}
          {% endfor %}
        </children>
      </bin>
      {% endif %}

      <!-- Placeholder bins -->
      <bin><name>SEQUENCES</name><children></children></bin>
      <bin><name>GRAPHICS</name><children></children></bin>
      <bin><name>AUDIO</name><children></children></bin>

    </children>
  </project>
</xmeml>

{% macro render_clip(clip) %}
<clip id="clip_{{ clip.id }}">
  <name>{{ clip.name }}</name>
  <duration>{{ clip.duration_frames }}</duration>
  <rate><timebase>{{ clip.fps|int }}</timebase></rate>
  <media>
    <video>
      <track>
        <clipitem>
          <file id="file_{{ clip.id }}">
            <name>{{ clip.name }}</name>
            <pathurl>file://{{ clip.file_path }}</pathurl>
            <rate><timebase>{{ clip.fps|int }}</timebase></rate>
            <duration>{{ clip.duration_frames }}</duration>
            {% if clip.timecode %}
            <timecode>
              <string>{{ clip.timecode }}</string>
              <frame>0</frame>
              <displayformat>NDF</displayformat>
              <rate><timebase>{{ clip.fps|int }}</timebase></rate>
            </timecode>
            {% endif %}
            <media>
              <video>
                <samplecharacteristics>
                  <width>{{ clip.width }}</width>
                  <height>{{ clip.height }}</height>
                </samplecharacteristics>
              </video>
            </media>
          </file>
        </clipitem>
      </track>
    </video>
  </media>
  {% for note in clip.notes %}
  <marker>
    <name>{{ note[:50] }}</name>
    <comment>{{ note }}</comment>
    <in>0</in>
    <out>-1</out>
  </marker>
  {% endfor %}
  {% if clip.is_favorite %}
  <marker>
    <name>⭐ FAVORI</name>
    <comment>Marqué comme favori par {{ clip.cadreur }}</comment>
    <in>0</in>
    <out>-1</out>
  </marker>
  {% endif %}
</clip>
{% endmacro %}

{% macro render_multicam_sequence(mc) %}
<sequence id="multicam_{{ mc.id }}">
  <name>MULTICAM_{{ mc.name }}</name>
  <duration>{{ mc.duration_frames }}</duration>
  <rate><timebase>24</timebase></rate>
  <media>
    <video>
      {% for clip in mc.clips %}
      <track>
        <clipitem>
          <name>{{ clip.cadreur }}_{{ clip.camera }}</name>
          <file id="file_{{ clip.id }}"/>
          <in>0</in>
          <out>{{ clip.duration_frames }}</out>
          <start>0</start>
          <end>{{ clip.duration_frames }}</end>
        </clipitem>
      </track>
      {% endfor %}
    </video>
  </media>
</sequence>
{% endmacro %}
```

---

## 6. Multicam et synchronisation

### 6.1 Détection des groupes multicam

```python
# src/editor_assistant/multicam_detector.py

from typing import List, Dict, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta

@dataclass
class TimecodeInfo:
    clip_id: str
    timecode_str: str
    timecode_frames: int
    fps: float
    cadreur: str
    camera: str

class MulticamDetector:
    """Détecte les groupes de clips pouvant former un multicam."""

    def __init__(self, tolerance_frames: int = 24):  # 1 seconde à 24fps
        self.tolerance = tolerance_frames

    def detect_groups(self, clips: List[TimecodeInfo]) -> List[Dict]:
        """
        Regroupe les clips par timecode similaire.

        Algorithme :
        1. Trier par timecode
        2. Grouper les clips dont le timecode est proche (± tolérance)
        3. Ne garder que les groupes avec >= 2 clips de cadreurs différents
        """
        if not clips:
            return []

        # Trier par timecode
        sorted_clips = sorted(clips, key=lambda c: c.timecode_frames)

        groups = []
        current_group = [sorted_clips[0]]

        for clip in sorted_clips[1:]:
            # Vérifier si le clip est proche du groupe actuel
            group_start = current_group[0].timecode_frames
            group_end = current_group[-1].timecode_frames

            if clip.timecode_frames <= group_end + self.tolerance:
                current_group.append(clip)
            else:
                # Nouveau groupe
                if self._is_valid_multicam(current_group):
                    groups.append(self._create_group(current_group))
                current_group = [clip]

        # Dernier groupe
        if self._is_valid_multicam(current_group):
            groups.append(self._create_group(current_group))

        return groups

    def _is_valid_multicam(self, clips: List[TimecodeInfo]) -> bool:
        """Vérifie si un groupe peut former un multicam valide."""
        if len(clips) < 2:
            return False

        # Doit avoir au moins 2 cadreurs différents
        cadreurs = set(c.cadreur for c in clips)
        return len(cadreurs) >= 2

    def _create_group(self, clips: List[TimecodeInfo]) -> Dict:
        """Crée un groupe multicam à partir des clips."""
        # Nom basé sur le timecode et les participants
        base_tc = clips[0].timecode_str.replace(":", "h", 1).replace(":", "m", 1).replace(":", "s")
        cadreurs = "_".join(sorted(set(c.cadreur for c in clips)))

        return {
            "id": f"mc_{clips[0].timecode_frames}",
            "name": f"{base_tc}_{cadreurs}",
            "timecode": clips[0].timecode_str,
            "clips": clips,
            "duration_frames": max(c.timecode_frames for c in clips) - min(c.timecode_frames for c in clips)
        }
```

### 6.2 Synchronisation par audio (futur)

Pour les clips sans timecode valide, une synchronisation par forme d'onde audio peut être envisagée :

```python
# Concept pour synchronisation audio (implémentation future)

def sync_by_audio(clips: List[AudioTrack]) -> List[Tuple[str, int]]:
    """
    Synchronise les clips par corrélation audio.

    Utilise la corrélation croisée des formes d'onde
    pour trouver le décalage optimal.

    Returns:
        Liste de (clip_id, offset_frames)
    """
    # Nécessite scipy ou librosa
    # Complexe à implémenter correctement
    pass
```

---

## 7. Gestion des LUTs

### 7.1 Mapping caméra → LUT

```yaml
# config/luts_mapping.yaml

# Mapping profil couleur → LUT recommandée
profiles:
  # Sony
  "slog3":
    lut_file: "Sony_SLog3_to_Rec709.cube"
    description: "Sony S-Log3 vers Rec.709"
    cameras: ["FX3", "FX6", "A7S III", "FX9"]

  "slog2":
    lut_file: "Sony_SLog2_to_Rec709.cube"
    description: "Sony S-Log2 vers Rec.709"
    cameras: ["A7S II", "FS7"]

  # DJI
  "dlog":
    lut_file: "DJI_DLog_to_Rec709.cube"
    description: "DJI D-Log vers Rec.709"
    cameras: ["Ronin 4D", "Mavic 3", "Inspire 3"]

  "hlg":
    lut_file: "HLG_to_Rec709.cube"
    description: "HLG vers Rec.709"
    cameras: ["GoPro 12", "DJI Action"]

  # Canon
  "clog3":
    lut_file: "Canon_CLog3_to_Rec709.cube"
    description: "Canon C-Log3 vers Rec.709"
    cameras: ["R5C", "C70", "C300 III"]

  # Blackmagic
  "braw_film":
    lut_file: "BMD_Film_to_Rec709.cube"
    description: "Blackmagic Film vers Rec.709"
    cameras: ["BMPCC 6K", "URSA Mini"]

# Emplacement des fichiers LUT
luts_directory: "/volume1/O-GMIT_Server/luts/"

# LUT par défaut si profil inconnu
default_lut: null  # Ne pas appliquer de LUT si inconnu
```

### 7.2 Application dans le projet

```python
def get_lut_for_clip(clip: ClipInfo, luts_config: Dict) -> Optional[str]:
    """
    Détermine la LUT à appliquer pour un clip.

    Args:
        clip: Informations du clip
        luts_config: Configuration des LUTs

    Returns:
        Chemin de la LUT ou None
    """
    color_profile = clip.color_profile.lower()

    for profile_name, profile_config in luts_config["profiles"].items():
        if profile_name in color_profile:
            lut_file = profile_config["lut_file"]
            luts_dir = luts_config["luts_directory"]
            return f"{luts_dir}/{lut_file}"

    return luts_config.get("default_lut")
```

---

## 8. Intégration des métadonnées

### 8.1 Sources de métadonnées

| Source | Données | Utilisation |
|--------|---------|-------------|
| **Brique 2** | Cadreur, caméra, date, timecode, codec | Organisation des bins |
| **Brique 3** | Notes, favoris, tags | Markers sur les clips |
| **Config** | LUTs, préférences | Effets et paramètres |

### 8.2 Markers depuis les notes

```python
def notes_to_markers(notes: List[Note], clip: ClipInfo) -> List[Dict]:
    """
    Convertit les notes en markers Premiere.

    Les markers sont positionnés au début du clip
    car on ne connaît pas le timecode exact dans le clip.
    """
    markers = []

    for note in notes:
        marker = {
            "name": note.content[:50],  # Limite Premiere
            "comment": f"{note.operator_name}: {note.content}",
            "in_point": 0,  # Début du clip
            "out_point": -1,  # Pas de durée
            "color": "green" if note.is_favorite else "blue"
        }
        markers.append(marker)

    return markers
```

---

## 9. Interface utilisateur

### 9.1 Page Dashboard

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                            EDITOR ASSISTANT                                      │
│                                                                                  │
│   ┌───────────────────────────────────────────────────────────────────────┐     │
│   │                        GÉNÉRATION DE PROJET                            │     │
│   │                                                                        │     │
│   │   Projet : [PROJECT_2026          ▼]                                   │     │
│   │                                                                        │     │
│   │   NLE cible : ⚫ Premiere Pro  ⚪ DaVinci Resolve  ⚪ Final Cut        │     │
│   │                                                                        │     │
│   │   ┌─────────────────────────────────────────────────────────────────┐ │     │
│   │   │  📊 Statistiques du projet                                       │ │     │
│   │   │                                                                  │ │     │
│   │   │   Rushes : 1,234 clips (45.2h de vidéo)                         │ │     │
│   │   │   Proxies : 1,200 / 1,234 (97%)                                 │ │     │
│   │   │   Notes : 89 notes de 3 cadreurs                                │ │     │
│   │   │   Multicam détectés : 12 groupes                                │ │     │
│   │   │                                                                  │ │     │
│   │   └─────────────────────────────────────────────────────────────────┘ │     │
│   │                                                                        │     │
│   │   Options :                                                            │     │
│   │   [✓] Créer les séquences multicam                                    │     │
│   │   [✓] Appliquer les LUTs automatiquement                              │     │
│   │   [✓] Inclure les notes comme markers                                 │     │
│   │   [✓] Générer le script de liaison des proxies                        │     │
│   │                                                                        │     │
│   │   Structure des bins :                                                 │     │
│   │   ⚫ Par Jour / Cadreur  ⚪ Par Cadreur / Jour  ⚪ Personnalisé       │     │
│   │                                                                        │     │
│   │                    ┌──────────────────────┐                            │     │
│   │                    │   🎬 GÉNÉRER PROJET  │                            │     │
│   │                    └──────────────────────┘                            │     │
│   │                                                                        │     │
│   └───────────────────────────────────────────────────────────────────────┘     │
│                                                                                  │
│   ┌───────────────────────────────────────────────────────────────────────┐     │
│   │                      PROJETS GÉNÉRÉS                                   │     │
│   │                                                                        │     │
│   │   📁 PROJECT_2026_2025-12-06_18h30.xml                                │     │
│   │      Généré il y a 2 heures | 1,234 clips | [Télécharger] [Ouvrir]   │     │
│   │                                                                        │     │
│   │   📁 PROJECT_2026_2025-12-05_22h00.xml                                │     │
│   │      Généré hier | 890 clips | [Télécharger] [Supprimer]             │     │
│   │                                                                        │     │
│   └───────────────────────────────────────────────────────────────────────┘     │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 9.2 Workflow utilisateur

```
1. Ouvrir le Dashboard O-GMIT → Page "Editor Assistant"

2. Vérifier les statistiques :
   - Tous les proxies sont générés ?
   - Notes des cadreurs synchronisées ?

3. Configurer les options :
   - Multicam, LUTs, markers

4. Cliquer "Générer Projet"

5. Télécharger les fichiers :
   - PROJECT.xml (projet)
   - PROJECT_attach_proxies.jsx (script)

6. Dans Premiere Pro :
   - File → Import → Choisir le .xml
   - File → Scripts → Exécuter le .jsx

7. Monter !
```

---

## 10. Intégration inter-briques

### 10.1 Données consommées

```python
# Lecture des données depuis les autres briques

async def gather_project_data(project_name: str) -> ProjectData:
    """
    Collecte toutes les données nécessaires pour générer le projet.
    """
    # Brique 2 : Métadonnées des rushes
    rushes = await read_media_index(project_name)  # media_index.db

    # Brique 2 : Chemins des proxies
    proxies = {r.id: r.proxy_path for r in rushes if r.proxy_path}

    # Brique 3 : Notes des cadreurs
    notes = await read_notes(project_name)  # notes.db

    # Matching notes → rushes
    matched_notes = match_notes_to_rushes(notes, rushes)

    return ProjectData(
        rushes=rushes,
        proxies=proxies,
        notes=matched_notes
    )
```

### 10.2 Événements

```python
class Brique4Events:
    PROJECT_GENERATED = "project_generated"
    # Payload: {project_name, nle, file_path, clips_count, timestamp}

    PROJECT_GENERATION_FAILED = "project_generation_failed"
    # Payload: {project_name, error}
```

---

## 11. Extensibilité

### 11.1 Support futur de DaVinci Resolve

```python
class ResolveProjectGenerator:
    """Générateur pour DaVinci Resolve."""

    def generate_project(self, project_name: str, clips: List[ClipInfo]) -> Path:
        """
        Génère un projet Resolve.

        Options :
        1. XML DaVinci (similaire à FCP7)
        2. Script Python via l'API Resolve
        3. Fichier .drp (SQLite)
        """
        # À implémenter
        pass
```

### 11.2 Support futur de Final Cut Pro X

```python
class FCPXMLGenerator:
    """Générateur pour Final Cut Pro X."""

    def generate_fcpxml(self, project_name: str, clips: List[ClipInfo]) -> Path:
        """
        Génère un fichier FCPXML.

        Format bien documenté par Apple.
        """
        # À implémenter
        pass
```

### 11.3 Architecture plugin

Pour faciliter l'ajout de nouveaux NLE :

```python
from abc import ABC, abstractmethod

class NLEGenerator(ABC):
    """Interface pour les générateurs de projets NLE."""

    @abstractmethod
    def generate(self, project_data: ProjectData) -> Path:
        pass

    @abstractmethod
    def get_supported_features(self) -> List[str]:
        """Retourne les fonctionnalités supportées."""
        pass

# Registre des générateurs
NLE_GENERATORS = {
    "premiere": PremiereProjectGenerator,
    "resolve": ResolveProjectGenerator,  # futur
    "fcpx": FCPXMLGenerator,  # futur
}
```

---

## 12. Annexes

### 12.1 Checklist fonctionnelle

- [ ] Générer un XML FCP7 importable dans Premiere
- [ ] Structure de bins par jour/cadreur
- [ ] Chemins de fichiers corrects (absolus)
- [ ] Timecodes préservés
- [ ] Script ExtendScript pour liaison proxies
- [ ] Détection et création des multicam
- [ ] Application automatique des LUTs
- [ ] Notes converties en markers

### 12.2 Limitations connues

| Limitation | Impact | Contournement |
|------------|--------|---------------|
| XML FCP7 limité | Pas toutes les fonctionnalités Premiere | Script ExtendScript complémentaire |
| Multicam XML | Pas de vrai multicam dans FCP7 XML | Créer manuellement ou via script |
| LUTs dans XML | Non supporté directement | Script ExtendScript post-import |
| ExtendScript deprecated | Fin de support 2026 | Migration vers UXP |

### 12.3 Évolutions futures

- Panel UXP natif dans Premiere (remplace ExtendScript)
- Synchronisation audio automatique
- Export direct vers le stockage cloud (Frame.io, etc.)
- Support des effets et transitions prédéfinis

---

*Document de référence - Version 1.0 - 6 décembre 2025*
*Généré avec Claude Code*
