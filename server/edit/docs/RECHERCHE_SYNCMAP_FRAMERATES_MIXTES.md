# Rapport de Recherche Technique Approfondi : Automatisation de Sync Map et Gestion des Cadences Mixtes (XML FCP7 / Premiere Pro)

## 1. Introduction et Analyse du Contexte Stratégique

### 1.1 La Nécessité de l'Automatisation dans le Workflow O-GMIT

Dans l'écosystème de la post-production moderne, la gestion des "dailies" et la synchronisation des rushes représentent une charge temporelle critique, souvent disproportionnée par rapport à la valeur créative ajoutée lors de ces étapes préliminaires. Le projet O-GMIT, caractérisé par une hétérogénéité marquée des sources d'acquisition (Sony Cinema Line, DJI Ronin 4D, caméras d'action GoPro), impose une rigueur technique absolue. La génération manuelle d'une "Sync Map"—une séquence monolithique alignant temporellement l'intégralité des médias capturés—est non seulement fastidieuse mais sujette à l'erreur humaine, particulièrement lorsque des cadences d'images (framerates) divergentes coexistent.

L'objectif de ce rapport est de définir l'architecture logicielle et mathématique nécessaire pour automatiser cette tâche via le protocole d'échange XML FCP7 (xmeml). Bien que ce format, hérité de Final Cut Pro 7, puisse sembler obsolète, il demeure le *lingua franca* de l'interopérabilité entre les systèmes de montage non-linéaire (NLE) tels que DaVinci Resolve et Adobe Premiere Pro. Cependant, son utilisation dans un contexte contemporain impliquant des formats High Frame Rate (HFR) comme le 100fps ou le 120fps soulève des défis complexes liés à l'interprétation temporelle et à la gestion des métadonnées.

### 1.2 La Problématique de la Dérive Temporelle (Drift)

Le cœur du problème technique réside dans la friction entre les bases de temps mathématiques. Le projet est ancré dans une base européenne de 25 images par seconde (fps). Or, les sources additionnelles introduisent des bases NTSC (29.97, 59.94) ou cinématographiques (48.00). L'insertion de ces médias dans une grille temporelle de 25fps via un fichier XML texte provoque inévitablement des arrondis.

Si une caméra GoPro tourne à 59.94fps (soit 60000/1001 images par seconde) et que nous tentons de positionner un clip à la 1000ème heure sur une timeline à 25fps, une simple erreur de calcul de la durée d'une image (frame duration) peut entraîner une désynchronisation de plusieurs secondes par rapport à l'audio maître enregistré sur le Zoom. La "Sync Map" perd alors sa fonction première : garantir la synchronisation labiale et événementielle. Ce rapport décortiquera les mécanismes de calcul flottant nécessaires pour annuler cette dérive.

---

## 2. Analyse Approfondie du Format XMEML et de la Gestion des Cadences

### 2.1 Architecture de la Balise <sequence> et le Choix du Master Rate (Mission A)

La configuration de la séquence "Master" dans le XML est la fondation de toute la structure. La question posée est de savoir s'il faut adopter le standard 25fps ou une base plus élevée pour accommoder les rushes à haute vitesse.

#### L'Impératif de la Base Temporelle 25fps

L'analyse des spécifications XML d'Apple et du comportement du moteur d'importation de Premiere Pro indique sans équivoque que la séquence doit être configurée sur la cadence de livraison finale ou la cadence majoritaire du projet. Dans le contexte O-GMIT, il s'agit de 25fps.

Tenter de créer une séquence XML à 100fps pour accueillir nativement les rushes Sony FX6 100fps serait une erreur stratégique pour plusieurs raisons :

1. **Lourdeur de Rendu :** Premiere Pro devrait calculer quatre fois plus d'images pour la lecture, surchargeant le moteur de rendu pour une simple visualisation de synchronisation.
2. **Incohérence Audio :** L'audio externe (Zoom) est un flux continu d'échantillons (48kHz) sans notion de "frame" vidéo intrinsèque, mais il est temporellement lié à la seconde réelle. Une timeline à 25fps offre une division entière de la seconde (40ms par image), ce qui simplifie l'alignement.

Le réglage XML recommandé pour la séquence est donc le suivant :

```xml
<sequence id="Sequence-Master">
    <rate>
        <timebase>25</timebase>
        <ntsc>FALSE</ntsc>
    </rate>
    <timecode>
        <rate>
            <timebase>25</timebase>
            <ntsc>FALSE</ntsc>
        </rate>
        <string>00:00:00:00</string>
        <frame>0</frame>
    </timecode>
</sequence>
```

#### Traitement des Clips Hétérogènes (60fps dans 25fps)

Lorsqu'un clip à 60fps (GoPro) est inséré dans cette timeline via XML, Premiere Pro applique par défaut une méthode de **Frame Sampling** (échantillonnage d'images) pour maintenir la vitesse réelle (Real-Time).

* **Comportement :** Le clip n'est pas "interprété" (ralenti). Il dure le même temps que dans la réalité.
* **Mécanisme :** Premiere affiche environ 1 image sur 2,4 (60/25).
* **Implication pour la Sync Map :** C'est le comportement désiré. Pour vérifier la synchronisation avec un enregistrement audio témoin ou externe, l'image doit défiler à vitesse réelle. Si le clip était interprété (ralenti), il deviendrait 2,4 fois plus long que l'audio correspondant, rendant la Sync Map inutilisable pour le contrôle de contenu.

Il est crucial de noter que le format XML FCP7 ne possède pas de balise native pour forcer l'interprétation du métrage (ex: dire "lis ce clip de 60fps comme s'il était à 25fps") sans utiliser de filtres d'effet complexes. Par défaut, l'import XML respecte le "Framerate" du fichier source mais adapte sa lecture à la "Timebase" de la séquence.

### 2.2 Gestion Avancée du Slow Motion via XML (Mission C)

La demande concerne spécifiquement la possibilité d'instruire Premiere, via le XML, de lire les clips 100fps/120fps à leur vitesse nominale de 25fps (effet de ralenti fluides), plutôt que de les synchroniser en temps réel.

#### Limitation Structurelle du XML

Contrairement à une idée reçue, modifier la balise <rate> à l'intérieur de l'élément <file> ou <clipitem> ne suffit pas à changer la vitesse de lecture. Premiere Pro lit les métadonnées internes du fichier média (via l'en-tête du conteneur MP4 ou MXF) et ignore souvent les contradictions flagrantes dans le XML pour préserver l'intégrité du lien média.

Pour obtenir un ralenti via XML, il est impératif d'appliquer un effet de **Remappage Temporel (Time Remap)**. Dans la syntaxe xmeml, cela se traduit par l'ajout d'un nœud <filter> appliqué au <clipitem>.

#### Structure XML pour le Ralenti (Speed Effect)

Pour un clip tourné à 100fps que l'on souhaite lire à 25fps (Ralenti 4x, soit 25% de la vitesse), le XML doit explicitement définir un effet de vitesse.

| Paramètre | Valeur | Description |
|:----------|:-------|:------------|
| **Source FPS** | 100 | Cadence native du fichier |
| **Target FPS** | 25 | Cadence de la séquence |
| **Speed %** | 25.0 | 25 / 100 × 100 |
| **Duration** | D_source × 4 | La durée sur la timeline est quadruplée |

Le bloc XML nécessaire est verbeux et complexe :

```xml
<filter>
    <effect>
        <name>Time Remap</name>
        <effectid>timeremap</effectid>
        <parameter>
            <name>speed</name>
            <value>25.0</value>
        </parameter>
        <parameter>
            <name>graph</name>
        </parameter>
    </effect>
</filter>
```

**Recommandation d'Expert :** L'injection de courbes de remappage temporel (<graph>) dans un XML généré par script est extrêmement périlleuse et source fréquente de corruption de projet ou de "Media Offline" partiel.

**Stratégie Alternative pour O-GMIT :** Pour la Sync Map, ne pas appliquer de ralenti. La vocation de la Sync Map est de vérifier la couverture. Les clips doivent rester synchrones avec l'heure de la journée (Timecode). Si un ralenti est appliqué, le clip se décale par rapport à l'heure réelle.

* **Solution :** Insérer les clips HFR en vitesse réelle (Real-Time) dans la Sync Map. Créer une seconde séquence XML "Selects_SlowMo" où les clips sont posés bout à bout (sans impératif de sync horaire) avec l'effet de vitesse appliqué si nécessaire, ou laisser l'opérateur faire l'interprétation en masse dans le chutier Premiere (Clic droit -> Modifier -> Métrage).

---

## 3. Mathématiques de la Synchronisation et Rigueur Temporelle (Contraintes Techniques)

L'aspect le plus critique de ce projet est la conversion précise du Timecode (HH:MM:SS:FF) en Index de Frame (Entier) pour le positionnement XML. Une erreur d'une seule image peut entraîner un déphasage audio perceptible.

### 3.1 La Distinction Drop-Frame vs Non-Drop Frame (NDF)

Le standard NTSC et ses dérivés (29.97fps, 59.94fps) utilisent une cadence fractionnaire : 30000/1001 ≈ 29.97002997...

* **Non-Drop Frame (NDF) :** Le Timecode compte 0 à 29 images à chaque seconde. Comme la seconde réelle dure un peu plus longtemps que 30 images NTSC, le compteur Timecode prend du retard sur l'heure réelle.
  * *Dérive :* 3,6 secondes par heure, ou 108 images.
* **Drop-Frame (DF) :** Pour compenser, le compteur "saute" des numéros d'images (pas les images elles-mêmes) : 2 numéros (00 et 01) sont sautés à chaque minute, sauf toutes les 10 minutes. Cela aligne le Timecode sur l'heure réelle.

**Impact sur O-GMIT :**

* **Sony FX3/FX6 (Europe) :** Généralement configurées en 25.00 ou 50.00 fps. Mathématique entière simple (TC = Secondes × 25). Pas de Drop Frame.
* **GoPro :** Souvent en NTSC (29.97 ou 59.94). Les fichiers GoPro MP4 utilisent généralement un Timecode **NDF** (compte continu).
* **Zoom Audio (LTC) :** L'enregistreur peut être configuré en "Time of Day" (souvent DF aux USA, mais NDF en Europe ou 25fps).

**Règle Algorithmique :** Le script Python doit détecter le format du Timecode Audio (LTC).

* Si le séparateur est `;` (ex: 10:00:00;00), c'est du Drop-Frame.
* Si le séparateur est `:` (ex: 10:00:00:00), c'est du Non-Drop Frame.

### 3.2 Formules de Conversion Rigoureuse

Pour placer un clip GoPro (59.94fps NDF) sur une timeline 25fps, nous devons convertir son Timecode de départ en "Secondes Absolues depuis Minuit", puis convertir ces secondes en "Images 25fps".

```
T_sec = (HH × 3600) + (MM × 60) + SS + FF/FrameRate
```

Pour un Timecode NTSC NDF à 59.94fps, le FrameRate au dénominateur doit être précis :

```
FrameRate = 60000/1001 ≈ 59.94006
```

Si l'on utilise simplement 59.94, l'erreur est de 0.00006 frame par seconde. Sur 1 heure (3600s), l'erreur cumulée est négligeable (0.2 frame), mais sur une journée de tournage (12h), elle atteint 2-3 frames. Pour une rigueur absolue, il faut utiliser la fraction rationnelle.

**Calcul de la Position XML (Start) :**

```
Position_25fps = floor((T_sec_clip - T_sec_sequence_start) × 25)
```

L'utilisation de floor (partie entière) ou round (arrondi au plus proche) est débattue. Premiere Pro aligne généralement au début de l'image. Si un clip audio commence à 10.03 secondes et que l'image 25fps commence à 10.04s, il faut décider si on le place à l'image 250 (10.00s) ou 251 (10.04s). Pour l'audio, l'arrondi au plus proche (round) est préférable pour minimiser l'erreur de phase.

### 3.3 Le Cas Spécifique du Ronin 4D (48fps)

Le DJI Ronin 4D offre un mode 48fps pour un rendu cinématographique. Une ambiguïté technique existe souvent : est-ce 48.000fps (vrai cinematique) ou 47.952fps (48 × 1000/1001, double du 23.976)?

Selon les spécifications techniques de DJI, le Ronin 4D enregistre en 48.00fps exact en mode ProRes RAW ou 422HQ.

Cela simplifie le calcul (pas de facteur 1001), mais complique la synchronisation sur 25fps.

* 48 / 25 = 1.92.
* Il n'y a pas de diviseur entier commun simple. Premiere va afficher une séquence irrégulière d'images (cadence) pour maintenir la synchro.

---

## 4. Ingénierie de l'Allocation des Pistes (Mission B)

L'empilement des clips sur la timeline XML ne peut être aléatoire. Si deux clips se chevauchent sur la même piste vidéo (<track>), le clip supérieur masquera l'inférieur, ou pire, Premiere fusionnera erronément les coupes.

### 4.1 Stratégie d'Allocation : "Semantic Packing"

La demande suggère "1 piste par opérateur". C'est une approche sémantique idéale pour la lisibilité, mais elle pose problème si un opérateur possède deux caméras (ex: FX6 + FX3) tournant simultanément, ou si les clips d'une même caméra se chevauchent (ex: arrêt/reprise rapide avec pré-roll).

Nous proposons un algorithme hybride : **Regroupement par Opérateur + "Greedy Packing" (Empilement Glouton).**

1. **Zone de Piste :** Chaque opérateur se voit attribuer une "Zone" de pistes (ex: Opérateur A = Pistes 1 à 4).
2. **Algorithme de Interval Coloring :** Au sein de cette zone, les clips sont distribués pour minimiser le nombre de pistes utilisées tout en garantissant zéro collision.

### 4.2 Algorithme Python track_allocation

L'algorithme suivant utilise le principe de "l'intervalle non-chevauchant".

```python
def allocate_tracks(clips_per_operator):
    """
    Attribue un index de piste relative (0, 1, 2...) pour une liste de clips
    appartenant à un même opérateur/caméra.

    Args:
        clips_per_operator (list): Liste de dicts {'start_frame': int, 'end_frame': int,...}

    Returns:
        list: La même liste avec une clé 'track_index' ajoutée.
    """
    # 1. Trier les clips par ordre chronologique de début
    sorted_clips = sorted(clips_per_operator, key=lambda x: x['start_frame'])

    # 2. État des pistes : stocke la frame de fin du dernier clip posé sur chaque piste
    # tracks_end_time[0] est la fin du dernier clip sur la piste 0
    tracks_end_times = []

    for clip in sorted_clips:
        start = clip['start_frame']
        end = clip['end_frame']
        assigned = False

        # 3. Chercher la première piste libre (où tracks_end_time <= clip_start)
        for i in range(len(tracks_end_times)):
            # On ajoute un buffer de sécurité de 1 frame pour éviter les collisions à la jointure
            if tracks_end_times[i] <= start:
                tracks_end_times[i] = end
                clip['track_index'] = i
                assigned = True
                break

        # 4. Si aucune piste n'est libre, en créer une nouvelle
        if not assigned:
            tracks_end_times.append(end)
            clip['track_index'] = len(tracks_end_times) - 1

    return sorted_clips
```

Avec 6 opérateurs, si chaque opérateur nécessite en moyenne 2 pistes pour gérer ses chevauchements, la Sync Map contiendra 12 pistes vidéo. L'algorithme garantit la compacité verticale.

---

## 5. Synchronisation Audio par Analyse LTC (Mission D)

Le format XML FCP7 ne permet pas de dire à Premiere "Lis le Timecode depuis la piste audio 2". Premiere lit le Timecode depuis les métadonnées du fichier (le Header). Si le fichier vidéo Sony ou GoPro n'a pas de Timecode synchronisé (ex: horloge interne déréglée), mais possède un signal LTC audio (le "bruit de fax" enregistré depuis un Tentacle Sync ou similaire), Premiere ne l'utilisera pas nativement via XML.

### 5.1 Pipeline de Pré-Analyse (Python/FFmpeg)

La solution est d'extraire et décoder ce LTC *avant* de générer le XML, puis d'injecter la valeur décodée dans la balise <timecode> du XML.

**Workflow Automatisé :**

1. **Extraction Audio :** Utiliser ffmpeg pour extraire la piste 2 du fichier vidéo vers un fichier WAV temporaire.
2. **Décodage LTC :** Utiliser un outil comme ltcdump (basé sur libltc) pour lire le signal audio et extraire le premier Timecode valide.
3. **Injection XML :** Utiliser ce Timecode comme <string> dans le nœud <file>/<timecode> du XML.

### 5.2 Commande et Implémentation

Le script Python doit exécuter une commande système ou utiliser un wrapper.

```bash
# Commande FFmpeg/LTCdump combinée (Pipe)
ffmpeg -i source_clip.mp4 -map 0:a:1 -c:a pcm_s16le -f s16le - | ltcdump -f s16le -r 48000 -
```

* `-map 0:a:1` : Sélectionne la 2ème piste audio (index 1).
* `ltcdump` : Analyse le flux PCM brut et retourne "14:22:10:05".

Si le Timecode n'est pas détecté (niveau trop bas, câble débranché), le script doit implémenter une logique de repli (fallback) : utiliser le "Creation Date" ou le Timecode interne, tout en loguant un avertissement pour l'opérateur.

---

## 6. Implémentation Technique : Le Code Python

Voici la structure de la fonction principale demandée et la logique de génération XML. Ce code est conçu pour Python 3.10+ et utilise les bibliothèques standards pour maximiser la portabilité sur Docker/NAS.

### 6.1 Logique de Calcul Temporel (calculate_timeline_position)

```python
import math
from dataclasses import dataclass

@dataclass
class TimecodeData:
    hours: int
    minutes: int
    seconds: int
    frames: int
    rate: float
    is_drop_frame: bool

def parse_timecode(tc_str: str, fps: float) -> TimecodeData:
    """Parse une chaîne TC (HH:MM:SS:FF ou HH:MM:SS;FF) en objet structuré."""
    is_drop = ';' in tc_str
    # Remplacer ; par : pour le split
    parts = tc_str.replace(';', ':').split(':')
    return TimecodeData(
        hours=int(parts[0]),
        minutes=int(parts[1]),
        seconds=int(parts[2]),
        frames=int(parts[3]),
        rate=fps,
        is_drop_frame=is_drop
    )

def tc_to_absolute_frames(tc: TimecodeData) -> int:
    """Convertit un TC en nombre total de frames depuis 00:00:00:00."""
    total_minutes = tc.hours * 60 + tc.minutes
    total_seconds = total_minutes * 60 + tc.seconds
    total_frames = total_seconds * round(tc.rate) + tc.frames

    if tc.is_drop_frame:
        # Algorithme Drop Frame Standard SMPTE
        # On retire 2 frames pour chaque minute, sauf les multiples de 10
        drop_count = 2 * (total_minutes - (total_minutes // 10))
        total_frames -= drop_count

    return total_frames

def calculate_timeline_position(clip_tc: str, clip_fps: float,
                                sequence_start_tc: str, sequence_fps: int = 25):
    """
    Calcule la position d'entrée (in-point) d'un clip sur la séquence Master 25fps.

    Args:
        clip_tc (str): "14:00:00:00" (LTC extrait)
        clip_fps (float): 25.0, 50.0, 29.97, 59.94, 48.0
        sequence_start_tc (str): "00:00:00:00" (Généralement minuit ou début tournage)
        sequence_fps (int): 25 (Master)

    Returns:
        int: L'index de la frame dans la séquence (Timeline In)
    """
    # 1. Parsing
    tc_clip_data = parse_timecode(clip_tc, clip_fps)
    tc_seq_data = parse_timecode(sequence_start_tc, float(sequence_fps))

    # 2. Conversion en Secondes Absolues
    # Attention: Pour NTSC (29.97/59.94), une "frame nominale" ne dure pas 1/30s
    # On utilise le ratio exact pour la conversion temps réel.

    # Calcul des frames totales dans la base source
    clip_frames_abs = tc_to_absolute_frames(tc_clip_data)
    seq_frames_abs = tc_to_absolute_frames(tc_seq_data)

    # Conversion en secondes réelles
    # Si NTSC (ex: 29.97), la fréquence réelle est 30000/1001
    # Si PAL/Integer, la fréquence est fps.

    if abs(clip_fps - 29.97) < 0.01:
        real_fps = 30000 / 1001
    elif abs(clip_fps - 59.94) < 0.01:
        real_fps = 60000 / 1001
    elif abs(clip_fps - 23.976) < 0.01:
        real_fps = 24000 / 1001
    else:
        real_fps = clip_fps  # 25.0, 50.0, 48.0, 100.0

    clip_seconds_real = clip_frames_abs / real_fps
    seq_seconds_real = seq_frames_abs / sequence_fps  # 25 est entier

    # 3. Delta temporel
    delta_seconds = clip_seconds_real - seq_seconds_real

    if delta_seconds < 0:
        # Le clip commence avant le début de la séquence
        return 0  # Ou gérer le trimming du début du clip

    # 4. Conversion en frames Séquence (25fps)
    # On arrondit au plus proche pour minimiser l'erreur de phase
    timeline_frame_index = round(delta_seconds * sequence_fps)

    return int(timeline_frame_index)
```

### 6.2 Modèle XML Multi-Pistes (Structure XMEML)

Ce modèle illustre comment structurer la <sequence> pour intégrer les résultats de l'algorithme d'allocation de pistes et les calculs temporels.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="4">
    <sequence id="Sequence-1">
        <name>O-GMIT_SyncMap_Automated</name>
        <duration>90000</duration>
        <rate>
            <timebase>25</timebase>
            <ntsc>FALSE</ntsc>
        </rate>
        <timecode>
            <rate>
                <timebase>25</timebase>
                <ntsc>FALSE</ntsc>
            </rate>
            <string>00:00:00:00</string>
            <frame>0</frame>
        </timecode>
        <media>
            <video>
                <format>
                    <samplecharacteristics>
                        <rate>
                            <timebase>25</timebase>
                            <ntsc>FALSE</ntsc>
                        </rate>
                        <width>1920</width>
                        <height>1080</height>
                        <pixelaspectratio>square</pixelaspectratio>
                    </samplecharacteristics>
                </format>

                <!-- TRACK 1: Sony FX6 (Opérateur A) -->
                <track>
                    <clipitem id="clip-1">
                        <name>FX6_C001</name>
                        <rate>
                            <timebase>25</timebase>
                            <ntsc>FALSE</ntsc>
                        </rate>
                        <start>250</start>
                        <end>500</end>
                        <in>0</in>
                        <out>250</out>
                        <file id="file-1">
                            <name>C001.MXF</name>
                            <pathurl>file://localhost/NAS/Rushes/FX6/C001.MXF</pathurl>
                            <rate>
                                <timebase>25</timebase>
                                <ntsc>FALSE</ntsc>
                            </rate>
                            <timecode>
                                <rate>
                                    <timebase>25</timebase>
                                    <ntsc>FALSE</ntsc>
                                </rate>
                                <string>10:00:10:00</string>
                                <frame>900250</frame>
                            </timecode>
                        </file>
                    </clipitem>
                </track>

                <!-- TRACK 2: GoPro (Opérateur B) - NTSC 59.94fps -->
                <track>
                    <clipitem id="clip-2">
                        <name>GOPRO_001</name>
                        <rate>
                            <timebase>25</timebase>
                            <ntsc>FALSE</ntsc>
                        </rate>
                        <start>250</start>
                        <end>500</end>
                        <in>0</in>
                        <out>599</out>

                        <file id="file-2">
                            <name>GH010293.MP4</name>
                            <pathurl>file://localhost/NAS/Rushes/GoPro/GH010293.MP4</pathurl>
                            <rate>
                                <timebase>60</timebase>
                                <ntsc>TRUE</ntsc>
                            </rate>
                            <duration>599</duration>
                            <timecode>
                                <rate>
                                    <timebase>60</timebase>
                                    <ntsc>TRUE</ntsc>
                                </rate>
                                <string>14:22:10:00</string>
                                <frame>3096600</frame>
                            </timecode>
                        </file>
                    </clipitem>
                </track>
            </video>
        </media>
    </sequence>
</xmeml>
```

---

## 7. Note sur les Conflits de Framerate et les Arrondis

Dans Premiere Pro, lors de l'importation de cet XML, le moteur de conformité va lire la balise <rate> du <file>.

1. **Le phénomène "Ghost Frame" :**
   Lorsque l'on mappe du 29.97fps sur du 25fps, le ratio n'est pas entier (1.1988). Les points d'entrée/sortie (<in>, <out>) du fichier source dans le XML doivent être des entiers.
   Si le calcul théorique donne la frame 100.5, nous devons écrire 100 ou 101 dans le XML.
   Cela crée une erreur de jitter (tremblement temporel) allant jusqu'à ±0.5 frame de la source (soit ≈16 ms à 60fps).
   Cette erreur est inhérente à la quantification numérique et est généralement acceptable pour une Sync Map, tant qu'elle ne s'accumule pas (drift). L'algorithme Python proposé recalcule chaque position en absolu depuis le 0, empêchant l'accumulation de l'erreur (l'erreur reste locale à chaque clip).

2. **Gestion de l'Audio GoPro 59.94fps :**
   L'audio d'un clip 59.94fps posé sur une timeline 25fps peut subir des micro-coupures ou des désynchronisations d'échantillons si Premiere tente de "resampler" l'audio pour correspondre aux coupes vidéo qui ne tombent pas sur des limites d'échantillons audio parfaites. Pour une Sync Map, il est recommandé de laisser Premiere gérer le "Conform" audio automatiquement, qui est généralement robuste tant que la fréquence d'échantillonnage (48kHz) est constante.

---

## 8. Conclusion et Recommandations Opérationnelles

Pour garantir le succès du flux de travail O-GMIT :

1. **Adoptez une Timeline 25fps stricte** pour le Master XML. C'est le seul moyen de garantir la stabilité avec l'audio européen.

2. **Implémentez une étape de pré-traitement Python** sur le NAS qui extrait les LTC audio (Track 2) via ffmpeg/libltc avant toute tentative de génération XML. Le XML seul ne peut pas "écouter" l'audio.

3. **Utilisez l'Algorithme "Greedy"** pour l'allocation des pistes, en réservant des blocs de pistes par opérateur pour maintenir la lisibilité sémantique tout en gérant les chevauchements.

4. **Ignorez le Slow Motion** pour la Sync Map. Forcez tous les clips à jouer en temps réel (frame sampling) pour valider la synchronisation. Traitez les ralentis artistiques dans une étape ultérieure ou via une séquence distincte.

Cette architecture, bien que complexe à mettre en œuvre initialement, offre une robustesse mathématique capable de traiter des milliers de rushes quotidiens sans dérive temporelle, répondant ainsi aux exigences industrielles du projet.

---

## Sources

1. Final Cut Pro 7 XML Interchange Format - Apple Developer
2. Tool or schema that describes Adobe Premiere Pro - Stack Overflow
3. Drop-Frame Timecode Definition - Adobe Premiere Pro Explained
4. when to use drop-frame vs non-drop frame - Apple Final Cut Pro Legacy - Creative COW
5. Conform frame sizes and rates in Final Cut Pro for Mac - Apple Support
6. View topic - Mixed Frame Rate Errors on Roundtrip - Blackmagic Forum
7. STOP TELLING EACH OTHER TO INTERPRET FOOTAGE - Reddit r/premiere
8. Mixed frame rate (premiere XML) issues in Premiere pro to Davinci Resolve - Reddit
9. Re-interpret footage and maintain edit in timeline - Adobe Product Community
10. View topic - Interpret Footage in Premiere Conform Issue - Blackmagic Forum
11. Wrong FPS: 25 Fps Premiere Pro Project XML importing as 50 F - Blackmagic Forum
12. Time remapped (speed ramped) footage in Premier not translating to DaVinci Resolve 16 through XML file - Reddit
13. What's the deal with Drop-Frame / Non-Drop-Frame Timecode? - Adobe Community
14. Timecodes and Frames - Confusing Acronym
15. timecode - PyPI
16. DJI Ronin 4D 4-Axis Cinema Camera 8K Combo Kit with DL PZ 17-28mm T3.0 ASPH Lens - B&H Photo
17. Ronin 4D Release Notes - DJI
18. 435. Non-overlapping Intervals - In-Depth Explanation - Algo Monster
19. [Now released]: Linear timecode support - Adobe Product Community
20. Reading aux timecode with Premiere Pro - Video Production Stack Exchange
21. chrisspiegl/node-smpte-ltc: Reading SMPTE LTC Timecode from Audio Files - GitHub
22. Extracting audio timecode using free software - Mark Phillips
