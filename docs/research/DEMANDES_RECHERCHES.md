# Demandes de Rapports de Recherche O-GMIT

**Date de création** : 6 décembre 2025
**Statut** : En attente de rapports

---

## Récapitulatif

| # | Titre | Priorité | Brique | Statut |
|---|-------|----------|--------|--------|
| 1 | PWA Offline-First IndexedDB/Service Workers | Haute | 3 | ✅ Reçu et intégré |
| 2 | Extraction Métadonnées FFprobe par Fabricant | Haute | 2 | ✅ Reçu et intégré |
| 3 | Génération XML FCP7 pour Premiere Pro | Moyenne | 4 | ✅ Reçu et intégré |
| 4 | Filtrage Rushes vs Fichiers Parasites | Moyenne | 2 | ✅ Reçu et intégré |
| 5 | Robustesse Transferts rsync | Moyenne | 1 | ✅ Reçu et intégré |
| 6 | Validation Architecture Brique 1 (Audit) | Haute | 1 | ✅ Reçu et analysé |
| 7 | Filtrage Exhaustif Multi-Fabricants | Haute | 2 | ✅ Reçu et intégré |

**Rapports déjà reçus** :
- ✅ Workflow Proxy NAS NLE Comparatif (Premiere Pro, Resolve, FCPX)
- ✅ PWA Offline-First : Rapport Technique Complet
- ✅ FFprobe : Métadonnées Vidéo Fabricants Spécifiques
- ✅ Génération XML FCP7 pour Premiere Pro
- ✅ Filtrage Rushes vs Fichiers Parasites
- ✅ Robustesse et Optimisation Transferts Rsync
- ✅ Audit Système Sauvegarde Médias Critiques
- ✅ Structures Fichiers Vidéo Appareils Divers (Filtrage exhaustif)

**Tous les rapports de recherche ont été reçus et intégrés ! ✅**

---

## Demande 1 : PWA Offline-First

**Statut** : ✅ Reçu et intégré

**Rapport reçu** : `PWA Offline-First _ Rapport Technique Complet.md`

**Intégration effectuée** :
- Création de `docs/specs/SPECS_PWA_OFFLINE_FIRST.md` - Spécifications techniques détaillées
- Mise à jour de `docs/architecture/ARCHITECTURE_BRIQUE_3_OPERATORS_NOTES.md` v1.1

**Points critiques identifiés** :
1. **iOS : Règle des 7 jours** - Safari supprime les données après 7 jours d'inactivité. Solution : Installation PWA obligatoire
2. **IndexedDB + Dexie.js** - Pas localStorage (5 Mo, bloquant)
3. **Workbox** - Pas de Service Worker manuel (erreurs subtiles)
4. **Outbox Pattern** - sync_queue obligatoire pour fiabilité
5. **Multi-fallback sync** - `online` + `visibilitychange` + démarrage (Background Sync non supporté Safari/Firefox)

### Objectif de la Recherche Approfondie

**Titre** : Architecture PWA Offline-First avec IndexedDB, Service Workers et Background Sync pour Applications de Saisie Terrain

**Cible** : Fournir un rapport technique exhaustif sur l'implémentation d'une Progressive Web App (PWA) capable de fonctionner intégralement hors-ligne, avec stockage local des données (texte + images), et synchronisation automatique vers un serveur REST lorsque la connexion réseau est rétablie.

**Contexte d'utilisation** : Application mobile de prise de notes utilisée sur le terrain (tournages vidéo, chantiers, interventions) où la connexion réseau est intermittente ou absente pendant plusieurs heures/jours. Les utilisateurs saisissent des notes textuelles avec possibilité d'attacher des photos. Plusieurs utilisateurs peuvent travailler sur le même projet depuis différents appareils. À la reconnexion, les données doivent se synchroniser automatiquement avec un serveur central.

### Structure du Rapport Demandé

**Technologies à Étudier**
- IndexedDB (stockage local)
- Service Workers (cache et interception réseau)
- Background Sync API
- Cache API
- Workbox (bibliothèque Google) vs implémentation manuelle

### Questions Techniques Détaillées

| Question Technique | Importance pour le Workflow Offline |
|-------------------|-------------------------------------|
| Comment structurer une base IndexedDB pour stocker des notes avec pièces jointes binaires (photos) ? | Conception du schéma : Faut-il stocker les blobs directement dans IndexedDB ou utiliser le Cache API séparément ? Quelles sont les limites de taille par enregistrement ? Comment indexer efficacement pour des recherches ? |
| Quelle est la limite de stockage IndexedDB selon les navigateurs (Chrome, Safari, Firefox) et comment la gérer ? | Gestion des quotas : Différences entre navigateurs, comportement quand le quota est atteint, utilisation de `navigator.storage.persist()` pour éviter l'éviction automatique. |
| Quelle stratégie de cache Service Worker adopter pour une app de saisie de données ? | Performance offline : Comparaison Cache-First vs Network-First vs Stale-While-Revalidate. Quelle stratégie pour les assets statiques vs les données dynamiques ? |
| Comment implémenter une file d'attente de requêtes pour synchronisation différée ? | Fiabilité sync : Stocker les requêtes POST/PUT échouées et les rejouer automatiquement. Gestion de l'ordre, des doublons, des timeouts. |
| Comment fonctionne Background Sync API et quelles sont ses limitations ? | Sync automatique : Support navigateur actuel, comportement sur iOS Safari (non supporté), alternatives et polyfills, conditions de déclenchement. |
| Comment gérer les conflits de synchronisation quand deux utilisateurs modifient la même donnée offline ? | Intégrité données : Stratégies Last-Write-Wins vs versioning vs merge automatique. Détection de conflit côté serveur. Résolution manuelle vs automatique. |
| Comment rendre une PWA installable et garantir son fonctionnement offline au premier lancement ? | UX installation : Manifest.json requis, critères d'installabilité Chrome/Safari, pre-caching des assets critiques, stratégie de mise à jour du Service Worker. |

### Exemples de Code Attendus
- Schéma IndexedDB complet avec object stores pour notes et attachments
- Service Worker avec stratégies de cache différenciées (Workbox ou manuel)
- Implémentation d'une queue de synchronisation offline
- Gestion de Background Sync avec fallback pour navigateurs non supportés
- Détection et gestion des conflits de synchronisation

### Format de la Réponse Souhaitée
- **Format** : Structure claire avec titres et sous-titres (#, ##, ###), blocs de code JavaScript (ES6+, async/await)
- **Tone** : Technique, précis, avec exemples de code fonctionnels
- **Comparatifs** : Workbox vs implémentation manuelle, comportement par navigateur
- **Conclusion** : Tableau récapitulatif des limitations par navigateur, recommandations d'architecture

---

## Demande 2 : Extraction Métadonnées FFprobe

**Statut** : ✅ Reçu et intégré

**Rapport reçu** : `FFprobe _ Métadonnées Vidéo Fabricants Spécifiques.md`

**Intégration effectuée** :
- Création de `docs/specs/SPECS_FFPROBE_METADATA.md` - Spécifications techniques détaillées
- Mise à jour de `docs/architecture/ARCHITECTURE_BRIQUE_2_RUSHES_PREPARATION.md`

**Points critiques identifiés** :
1. **FFprobe seul est INSUFFISANT** pour les profils Log (S-Log3, D-Log, C-Log)
2. **Sony** : Parser XML sidecar obligatoire (`CaptureGammaEquation`)
3. **DJI** : GPS dans piste sous-titres SRT, extraction via FFmpeg + regex
4. **GoPro** : Flux binaire GPMF, nécessite `gopro2gpx` ou équivalent
5. **Canon** : XMP interne, exiftool requis
6. **Mapping en cascade** : Vérifier plusieurs sources par ordre de fiabilité
7. **Gestion rotation** : Tag `rotate` → inverser W/H pour vidéos verticales

### Objectif de la Recherche Approfondie (COMPLÉTÉ)

**Titre** : Extraction Exhaustive des Métadonnées Vidéo avec FFprobe - Spécificités par Fabricant de Caméra

**Cible** : Fournir un rapport technique détaillé sur l'utilisation de FFprobe pour extraire l'ensemble des métadonnées techniques et créatives des fichiers vidéo professionnels, avec focus sur les différences de structure selon les fabricants (Sony, DJI, GoPro, Canon).

**Contexte d'utilisation** : Système automatisé d'indexation de rushes vidéo provenant de multiples caméras professionnelles. L'objectif est d'extraire automatiquement : résolution, codec, framerate, timecode de départ, profil colorimétrique (S-Log3, D-Log, HLG, etc.), informations GPS si disponibles, nom de bobine/clip, date de tournage. Ces métadonnées servent ensuite à organiser et classifier les fichiers.

### Structure du Rapport Demandé

**Fabricants/Formats à Étudier (Ordre de Priorité)**
1. Sony (XAVC S/I, MXF, MP4, S-Log3/S-Log2/HLG)
2. DJI (MOV, MP4, D-Log/D-Log M/HLG, drones et gimbals)
3. GoPro (MP4, HEVC, métadonnées GPMF, chapitres)
4. Canon (Cinema EOS, MXF, MP4, C-Log/C-Log2/C-Log3)

### Questions Techniques Détaillées

| Question Technique | Importance pour l'Indexation |
|-------------------|------------------------------|
| Quelle commande FFprobe permet d'extraire TOUTES les métadonnées d'un fichier vidéo en JSON ? | Exhaustivité : Options `-show_format`, `-show_streams`, `-show_chapters`, `-show_packets` - lesquelles utiliser et dans quel cas ? |
| Où est stocké le timecode de départ (start timecode) selon les formats et comment l'extraire ? | Synchronisation : Différence entre timecode embarqué (MXF), atom moov (MOV/MP4), et absence de timecode. Commande FFprobe spécifique. |
| Comment détecter automatiquement le profil colorimétrique (gamma curve) d'un fichier ? | Gestion couleur : Identifier S-Log3 vs S-Log2 vs Rec709 vs HLG. Quels champs FFprobe consulter (`color_transfer`, `color_primaries`, `color_space`) ? Fiabilité de ces métadonnées selon les caméras. |
| Comment extraire les métadonnées propriétaires des fichiers sidecar XML (Sony, Canon) ? | Métadonnées étendues : Structure des fichiers .XML Sony (XAVC), .XMP Canon. Informations disponibles uniquement dans ces sidecars (nom de scène, prise, notes). |
| Comment extraire les données GPS et gimbal des fichiers DJI ? | Géolocalisation : Structure des métadonnées DJI, atoms personnalisés, fichiers SRT de sous-titres avec coordonnées. |
| Comment parser les métadonnées GPMF (GoPro Metadata Format) ? | Télémétrie GoPro : Accéléromètre, gyroscope, GPS intégrés dans le flux vidéo. Outils d'extraction (ffprobe vs outils spécialisés). |
| Quelles métadonnées sont fiables vs potentiellement incorrectes selon les caméras ? | Qualité données : Cas où la date de création est fausse (batterie caméra vide), où le timecode redémarre, où le profil couleur n'est pas taggé. |

### Exemples de Code Attendus
- Commande FFprobe JSON exhaustive avec toutes les options pertinentes
- Script Python pour parser et normaliser les métadonnées de différents fabricants
- Extraction spécifique du timecode de départ
- Détection automatique du profil colorimétrique avec fallback
- Parsing de fichiers sidecar XML Sony/Canon

### Format de la Réponse Souhaitée
- **Format** : Structure par fabricant, puis synthèse transversale
- **Tone** : Technique, avec commandes exactes et exemples de sortie JSON
- **Tableaux** : Mapping des métadonnées par fabricant (où trouver quoi)
- **Conclusion** : Tableau récapitulatif des champs clés et leur localisation par format

---

## Demande 3 : Génération XML FCP7 pour Premiere Pro

**Statut** : ✅ Reçu et intégré

**Rapport reçu** : `Génération XML FCP7 pour Premiere Pro.md`

**Intégration effectuée** :
- Création de `docs/specs/SPECS_XML_FCP7_PREMIERE.md` - Spécifications techniques complètes
- Mise à jour de `docs/architecture/ARCHITECTURE_BRIQUE_4_EDITOR_ASSISTANT.md`

**Points critiques identifiés** :
1. **Format xmeml version 5** (PAS fcpxml qui est incompatible)
2. **pathurl** : URI `file://` avec encodage URL strict, 4 slashes pour UNC Windows
3. **Temps en frames** : `(out - in) == (end - start)` obligatoire
4. **Timebase/NTSC** : TRUE pour 23.976, 29.97, 59.94 (erreur = dérive audio)
5. **Métadonnées** : Mapping rigide `<logginginfo>` → colonnes Premiere
6. **Labels couleur** : Noms anglais uniquement (localisation problématique)
7. **Audio stéréo** : 2 pistes mono + `<link>` pour grouper
8. **Séquences d'images** : Non supporté (wrapper QuickTime requis)
9. **Multicam** : Partiel, préférer séquence synchronisée + création manuelle

### Objectif de la Recherche Approfondie (COMPLÉTÉ)

**Titre** : Génération Programmatique de Fichiers XML Final Cut Pro 7 pour Import dans Adobe Premiere Pro

**Cible** : Fournir un rapport technique exhaustif sur la structure du format XML FCP7, les éléments supportés par Premiere Pro à l'import, et les méthodes pour générer programmatiquement des projets de montage complets (bins, clips, séquences, métadonnées).

**Contexte d'utilisation** : Système automatisé qui génère des projets de montage pré-configurés pour Adobe Premiere Pro. L'objectif est de créer un fichier XML importable contenant : une structure de dossiers (bins) organisée, des références vers des fichiers médias sur un NAS, des métadonnées sur chaque clip (timecode, commentaires, nom de bobine), et optionnellement des séquences/timelines pré-assemblées.

### Structure du Rapport Demandé

**Aspects à Étudier**
1. Structure et syntaxe du format XML FCP7
2. Éléments supportés par Premiere Pro à l'import
3. Limitations et éléments ignorés
4. Génération programmatique (Python)

### Questions Techniques Détaillées

| Question Technique | Importance pour la Génération |
|-------------------|-------------------------------|
| Quelle est la structure minimale d'un fichier XML FCP7 valide importable dans Premiere ? | Point de départ : Éléments racine obligatoires, déclaration DTD, version du format. |
| Comment créer une hiérarchie de bins (dossiers) dans le XML ? | Organisation projet : Balises `<bin>`, imbrication, nommage, attributs requis. |
| Comment référencer des fichiers médias externes (sur un NAS) dans le XML ? | Liaison médias : Balises `<file>`, `<pathurl>`, format des chemins (file://, chemins absolus), gestion cross-platform (Mac/Windows). |
| Quelles métadonnées clip peut-on inclure dans le XML et lesquelles sont lues par Premiere ? | Enrichissement : Timecode, nom de bobine (reel), commentaires, scene/shot/take, métadonnées personnalisées. Lesquelles apparaissent dans le panneau Métadonnées de Premiere ? |
| Comment créer une séquence/timeline avec des clips dans le XML ? | Pré-montage : Balises `<sequence>`, `<track>`, `<clipitem>`, positionnement temporel, in/out points. |
| Quels éléments XML FCP7 sont ignorés ou mal interprétés par Premiere Pro ? | Limitations : Effets, transitions, multicam, color correction, audio mixing - qu'est-ce qui passe et qu'est-ce qui ne passe pas ? |
| Existe-t-il des différences de support entre les versions de Premiere Pro ? | Compatibilité : Évolution du support XML FCP7 entre CC 2019 et 2024. |

### Exemples de Code Attendus
- XML FCP7 minimal valide avec un bin et un clip
- XML avec structure de bins imbriqués
- XML avec séquence contenant plusieurs clips
- XML avec métadonnées personnalisées sur les clips
- Script Python utilisant lxml ou xml.etree pour générer le XML

### Format de la Réponse Souhaitée
- **Format** : Exemples XML annotés avec explications de chaque balise
- **Tone** : Technique, avec DTD/schéma si disponible
- **Tableaux** : Éléments supportés vs ignorés par Premiere
- **Conclusion** : Template XML réutilisable et bonnes pratiques de génération

---

## Demande 4 : Filtrage Rushes vs Fichiers Parasites

**Statut** : ✅ Reçu et intégré

**Rapport reçu** : `Filtrage Rushes vs Fichiers Parasites.md`

**Intégration effectuée** :
- Création de `docs/specs/SPECS_FILTRAGE_RUSHES.md` - Spécifications techniques complètes
- Mise à jour de `docs/architecture/ARCHITECTURE_BRIQUE_2_RUSHES_PREPARATION.md`

**Points critiques identifiés** :
1. **Sony XDROOT/M4ROOT** : Masters dans `/Clip/` ou `/CLIP/`, proxies dans `/Sub/` avec suffixe `S03`
2. **Sony XML sidecars** : CRITIQUES pour le spanning (clips segmentés) - NE PAS SUPPRIMER
3. **DJI LRF** : Proxies H.264 720p déguisés - renommer `.LRF` → `_Proxy.mp4`
4. **DJI SRT** : Télémétrie GPS - séparer dans dossier Metadata
5. **GoPro chapitrage** : Regex `G[HXL](\d{2})(\d{4})` pour grouper par clip_id puis chapitre
6. **GoPro THM** : Vignettes 160x120 - parasites à supprimer
7. **Canon R5 C** : Mode "Proxy Rec" obligatoire pour correspondance noms
8. **Fichiers système macOS** : Ignorer tout commençant par `.`
9. **FFprobe** : Résolution < 1920 = probable proxy

### Objectif de la Recherche Approfondie (COMPLÉTÉ)

**Titre** : Identification et Filtrage Automatique des Fichiers Vidéo Exploitables vs Fichiers Système/Parasites sur Cartes Mémoire Professionnelles

**Cible** : Fournir un rapport technique détaillé sur la structure des cartes mémoire des principales marques de caméras professionnelles, permettant de distinguer automatiquement les vrais fichiers rushes des fichiers système, miniatures, proxies caméra, et bases de données internes.

**Contexte d'utilisation** : Système automatisé de sauvegarde et d'indexation de cartes mémoire provenant de caméras Sony, DJI, GoPro et Canon. Sur une carte typique, les vrais rushes exploitables représentent moins de 20% des fichiers. Le système doit automatiquement identifier et filtrer : les fichiers système (.DS_Store, Thumbs.db), les miniatures/thumbnails, les proxies basse résolution générés par la caméra, les bases de données internes, tout en conservant uniquement les rushes haute qualité.

### Structure du Rapport Demandé

**Marques/Systèmes à Étudier (Ordre de Priorité)**
1. Sony (Alpha, FX, Venice - structures DCIM, PRIVATE, M4ROOT)
2. DJI (Drones Mavic/Air/Mini, Ronin 4D, Osmo - structures DCIM, MISC)
3. GoPro (Hero series - structures DCIM, fichiers chapitres)
4. Canon (Cinema EOS, EOS R - structures DCIM, PRIVATE)

### Questions Techniques Détaillées

| Question Technique | Importance pour le Filtrage |
|-------------------|----------------------------|
| Quelle est l'arborescence complète typique d'une carte mémoire par marque ? | Cartographie : Structure de dossiers DCIM, PRIVATE, MISC, sous-dossiers par marque. Où sont stockés les rushes vs les fichiers système ? |
| Comment identifier les fichiers proxy/preview générés automatiquement par la caméra ? | Éviter les doublons : Patterns de nommage des proxies Sony (suffixe S01, S02), DJI (fichiers LRF), GoPro (fichiers LRV, THM). Différence de résolution/codec. |
| Quels fichiers sont des métadonnées/sidecars à conserver vs des fichiers système à ignorer ? | Préservation métadonnées : Fichiers XML Sony, XMP Canon, SRT DJI (sous-titres GPS) à conserver. Fichiers BIM, IDX, bases de données internes à ignorer pour l'exploitation mais potentiellement utiles. |
| Comment différencier un rush 4K d'un proxy caméra 720p/1080p quand ils ont la même extension ? | Classification précise : Critères de taille fichier, résolution (via FFprobe rapide), bitrate, codec. Seuils recommandés. |
| Quels patterns de nommage utilisent les différentes marques pour leurs clips ? | Identification clips : Formats C0001.MP4 (Sony), DJI_0001.MOV (DJI), GX010001.MP4 (GoPro), etc. Règles de numérotation et de rollover. |
| Comment gérer les fichiers segmentés/chapitres (GoPro, longs enregistrements) ? | Intégrité rushes : Fichiers GoPro chapitrés (GP010001, GP020001...), segments 4Go FAT32, reconstruction logique. |

### Exemples de Code Attendus
- Arborescence type complète par marque (format tree)
- Liste exhaustive des patterns de fichiers à ignorer (regex)
- Algorithme de classification avec scoring
- Script Python de filtrage intelligent

### Format de la Réponse Souhaitée
- **Format** : Section par marque avec arborescence ASCII, puis synthèse
- **Tone** : Technique, exhaustif, avec regex/patterns exacts
- **Tableaux** : Classification fichiers (rush/proxy/metadata/ignore) par extension et pattern
- **Conclusion** : Arbre de décision universel pour classifier un fichier

---

## Demande 5 : Robustesse Transferts rsync

**Statut** : ✅ Reçu et intégré

**Rapport reçu** : `Robustesse et Optimisation Transferts Rsync.md`

**Intégration effectuée** :
- Création de `docs/specs/SPECS_RSYNC_ROBUSTESSE.md` - Spécifications techniques complètes
- Configuration "Gold Standard" rsync pour O-GMIT

**Points critiques identifiés** :
1. **`--partial-dir`** : Obligatoire pour atomicité (fichiers incomplets isolés, destination propre)
2. **`--append-verify`** : Reprise avec vérification d'intégrité (évite fichiers "Frankenstein")
3. **Code 24 (vanished files)** : À traiter comme succès (fichiers temp supprimés pendant scan)
4. **Chiffrement SSH** : `aes128-gcm@openssh.com` optimal avec AES-NI
5. **Compression SSH** : DÉSACTIVER (`-o Compression=no`) - vidéo déjà compressée
6. **`--inplace`** : ÉVITER sur ZFS/Btrfs (cause fragmentation extrême)
7. **Retry backoff** : Exponentiel (30s → 60s → 120s...) pour erreurs transitoires

### Objectif de la Recherche Approfondie (COMPLÉTÉ)

**Titre** : Optimisation et Robustesse des Transferts rsync pour Sauvegarde de Fichiers Volumineux sur NAS

**Cible** : Fournir un rapport technique exhaustif sur les options rsync permettant des transferts robustes, reprenables après interruption, avec vérification d'intégrité, dans un contexte de sauvegarde de fichiers vidéo volumineux (plusieurs Go par fichier) vers un NAS via réseau local.

**Contexte d'utilisation** : Système de sauvegarde automatisé transférant des rushes vidéo (fichiers de 1 à 50 Go) depuis des postes clients vers un NAS central. Les transferts peuvent être interrompus par : déconnexion réseau temporaire, mise en veille du poste client, éjection accidentelle de la carte source, redémarrage du NAS. Le système doit pouvoir reprendre un transfert interrompu sans re-transférer les fichiers déjà copiés, et garantir l'intégrité des données.

### Structure du Rapport Demandé

**Aspects à Étudier**
1. Options rsync pour reprise et robustesse
2. Gestion des erreurs et codes de retour
3. Vérification d'intégrité
4. Patterns de retry et récupération

### Questions Techniques Détaillées

| Question Technique | Importance pour la Robustesse |
|-------------------|------------------------------|
| Quelles options rsync utiliser pour permettre la reprise d'un transfert interrompu ? | Continuité : Comparaison `--partial`, `--partial-dir`, `--append`, `--append-verify`. Comportement avec fichiers partiellement transférés. |
| Comment rsync gère-t-il la vérification d'intégrité et quelles options activer ? | Intégrité : Options `--checksum`, `--checksum-choice`, vérification pendant vs après transfert. Impact sur les performances. |
| Quels sont les codes de retour rsync et comment les interpréter pour une gestion d'erreur fine ? | Diagnostic : Liste complète des codes (0-255), distinction erreur réseau vs erreur fichier vs erreur permissions. |
| Comment configurer rsync pour des connexions réseau instables (timeout, keepalive) ? | Stabilité : Options `--timeout`, `--contimeout`, configuration SSH sous-jacente, détection de connexion perdue. |
| Quelle stratégie de retry adopter en cas d'échec (backoff exponentiel, nombre max de tentatives) ? | Récupération : Patterns recommandés, délais entre tentatives, conditions d'abandon définitif. |
| Comment gérer les fichiers verrouillés ou en cours d'écriture sur la source ? | Cohérence : Détection de fichiers ouverts, options `--ignore-errors`, stratégies de retry ciblé. |
| Comment optimiser rsync pour des fichiers volumineux sur réseau local gigabit/10G ? | Performance : Options `--whole-file` vs delta, compression (`-z`), buffer sizes, parallélisation avec GNU parallel. |

### Exemples de Code Attendus
- Commande rsync optimale pour sauvegarde robuste avec reprise
- Wrapper Bash/Python avec gestion des codes d'erreur
- Implémentation de retry avec backoff exponentiel
- Script de vérification post-transfert
- Gestion de log structuré des transferts

### Format de la Réponse Souhaitée
- **Format** : Options rsync documentées avec cas d'usage
- **Tone** : Technique, orienté production
- **Tableaux** : Codes d'erreur rsync avec signification et action recommandée
- **Conclusion** : Commande rsync "gold standard" pour sauvegarde vidéo sur NAS

---

## Demande 6 : Audit Architecture Brique 1

**Statut** : ✅ Reçu et analysé

**Rapport reçu** : `Audit Système Sauvegarde Médias Critiques.md`

**Intégration effectuée** :
- Création de `docs/specs/SPECS_AUDIT_ARCHITECTURE_BRIQUE1.md` - Analyse critique avec nos contraintes

**Recommandations du rapport et notre analyse** :

| Recommandation | Décision O-GMIT | Justification |
|----------------|-----------------|---------------|
| JSON → SQLite | ❌ Conservé | Volume limité (~1000 fichiers/carte), debuggabilité |
| xxHash64 | ✅ Déjà conforme | - |
| Vérification S&D | ⚠️ À vérifier | Critique si non implémenté |
| ASC-MHL | ⏸️ Reporté Brique 2 | Pas prioritaire pour nos users |
| HMAC auth | ❌ Token conservé | Réseau local isolé |
| Path Traversal | ✅ À implémenter | Sécurité critique |

**Actions identifiées** :
1. **PATH-001** : Implémenter validation des chemins dans l'API (Priorité Haute)
2. **VERIFY-001** : Auditer que la vérification est bien Source & Destination (Priorité Haute)
3. **JSON-001** : Ajouter backup automatique de tasks.json (Priorité Moyenne)

---

## Demande 7 : Filtrage Exhaustif Multi-Fabricants

**Statut** : ✅ Reçu et intégré

**Rapport reçu** : `Structures Fichiers Vidéo Appareils Divers.md`

**Intégration effectuée** :
- Création de `docs/specs/SPECS_FILTRAGE_EXHAUSTIF_MULTICAM.md` - Spécifications techniques complètes

**Fabricants couverts** :

| Catégorie | Fabricants |
|-----------|------------|
| **Cinéma Pro** | RED, ARRI, Sony Venice/Burano, Canon Cinema EOS, Blackmagic |
| **Hybrides** | Sony Alpha, Panasonic Lumix, Nikon Z, Fujifilm, Canon EOS R |
| **Action Cams** | GoPro, Insta360 |
| **Drones** | DJI (Mavic, Air, Mini) |
| **Smartphones** | iOS (iPhone), Android (Samsung) |
| **Enregistreurs** | Atomos, Sound Devices, Zoom |

**Points critiques identifiés** :

1. **RED** : Ne jamais renommer, préserver structure `.RDC`, `.RMD` obligatoire
2. **ARRI** : `.ale` critique pour Avid, `.xml` pour VFX/LDS
3. **Sony Pro** : Triade MXF+XML+BIM indissociable, stabilisation impossible sans BIM
4. **Canon** : Préserver `INDEX.MIP` pour spanning
5. **Blackmagic** : `.sidecar` JSON pour look non destructif
6. **GoPro** : Chaptering `GH[CC][NNNN]`, regex obligatoire
7. **DJI** : `.SRT` critique pour GPS/télémétrie
8. **Insta360 Pro 2** : 6 fichiers `origin_*.mp4` = volume atomique
9. **iPhone** : Vérifier taille > 10 Mo (Optimize Storage = miniatures)
10. **Fujifilm** : Renommage obligatoire (collision compteur)

**Algorithme d'identification** :
- Phase 1 : Fingerprint (empreinte dossiers/fichiers)
- Phase 2 : Matrice de filtrage par fabricant
- Phase 3 : Gestion conflits de noms (renommage sécurisé)

---

## Historique des Rapports Reçus

| Date | Rapport | Fichier | Intégré |
|------|---------|---------|---------|
| 2025-12-06 | Workflow Proxy NAS NLE Comparatif | `Workflow Proxy NAS NLE Comparatif.md` | ✅ → SPECS_PROXY_PREMIERE_PRO.md |
| 2025-12-06 | PWA Offline-First : Rapport Technique Complet | `PWA Offline-First _ Rapport Technique Complet.md` | ✅ → SPECS_PWA_OFFLINE_FIRST.md |
| 2025-12-06 | FFprobe Métadonnées Vidéo Fabricants | `FFprobe _ Métadonnées Vidéo Fabricants Spécifiques.md` | ✅ → SPECS_FFPROBE_METADATA.md |
| 2025-12-06 | Génération XML FCP7 Premiere Pro | `Génération XML FCP7 pour Premiere Pro.md` | ✅ → SPECS_XML_FCP7_PREMIERE.md |
| 2025-12-06 | Filtrage Rushes vs Fichiers Parasites | `Filtrage Rushes vs Fichiers Parasites.md` | ✅ → SPECS_FILTRAGE_RUSHES.md |
| 2025-12-06 | Robustesse et Optimisation Rsync | `Robustesse et Optimisation Transferts Rsync.md` | ✅ → SPECS_RSYNC_ROBUSTESSE.md |
| 2025-12-06 | Audit Système Sauvegarde Médias | `Audit Système Sauvegarde Médias Critiques.md` | ✅ → SPECS_AUDIT_ARCHITECTURE_BRIQUE1.md |
| 2025-12-06 | Structures Fichiers Vidéo Multi-Fabricants | `Structures Fichiers Vidéo Appareils Divers.md` | ✅ → SPECS_FILTRAGE_EXHAUSTIF_MULTICAM.md |

---

## Documents Additionnels Reçus

| Date | Document | Type | Intégré |
|------|----------|------|---------|
| 2025-12-06 | Architecture Orico DIT Station | Architecture matérielle | ✅ → ARCHITECTURE_MATERIELLE_ORICO_DIT_STATION.md |

---

*Document mis à jour le 6 décembre 2025*
