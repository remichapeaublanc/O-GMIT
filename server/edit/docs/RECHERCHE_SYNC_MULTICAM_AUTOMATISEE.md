# **Rapport Technique Exhaustif : Architecture et Implémentation du Système O-GMIT pour la Synchronisation Multicaméras Automatisée**

## **1. Introduction et Périmètre du Projet**

### **1.1 Contexte Opérationnel et Enjeux du Projet O-GMIT**

Le projet O-GMIT (Automatisation de la Gestion des Médias et de l'Intégration Temporelle) s'inscrit dans une logique de modernisation des flux de post-production audiovisuelle. Dans un environnement de production contemporain, la multiplication des sources de captation hétérogènes constitue un défi technique majeur. Les productions actuelles mélangent fréquemment des caméras de cinéma numérique (ARRI, RED, Sony Venice) disposant d'entrées Timecode (TC) dédiées, des boîtiers hybrides (DSLR/Mirrorless) enregistrant le TC sous forme de signal audio (LTC), et des dispositifs grand public ou d'action (GoPro, Drones) dépourvus de toute référence temporelle standardisée.

La problématique centrale réside dans la réconciliation temporelle de ces actifs numériques sans intervention manuelle chronophage. L'objectif est de concevoir une architecture logicielle capable de fonctionner en totale autonomie sur un serveur de stockage en réseau (NAS) sous Linux, en mode déconnecté ("offline"), pour ingérer, analyser, synchroniser et livrer des séquences prêtes au montage pour Adobe Premiere Pro.

Ce rapport analyse la viabilité technique des différents moteurs de synchronisation, les stratégies de pontage vers les logiciels de montage non linéaire (NLE), et propose une architecture de référence basée sur des composants open-source et des scripts Python avancés.

### **1.2 Objectifs Techniques et Contraintes Structurelles**

L'analyse se concentre sur la résolution de trois vecteurs de synchronisation distincts qui doivent cohabiter au sein du même pipeline :

1. **Synchronisation par Métadonnées (Timecode Interne) :** Exploitation des balises standards (QuickTime tmcd, MP4 metadata) pour les caméras professionnelles.
2. **Synchronisation par Analyse de Signal (LTC Audio) :** Décodage algorithmique du signal Manchester Biphase enregistré sur les pistes audio des caméras semi-professionnelles.
3. **Synchronisation par Analyse Spectrale (Waveform) :** Alignement basé sur la corrélation croisée des formes d'onde audio pour les caméras "orphelines" de TC.

La contrainte d'un déploiement sur un réseau local hors ligne impose une rigueur particulière dans le choix des dépendances logicielles. L'architecture doit exclure tout appel API vers des services cloud (type AWS Transcribe ou services de sync en ligne) et garantir que l'intégralité du traitement — du décodage des codecs propriétaires à l'analyse DSP (Digital Signal Processing) — s'exécute localement.

## ---

**2. Analyse Approfondie des Moteurs de Synchronisation Pilotables (CLI/API)**

Cette section évalue les technologies capables de constituer le "cœur" du réacteur O-GMIT, en mettant l'accent sur leur pilotage en ligne de commande (CLI) ou via API Python dans un environnement Linux "headless" (sans interface graphique).

### **2.1 Le Duo FFmpeg et Libltc : L'Approche "Bare Metal"**

L'association de FFmpeg pour la manipulation des conteneurs et de libltc pour l'analyse du signal constitue la solution la plus légère et la plus flexible pour le traitement du LTC audio.

#### **2.1.1 Mécanique d'Extraction et de Décodage**

Le Linear Timecode (LTC) est un standard SMPTE encodant l'information temporelle (HH:MM:SS:FF) sous forme de signal audio modulé. Pour qu'un système automatisé puisse l'exploiter, il doit d'abord l'isoler.

L'analyse des capacités de FFmpeg démontre qu'il agit comme un démultiplexeur universel. Le pipeline technique recommandé est le suivant :

1. **Extraction Sélective :** FFmpeg extrait le flux audio spécifique (souvent le canal droit ou une piste auxiliaire) contenant le "grésillement" caractéristique du LTC.
2. **Transcodage PCM :** Le flux est converti en un format brut (RAW PCM, s16le), échantillonné impérativement à 48 kHz. Cette étape est cruciale car libltc est sensible à la fréquence d'échantillonnage ; une inadéquation (par exemple, analyser du 44.1 kHz comme du 48 kHz) entraînerait une dérive temporelle (drift) rendant la synchronisation invalide après quelques minutes.
3. **Analyse via Libltc :** La bibliothèque libltc (souvent pilotée via l'utilitaire ltcdump) analyse ce flux binaire. Elle détecte les mots de synchronisation (sync words) du protocole SMPTE 12M et décode les bits de données pour reconstruire le Timecode de départ et le débit d'images (framerate).

**Insight Technique :** L'analyse révèle que le signal LTC enregistré sur des caméras non dédiées est souvent "sale" (clipping, niveau trop bas, ou filtrage passe-haut appliqué par le préampli micro). L'utilisation de filtres audio FFmpeg en pré-traitement (normalisation, filtre passe-bas pour éliminer le bruit haute fréquence) est souvent nécessaire pour garantir un décodage fiable par libltc.

#### **2.1.2 Ré-injection des Métadonnées (Metadata Injection)**

Une fois le Timecode de départ (Start TC) identifié, le défi est de le réinscrire dans le fichier vidéo de manière pérenne.

* **Conteneurs QuickTime (.MOV) :** C'est le format le plus robuste pour le TC. Il utilise un atome spécifique tmcd (Timecode Track). FFmpeg permet d'écrire cette piste via l'option `-write_tmcd on` ou en définissant le timecode global avec `-timecode HH:MM:SS:FF`. Cependant, il faut veiller à la cohérence du timescale. Si le timescale du fichier vidéo est de 24000 (pour du 24fps) et que le tmcd est écrit avec un timescale de 2997, Adobe Premiere Pro risque d'interpréter une dérive ou d'afficher un TC erroné.
* **Conteneurs MP4 :** Le standard MP4 est moins rigoureux. Bien que FFmpeg puisse écrire des métadonnées globales, Adobe Premiere Pro privilégie souvent ses propres handlers de métadonnées (XMP) ou ignore le TC standard dans les MP4 grand public. La recommandation forte pour le projet O-GMIT est de procéder à un "re-wrap" (changement de conteneur sans réencodage vidéo) de MP4 vers MOV lors de l'étape d'ingest, afin de garantir l'intégrité de la piste tmcd pour la suite de la chaîne de post-production.

### **2.2 Analyse Spectrale et Synchronisation par Waveform (Python)**

Pour les sources dépourvues de tout Timecode, la synchronisation repose sur la comparaison des formes d'onde audio. Cette méthode est mathématiquement intensive et nécessite des bibliothèques scientifiques optimisées.

#### **2.2.1 Fondements Mathématiques : Corrélation Croisée et FFT**

La méthode de référence est la corrélation croisée (Cross-Correlation). Elle mesure la similarité entre deux signaux (l'audio de référence de l'ingénieur son et l'audio témoin de la caméra) en fonction d'un décalage temporel t. Le pic de cette fonction indique le décalage précis de synchronisation.

Cependant, le calcul direct dans le domaine temporel est d'une complexité algorithmique O(N²), ce qui est prohibitif pour des fichiers longs. L'approche moderne, utilisée par les bibliothèques Python performantes, exploite le théorème de convolution : la corrélation dans le domaine temporel équivaut à une multiplication dans le domaine fréquentiel. En utilisant la Transformée de Fourier Rapide (FFT), la complexité chute à O(N log N).

#### **2.2.2 Écosystème des Librairies Python**

L'analyse met en évidence plusieurs candidats pour le moteur DSP (Digital Signal Processing) du projet O-GMIT :

1. **Librosa** :
   * *Rôle :* Bibliothèque de référence pour l'analyse musicale et audio.
   * *Avantage :* Offre des outils de haut niveau pour extraire des caractéristiques robustes au bruit, comme les MFCC (Mel-Frequency Cepstral Coefficients) ou les Chroma Features. Plutôt que de comparer les ondes brutes (très sensibles au bruit de fond et à la différence de qualité de micro), comparer les MFCCs permet une synchronisation beaucoup plus fiable.
   * *Usage O-GMIT :* Idéal pour le pré-traitement et l'extraction de "fingerprints" audio temporels.

2. **Scipy.signal** :
   * *Rôle :* Calcul scientifique pur.
   * *Avantage :* Fournit les fonctions correlate et correlation_lags optimisées via FFT. C'est le moteur de calcul brut le plus rapide disponible en Python pur.
   * *Usage O-GMIT :* À utiliser pour le calcul final du décalage (offset) une fois les signaux préparés.

3. **Audio-Offset-Finder** :
   * *Rôle :* Outil clé en main combinant FFmpeg et Librosa.
   * *Analyse :* Ce projet encapsule exactement la logique requise : il convertit les fichiers, extrait les MFCCs, calcule la corrélation croisée et retourne un offset en secondes avec un "score de confiance". C'est une base de code idéale pour O-GMIT, nécessitant peu d'adaptation pour fonctionner dans une boucle de traitement par lots (batch processing).

4. **Limites de Chromaprint / AcoustID** :
   * Bien que citées dans la recherche, ces technologies sont conçues pour l'identification de contenu (reconnaître *quelle* chanson joue) et non pour l'alignement temporel précis (reconnaître *quand* elle joue à la milliseconde près). Les "fingerprints" générés sont souvent trop grossiers pour la synchronisation labiale (lip-sync). Elles sont donc écartées pour ce projet.

### **2.3 DaVinci Resolve : Une Piste Complexe pour le "Headless"**

L'utilisation de DaVinci Resolve comme moteur de calcul (via son API Python) sur un serveur Linux présente des défis structurels majeurs.

#### **2.3.1 Capabilities de l'API**

L'API de Resolve (activable via les variables d'environnement RESOLVE_SCRIPT_API) offre des fonctions puissantes comme MediaPool.ImportMedia, CreateTimelineFromClips, et depuis peu, des méthodes pour tenter une synchronisation automatique.

#### **2.3.2 L'Obstacle de l'Interface Graphique (GUI)**

Le point bloquant critique identifié est que DaVinci Resolve, même lancé avec l'argument `-nogui` (mode "headless"), conserve une dépendance forte aux bibliothèques graphiques (OpenGL/CUDA/Metal) et au système de fenêtrage (X11 sur Linux).

Pour fonctionner sur un NAS ou un serveur Dockerisé, il faudrait :

1. Installer un serveur X virtuel (Xvfb).
2. Disposer d'un GPU dédié puissant (NVIDIA) avec les drivers propriétaires installés dans le conteneur.
3. Gérer l'authentification de la licence (dongle USB ou clé logicielle), ce qui est complexe en déploiement automatisé.

Cette lourdeur infrastructurelle rend Resolve peu pertinent comme simple "moteur de préparation" pour un projet qui se veut léger et autonome comme O-GMIT. Il est plus judicieux de répliquer la logique de synchronisation en Python pur (via scipy/librosa) plutôt que de maintenir une instance lourde de Resolve uniquement pour cette tâche.

### **2.4 Tentacle Sync Studio : Une Solution Fermée**

L'analyse de "Tentacle Sync Studio" confirme qu'il s'agit d'une application macOS propriétaire "Walled Garden".

* **Pas de CLI/API :** Aucune interface en ligne de commande ou SDK public n'est documenté. L'automatisation n'est possible que via des scripts UI (AppleScript) simulant des clics de souris, ce qui est incompatible avec un environnement serveur Linux.
* **Conclusion :** Bien que son algorithme de sync soit excellent, il ne peut pas être intégré au backend O-GMIT.

## ---

**3. Architecture du Bridge Adobe Premiere Pro**

Puisque le moteur O-GMIT opère en externe, il doit transmettre les résultats de la synchronisation à Premiere Pro. L'analyse des méthodes d'intégration révèle une limitation critique de l'API native d'Adobe.

### **3.1 Les Limites de l'ExtendScript et de l'API CEP**

L'automatisation interne de Premiere Pro repose sur ExtendScript (un dérivé obsolète d'ECMAScript 3). La recherche confirme de manière exhaustive qu'il n'existe aucune API exposée pour créer programmatiquement une "Séquence Multicaméra Source".

L'objet ProjectItem en ExtendScript ne possède pas de méthode createMulticam(). Les développeurs de plugins contournent souvent cela en manipulant le fichier projet directement ou en générant des fichiers d'échange XML.

Il est donc impossible d'envoyer une commande directe du type "Premiere, synchronise ces 3 clips par waveform". O-GMIT doit effectuer le calcul en amont et livrer le résultat sous une forme pré-digérée.

### **3.2 La Stratégie du XML FCP7 (xmeml) et de la "Sync Map"**

La solution universelle pour contourner l'absence d'API Multicam est l'utilisation du format d'échange **Final Cut Pro 7 XML (xmeml)**. Ce format, bien que daté, est le standard de facto pour décrire des structures de montage complexes (timelines) compréhensibles par Premiere Pro.

#### **3.2.1 Concept de la "Sync Map" (Carte de Synchronisation)**

Au lieu de chercher à créer un objet "Multicam" (qui est une structure interne complexe et propriétaire d'Adobe), O-GMIT doit générer une séquence XML structurée comme une **Sync Map**.

**Définition de la Sync Map générée par O-GMIT :**

* C'est une séquence standard (Timeline).
* Chaque source (Cam A, Cam B, Son Externe) est affectée à une piste vidéo/audio dédiée (V1/A1, V2/A2, etc.).
* Les clips sont positionnés sur l'axe temporel à leur **temps absolu** exact (déterminé par le Timecode ou l'offset Waveform calculé par O-GMIT).
* Les silences ou absences de tournage sont représentés par des vides (Gaps) dans la timeline.

**Workflow de l'utilisateur final :**

1. L'utilisateur importe le fichier XML généré par O-GMIT dans Premiere Pro.
2. Il obtient une séquence "Sync Map" où tous les rushes sont visuellement alignés verticalement.
3. Il glisse cette séquence dans son chutier source ou utilise la fonction "Créer une séquence source multicaméra" à partir de cette timeline préparée (une action manuelle triviale de quelques secondes).

#### **3.2.2 Structure Technique du XML**

La génération du XML doit respecter strictement la DTD xmeml version 4 ou 5. Les points de vigilance identifiés sont :

* **`<rate>` (Base de temps) :** La base de temps de la séquence XML (ex: 25 fps) doit correspondre exactement à celle des rushes. Une erreur ici (ex: 23.976 vs 24) entraînera une désynchronisation progressive (drift).
* **`<file id="...">` :** Chaque fichier source doit être déclaré une seule fois avec un ID unique, et référencé par les `<clipitem>`.
* **`<pathurl>` :** Le chemin vers le fichier média. Sur un NAS, il faudra veiller à ce que le chemin écrit dans le XML soit traduisible par la machine de montage ou utiliser des chemins relatifs si le XML est placé à la racine des médias.
* **`<timecode>` :** L'élément `<string>` doit contenir le TC source exact pour permettre le "Relink" futur.

## ---

**4. Architecture Système Recommandée et Dockerisation**

Pour répondre à l'exigence d'un fonctionnement sur réseau local off-line, l'architecture doit être autonome et modulaire.

### **4.1 Architecture Micro-Services sur NAS**

L'application O-GMIT devrait être structurée autour d'un conteneur Docker principal orchestrant plusieurs modules Python.

1. **Module Watchdog (Surveillance) :** Utilise la librairie Python watchdog pour détecter l'ajout de nouveaux dossiers de rushes sur le volume du NAS.
2. **Module Ingest & Analysis :**
   * Scan récursif des fichiers.
   * Utilisation de ffprobe pour extraire les métadonnées techniques (Durée, Codec, TC Start, Canaux Audio).
   * Décision de routage : Le fichier a-t-il un TC valide? Si non, est-ce une piste audio candidat au LTC? Sinon, c'est un candidat Waveform.
3. **Module Processing (Le cœur du calcul) :**
   * Exécute l'extraction LTC via ffmpeg + libltc.
   * Exécute la synchronisation Waveform via audio-offset-finder (basé sur librosa/scipy).
   * Ce module doit utiliser le multiprocessing Python pour traiter plusieurs paires de fichiers en parallèle, exploitant les multiples cœurs CPU du NAS.
4. **Module Export :** Génère le fichier .xml final.

### **4.2 Spécifications du Conteneur Docker (Dockerfile)**

Le Dockerfile doit être construit pour inclure toutes les dépendances compilées, car aucun téléchargement ne sera possible après installation (offline).

* **Image de base :** python:3.10-slim-bullseye (Compromis idéal entre légèreté et compatibilité binaire).
* **Dépendances Système (apt-get) :**
  * ffmpeg (Traitement vidéo/audio).
  * libltc-dev (Librairie C pour le timecode).
  * libsndfile1 (Requis par soundfile/librosa pour lire les wav).
  * build-essential (Pour compiler certaines extensions Python).
* **Dépendances Python (pip) :**
  * numpy, scipy (Calcul matriciel et FFT).
  * librosa (Analyse audio avancée).
  * lxml (Génération XML performante).
  * watchdog (Surveillance système de fichiers).
  * audio-offset-finder (Librairie de sync).

**Stratégie Offline :** Lors du build de l'image (sur une machine connectée), toutes les roues (wheels) Python doivent être téléchargées. L'image finale contient tout le nécessaire. Le déploiement sur le NAS se fait via docker load d'une image tarball, sans requérir de docker pull.

## ---

**5. Détails d'Implémentation et Exemples de Code Python**

Cette section fournit les briques logiques concrètes pour l'implémentation.

### **5.1 Extraction Automatisée du LTC Audio**

L'approche optimale utilise un *pipe* pour éviter d'écrire des fichiers WAV intermédiaires sur le disque, économisant les I/O du NAS.

```python
import subprocess
import re

def extract_ltc_from_video(video_path, audio_channel_index=0):
    """
    Extrait et décode le Timecode Audio (LTC) d'un fichier vidéo.

    Args:
        video_path (str): Chemin vers le fichier vidéo source.
        audio_channel_index (int): Index du canal à analyser (0 = gauche/piste 1).

    Returns:
        str: Le timecode de départ détecté (HH:MM:SS:FF) ou None.
    """

    # 1. Commande FFmpeg pour extraire le canal spécifique en PCM brut (s16le)
    # -ar 48000 : Rééchantillonnage impératif pour la compatibilité libltc
    # -ac 1 : Downmix en mono pour l'analyse
    ffmpeg_cmd = [
        'ffmpeg', '-i', video_path,
        '-map', f'0:a:{audio_channel_index}',
        '-ar', '48000', '-ac', '1',
        '-f', 's16le', '-'
    ]

    # 2. Commande ltcdump pour lire depuis STDIN
    # On suppose ici un framerate de 25, idéalement détecté via ffprobe au préalable
    ltcdump_cmd = ['ltcdump', '-', '-f', '25']

    try:
        # Création du pipeline
        p1 = subprocess.Popen(ffmpeg_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        p2 = subprocess.Popen(ltcdump_cmd, stdin=p1.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        # Permet à p1 de recevoir un SIGPIPE si p2 se termine prématurément
        p1.stdout.close()

        output, error = p2.communicate()

        if output:
            output_str = output.decode('utf-8')
            # Regex simple pour capturer le motif TC
            match = re.search(r'(\d{2}:\d{2}:\d{2}:\d{2})', output_str)
            if match:
                return match.group(1)

        return None

    except Exception as e:
        print(f"Erreur critique lors de l'extraction LTC : {e}")
        return None
```

### **5.2 Synchronisation Waveform (Logique Simplifiée)**

Ce script illustre l'utilisation de la corrélation croisée pour trouver le décalage.

```python
import librosa
import numpy as np
from scipy import signal

def calculate_sync_offset(file_ref, file_target, sr=8000, duration=120):
    """
    Calcule le décalage temporel pour aligner file_target sur file_ref.

    Args:
        sr (int): Taux d'échantillonnage réduit (8kHz) pour accélérer le calcul.
        duration (int): Analyse seulement les X premières secondes pour optimiser la RAM.

    Returns:
        float: Offset en secondes. (Positif = target démarre APRES ref).
    """
    # Chargement et conversion en mono
    y_ref, _ = librosa.load(file_ref, sr=sr, mono=True, duration=duration)
    y_target, _ = librosa.load(file_target, sr=sr, mono=True, duration=duration)

    # Normalisation (Z-score) pour rendre la corrélation robuste aux différences de volume
    y_ref = (y_ref - np.mean(y_ref)) / np.std(y_ref)
    y_target = (y_target - np.mean(y_target)) / np.std(y_target)

    # Corrélation croisée utilisant la FFT (Fast Fourier Transform) pour la vitesse
    correlation = signal.correlate(y_ref, y_target, mode='full', method='fft')

    # Trouver le point de corrélation maximale (le meilleur alignement)
    lags = signal.correlation_lags(len(y_ref), len(y_target), mode='full')
    lag_samples = lags[np.argmax(correlation)]

    # Conversion échantillons -> secondes
    offset_seconds = -lag_samples / sr

    return offset_seconds
```

### **5.3 Génération du XML pour Premiere (Bridge Automation)**

Ce snippet montre comment construire la structure `<sequence>` et `<track>` pour créer la "Sync Map".

```python
import xml.etree.ElementTree as ET

def generate_fcp7_xml(clips_data, output_path, project_name="O-GMIT_Sync"):
    """
    Génère un XML FCP7 'Sync Map' avec les clips positionnés sur des pistes parallèles.
    clips_data: Liste de dictionnaires {'path': str, 'start_frame': int, 'track_index': int,...}
    """
    # Racine xmeml
    root = ET.Element("xmeml", version="4")
    sequence = ET.SubElement(root, "sequence")
    ET.SubElement(sequence, "name").text = project_name

    # Définition du rate (ex: 25 fps) - CRUCIAL pour éviter le drift
    rate = ET.SubElement(sequence, "rate")
    ET.SubElement(rate, "timebase").text = "25"
    ET.SubElement(rate, "ntsc").text = "FALSE"

    media = ET.SubElement(sequence, "media")
    video = ET.SubElement(media, "video")

    # Organisation par pistes (Tracks)
    tracks_dict = {}  # Map track_index -> track_element

    for clip in clips_data:
        t_idx = clip['track_index']
        if t_idx not in tracks_dict:
            track = ET.SubElement(video, "track")
            tracks_dict[t_idx] = track
        else:
            track = tracks_dict[t_idx]

        # Création du ClipItem
        clipitem = ET.SubElement(track, "clipitem")
        ET.SubElement(clipitem, "name").text = clip['filename']

        # Positionnement Temporel Absolu
        ET.SubElement(clipitem, "start").text = str(clip['start_frame'])
        ET.SubElement(clipitem, "end").text = str(clip['start_frame'] + clip['duration_frames'])

        # Lien vers le fichier physique (File Node)
        file_node = ET.SubElement(clipitem, "file", id=clip['file_id'])
        ET.SubElement(file_node, "pathurl").text = f"file://localhost{clip['path']}"

        # Timecode Source (pour que Premiere garde le lien avec le fichier original)
        tc_node = ET.SubElement(file_node, "timecode")
        ET.SubElement(tc_node, "string").text = clip['source_tc']  # Ex: 10:00:00:00

    # Écriture du fichier
    tree = ET.ElementTree(root)
    tree.write(output_path, encoding="UTF-8", xml_declaration=True)
    print(f"XML généré : {output_path}")
```

## ---

**6. Tableau Comparatif des Solutions Techniques**

| Critère | Solution A (Recommandée) : Moteur Python Custom | Solution B : DaVinci Resolve API | Solution C : Adobe ExtendScript | Solution D : Tentacle Sync Studio |
|---------|------------------------------------------------|----------------------------------|--------------------------------|-----------------------------------|
| **Compatibilité OS** | **Native Linux** (Docker friendly) | Linux (nécessite GPU & X11) | Windows / macOS uniquement | macOS uniquement |
| **Mode Offline** | **Total** (Dépendances statiques) | Moyen (Licence check) | Faible (Login Adobe) | Total |
| **Complexité Infra** | **Faible** (CPU standard) | **Extrême** (GPU NVIDIA requis) | Moyenne | Moyenne |
| **Coût Licence** | **Gratuit** (Open Source) | Payant (Studio) | Payant (CC) | Gratuit (avec matériel) |
| **Automatisation** | **Totale** (CLI, Service) | Partielle | Partielle (Pas d'API Multicam) | **Nulle** |
| **Support LTC Audio** | **Oui** (Via libltc) | Oui (Natif) | Non | Oui |
| **Flexibilité Sortie** | **Totale** (XML sur mesure) | Limitée | Limitée | XML FCP7 Standard |
| **Performance Sync** | **Haute** (Multiprocessing) | Très Haute (GPU) | Faible | Haute |

## ---

**7. Conclusions et Recommandations Stratégiques**

L'analyse technique approfondie permet de dégager les conclusions suivantes :

1. **Rejet du pilotage direct d'Adobe Premiere Pro :** L'absence d'API pour la création de séquences multicaméras rend l'automatisation directe via ExtendScript impossible.
2. **Inadéquation de DaVinci Resolve pour le "Headless" :** Bien que puissant, Resolve impose une lourdeur infrastructurelle disproportionnée pour un service sur NAS.
3. **Validation de l'approche Python Hybride :** La solution la plus robuste est le développement d'un moteur autonome en Python ("O-GMIT Core").

### **Recommandations Finales pour l'Architecture**

* **Adopter la stratégie "Sync Map" :** Générer un XML FCP7 où les clips sont synchronisés sur des pistes superposées.
* **Conteneurisation Stricte :** Déployer le moteur via Docker sur le NAS.
* **Priorisation des Méthodes de Sync :** TC Metadata > TC Audio (LTC) > Waveform.
* **Optimisation du traitement Audio :** Convertir en 8kHz Mono pour la corrélation (précision 40ms suffisante).

---

## Sources

1. ffmpeg Documentation - https://ffmpeg.org/ffmpeg.html
2. Stack Overflow - Extract audio from video with ffmpeg
3. GitHub - chrisspiegl/node-smpte-ltc
4. FFmpeg-user - Reading LTC from an audio track
5. FFmpeg Formats Documentation
6. Video Production SE - Preserve timecode MP4 to MOV
7. Reddit r/ffmpeg - Timecode issues
8. FFmpeg Trac #4704 - Timecode data not maintained
9. Video Production SE - Add timecode information to file
10. GitHub - bbc/audio-offset-finder
11. DSP Stack Exchange - Cross correlation audio tracks
12. Medium - Audio Processing Libraries in Python
13. Librosa documentation - cross_similarity
14. Librosa 0.11.0 Tutorial
15. BBC audio-offset-finder README
16. AcoustID Chromaprint
17. How Chromaprint works
18. DaVinci Resolve Scripting Documentation
19. Unofficial DaVinci Resolve API Docs
20. We Suck Less - Resolve API
21. Tentacle Sync official website
22. Tentacle Sync Studio
23. Adobe Community - ExtendScript Multi-Cam
24. Adobe Community - Automate Multicam Scripts
25. Adobe Community - CEP create multicam
26. Adobe Help - Migrate from Final Cut Pro
27. Adobe Help - Importing XML from FCP
28. Reddit r/editors - Sync map to Multicam
29. Film Editing Pro - Sync Maps and Multicam
30. Apple Developer - FCP7 XML Interchange Format
31. Python docs - multiprocessing
32. Medium - Mastering Multiprocessing in Python
