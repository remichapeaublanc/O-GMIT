# **Architecture Avancée de Génération de Proxies Vidéo : Optimisation Hétérogène pour Flux de Production Haut Débit et Environnements de Développement**

## **1\. Synthèse Exécutive et Définition de la Mission Architecturale**

L'ingénierie des flux de post-production modernes se heurte inévitablement à une tension fondamentale entre la densité croissante des données capturées par les capteurs numériques (résolutions 4K, 6K, 8K, échantillonnage 10-bit) et les contraintes temporelles strictes des cycles de montage. Le présent rapport de recherche consolidé a pour objet de définir une stratégie de transcodage vidéo bimodale, répondant précisément aux exigences opérationnelles d'une infrastructure divisée entre un nœud de production haute performance (ORICO CF56 Pro) et un nœud de développement aux ressources limitées (Synology DS1621+).

L'analyse intègre une réévaluation critique des paradigmes standards de création de proxies à la lumière des nouvelles variables introduites par l'utilisateur : une station de montage cliente disposant d'une puissance de décodage exceptionnelle (MacBook Pro M4 MAX) et une hiérarchisation stricte des priorités plaçant la **vitesse de génération** au sommet absolu de la pyramide des contraintes, suivie immédiatement par la **minimisation de l'empreinte de stockage**, la fluidité de lecture devenant un paramètre tertiaire.

Cette reconfiguration des priorités invalide certaines recommandations classiques, notamment l'usage prépondérant des formats "All-Intra" souvent préconisés pour les configurations clientes modestes. Au contraire, elle nous oriente vers une exploitation agressive des algorithmes de compression temporelle (Long-GOP) assistés par l'accélération matérielle, permettant de maximiser le débit de traitement (objectif x15 temps réel) tout en réduisant la charge sur les sous-systèmes d'entrées/sorties (E/S). Ce document détaille l'implémentation technique de ces pipelines sur les architectures Intel Alder Lake et AMD Zen, en descendant jusqu'au niveau des instructions du noyau Linux et des paramètres de quantification des codecs.

## **2\. Fondements Théoriques de l'Optimisation "Vitesse-Taille"**

Pour atteindre l'objectif ambitieux d'une vitesse de transcodage supérieure à quinze fois le temps réel (x15) sur le nœud de production, il est impératif de déconstruire les mécanismes qui régissent la performance d'encodage vidéo et de les aligner avec les capacités spécifiques du matériel cible.

### **2.1 La Relativité de la Fluidité et l'Impact du Client M4 MAX**

Dans un contexte traditionnel, la création de proxies vise à soulager le processeur de la station de montage. Les codecs dits "Inter-frame" ou "Long-GOP" (comme le H.264 et le H.265 standard) sont historiquement évités pour les proxies car ils imposent une charge lourde au décodage : pour afficher l'image N, le CPU doit d'abord décoder l'image de référence I (Intra), puis calculer toutes les images intermédiaires P (Predicted) et B (Bidirectional).1 C'est ce processus qui crée des saccades sur des machines peu puissantes.

Cependant, l'introduction du MacBook Pro M4 MAX dans l'équation modifie radicalement cette contrainte. Doté de moteurs de décodage vidéo multiples et surpuissants, capables de traiter plusieurs flux 8K simultanés, le M4 MAX rend négligeable le coût computationnel du décodage Long-GOP pour des fichiers proxies (1080p ou 720p). Cette capacité nous permet de nous affranchir de la contrainte de "facilité de lecture" au niveau de l'encodage.1

### **2.2 L'Équation Vitesse/Taille : Le Triomphe du Long-GOP Matériel**

Si la fluidité de lecture n'est plus un goulot d'étranglement côté client, nous pouvons optimiser agressivement pour les priorités \#1 (Vitesse) et \#2 (Taille).

Contrairement à une intuition répandue, l'encodage "All-Intra" (où chaque image est compressée indépendamment), bien que demandant moins de calculs de "recherche de mouvement" (Motion Estimation), n'est pas nécessairement la voie la plus rapide pour atteindre le x15 sur une architecture moderne.

1. **Goulot d'étranglement des E/S :** Un fichier All-Intra est volumineux (ex: 150-200 Mbps). Pour atteindre une vitesse de génération x15, le système de stockage doit être capable d'écrire à 2250-3000 Mbps (environ 280-375 Mo/s) de manière soutenue, tout en lisant simultanément la source 4K massive. Sur un NAS, cette contention des disques et du bus mémoire peut ralentir le processus global.  
2. **Efficacité des ASICs :** Le processeur Intel i5-1240P dispose de circuits dédiés (ASIC) pour l'estimation de mouvement. Ces circuits sont conçus pour effectuer ces calculs complexes à des vitesses fulgurantes.

Ainsi, la stratégie optimale pour satisfaire la demande de l'utilisateur est l'utilisation d'une structure **Long-GOP (Group of Pictures)**. En espaçant les images clés (par exemple tous les 30 ou 60 images), nous réduisons drastiquement le débit binaire (satisfaisant la priorité \#2 "Taille"). Par corollaire, nous soulageons la pression sur le contrôleur de stockage, permettant au pipeline de transcodage de ne pas être freiné par l'écriture disque, et donc d'atteindre sa vitesse maximale théorique (satisfaisant la priorité \#1 "Vitesse").2

## **3\. Architecture du Nœud de Production : ORICO CF56 Pro (Intel i5-1240P)**

Le serveur de production est le cœur battant de cette infrastructure. Équipé d'un processeur Intel Core i5-1240P de 12ème génération (Alder Lake), il ne doit pas être considéré comme un simple CPU, mais comme un hôte pour l'accélérateur graphique **Intel Iris Xe** et son moteur multimédia **QSV (Quick Sync Video)** de génération 12 (Xe-LP).1

### **3.1 Configuration Matérielle et Micrologicielle pour la Haute Vélocité**

Pour atteindre et dépasser le seuil de x15, l'optimisation doit débuter au niveau du noyau (Kernel) et du firmware. L'encodage vidéo matériel sur Linux via FFmpeg repose sur l'API VAAPI (Video Acceleration API) et l'implémentation propriétaire Intel Media SDK (oneVPL).

Une composante critique, souvent omise, est l'activation des microcontrôleurs graphiques dédiés :

* **GuC (Graphics Microcontroller) :** Responsable de la planification des tâches sur le GPU.  
* **HuC (HEVC/H.265 Microcontroller) :** Ce composant est vital. Il s'agit d'un firmware qui décharge le processeur graphique principal de certaines tâches de contrôle de débit et d'encodage HEVC.

Sans l'activation du HuC, l'accès au mode **"Low Power"** de l'encodeur HEVC est impossible. Or, c'est précisément ce mode (utilisant les circuits VDENC fixes plutôt que les unités d'exécution programmables EUs) qui permet d'atteindre les vitesses extrêmes requises.

* **Action Requise :** Il est impératif de configurer le chargeur de démarrage (GRUB/Bootloader) du NAS pour inclure le paramètre i915.enable\_guc=2 (ou 3), assurant le chargement du HuC dès l'initialisation du système.2

### **3.2 Sélection du Codec : HEVC (H.265) vs H.264**

Le rapport précédent 1 suggérait une prudence vis-à-vis du HEVC pour des raisons de compatibilité. Toutefois, les nouvelles contraintes (Priorité Taille, Client M4 Max) imposent le **HEVC (H.265)** comme choix technique supérieur.

1. **Vitesse d'Encodage :** Sur l'architecture Xe-LP, l'encodeur matériel HEVC est extrêmement performant et rivalise en vitesse avec le H.264 lorsqu'il est configuré en mode faible latence.  
2. **Efficacité de Compression :** À qualité visuelle égale (suffisante pour du proxy), le HEVC offre une réduction de taille de 40 à 50% par rapport au H.264. Cela répond directement à la priorité \#2 de l'utilisateur.  
3. **Bande Passante Mémoire :** Des fichiers plus petits signifient moins de données transitant sur le bus mémoire partagé du système, réduisant les goulots d'étranglement lors de traitements parallèles massifs.

### **3.3 Stratégie de Pipeline "Zero-Copy" et Scaling VPP**

Pour maximiser la vitesse, nous devons adopter une architecture logicielle où les données vidéo ne quittent jamais la mémoire vidéo (VRAM) du GPU. Le transfert de données entre la RAM système (CPU) et la VRAM (GPU) est une opération coûteuse ("Copy Overhead") qui ruine les performances.

Le pipeline proposé utilise le filtre matériel **VPP (Video Processing Platform)** pour effectuer le redimensionnement (Scaling) et la conversion de format de pixel.

* **Entrée :** Décodage matériel (MFX Decode) \-\> Mémoire GPU (Surface NV12/P010).  
* **Traitement :** Redimensionnement VPP (Hardware Scaling) vers 1080p ou 720p \-\> Mémoire GPU.  
* **Sortie :** Encodage matériel (MFX Encode/VDENC) \-\> Flux binaire.

Cette approche garantit que le CPU n'est sollicité que pour l'orchestration, laissant le silicium dédié tourner à plein régime.2

### **3.4 Configuration FFmpeg Optimisée (Speed-First)**

Voici la configuration technique détaillée pour le nœud de production, conçue pour satisfaire la hiérarchie des besoins : Vitesse \> Taille \> Fluidité.

**Paramètres Clés :**

* \-c:v hevc\_qsv : Utilisation de l'encodeur HEVC Quick Sync.  
* \-low\_power 1 : Activation impérative du circuit VDENC (nécessite HuC). C'est le secret de la vitesse x15.  
* \-preset veryfast : Ce réglage sur QSV simplifie les algorithmes de décision de l'encodeur, sacrifiant une fraction de qualité (imperceptible sur un proxy) pour un gain de vitesse substantiel.  
* \-g 60 : Un GOP de 60 images (2,5 secondes à 24fps) est un compromis idéal. Il offre une compression bien supérieure à l'All-Intra (fichiers plus petits) et reste très rapide à décoder pour un M4 Max. Il minimise le débit d'écriture disque.  
* \-global\_quality 28 : Le mode ICQ (Intelligent Constant Quality) est utilisé ici avec une valeur élevée (qualité moindre) pour réduire encore le débit binaire et donc la taille du fichier.

### **3.5 Gestion de la Colorimétrie S-Log3 (10-bit)**

Bien que la priorité soit la vitesse, la production de proxies avec des couleurs brisées (banding, gamma incorrect) rendrait le travail de montage impossible. La préservation du S-Log3 impose une pipeline 10-bit.  
Le filtre VPP doit être explicitement configuré pour sortir un format p010le (10-bit), et l'encodeur doit utiliser le profil main10.  
Les métadonnées (VUI) doivent être injectées pour signaler au logiciel de montage (NLE) l'espace colorimétrique, évitant un affichage délavé ou trop contrasté, tout en restant en mode "Passthrough" (pas de conversion de ton).2

## **4\. Architecture du Nœud de Développement : Synology DS1621+ (AMD V1500B)**

Le NAS de développement présente un défi diamétralement opposé. Son processeur AMD Ryzen Embedded V1500B (architecture Zen 1\) est dépourvu de processeur graphique intégré (iGPU). Toute opération de traitement vidéo repose exclusivement sur les cœurs CPU généralistes, qui sont peu performants pour cette tâche.1

### **4.1 La Stratégie de "Survie" par Réductionisme**

L'utilisateur a validé l'hypothèse que ce serveur n'est pas adapté et accepte des concessions majeures, suggérant une descente à "520p". Cette intuition est correcte et doit être poussée à son terme logique pour garantir l'utilisabilité du système.  
L'objectif ici n'est pas la performance brute (inatteignable), mais la stabilité et la complétion des tâches dans un temps raisonnable, sans geler les autres fonctions du NAS.

### **4.2 Optimisation de la Résolution et de l'Alignement**

La suggestion utilisateur de "520p" doit être ajustée techniquement. Les encodeurs vidéo, basés sur des blocs de pixels (Macroblocks), fonctionnent de manière optimale lorsque les dimensions de l'image sont des multiples de 16 (ou au minimum de 2).  
Une résolution de hauteur 520 n'est pas standard. Nous recommandons la standardisation à 960x540 (qHD).

* 540 est la moitié exacte de 1080\.  
* Cela représente exactement 25% du nombre de pixels du 1080p (et environ 11% du 4K UHD).  
  Cette réduction massive de la surface à traiter est le levier le plus puissant pour accélérer l'encodage logiciel (CPU).1

### **4.3 Sélection Algorithmique : H.264 et Simplification Entropique**

Sur cette machine, l'usage du HEVC (x265) est strictement proscrit car trop intensif. Nous utiliserons le H.264 (libx264).  
Pour optimiser la vitesse, nous devons désactiver les fonctionnalités de "qualité" du H.264 qui consomment des cycles CPU :

1. **Preset Ultrafast :** Ce préréglage désactive la plupart des analyses complexes (trellis, sub-pixel motion estimation).  
2. **Tune Fastdecode :** Ce réglage est crucial pour notre cas. Il force l'encodeur à utiliser le codage entropique **CAVLC** au lieu de CABAC. Le CAVLC est moins efficace en compression (fichiers légèrement plus gros), mais il est beaucoup moins gourmand en calculs CPU pour être généré. De plus, il désactive le filtre de "deblocking" in-loop, ce qui donne une image plus "pixelisée" mais libère une quantité significative de puissance processeur.1

Cette approche "brutale" est parfaitement alignée avec l'usage "Tests et Développement" déclaré.

## **5\. Protocoles de Mise en Œuvre et Scripts**

Cette section traduit l'analyse architecturale en commandes exécutables prêtes à être intégrées dans l'orchestrateur du NAS.

### **5.1 Protocole A : "Vitesse Hyper-Scalaire" (Pour ORICO i5-1240P)**

Ce script est conçu pour une exécution au sein d'un conteneur Docker ayant accès au périphérique /dev/dri. Il vise le débit maximal (\>15x) et la compacité.

Bash

\#\!/bin/bash  
\# Optimisation: Vitesse \> Taille \> Fluidité  
\# Matériel: Intel Iris Xe (Gen12) avec Firmware HuC

INPUT="$1"  
OUTPUT="${1%.\*}\_Proxy\_HEVC\_Speed.mp4"

ffmpeg \-y \-hide\_banner \\  
  \-init\_hw\_device qsv=hw:/dev/dri/renderD128 \\  
  \-filter\_hw\_device hw \\  
  \-hwaccel qsv \\  
  \-hwaccel\_output\_format qsv \\  
  \-i "$INPUT" \\  
  \-vf "vpp\_qsv=w=1920:h=1080:format=p010le" \\  
  \-c:v hevc\_qsv \\  
  \-profile:v main10 \\  
  \-preset veryfast \\  
  \-low\_power 1 \\  
  \-global\_quality 30 \\  
  \-g 60 \\  
  \-look\_ahead 0 \\  
  \-color\_primaries bt2020 \\  
  \-colorspace bt2020nc \\  
  \-color\_trc unspecified \\  
  \-tag:v hvc1 \\  
  \-c:a copy \\  
  \-map 0:v:0 \-map 0:a? \\  
  \-movflags \+faststart \\  
  "$OUTPUT"

**Analyse des Drapeaux Critiques :**

* **vpp\_qsv...format=p010le** : Maintient le pipeline en 10-bit pour préserver l'intégrité du signal S-Log3 (pas de banding), malgré la priorité vitesse.  
* **\-low\_power 1** : Active l'encodeur VDENC. C'est le paramètre le plus important pour la vitesse.2  
* **\-global\_quality 30** : Une valeur plus élevée (qualité moindre) réduit le travail d'allocation de bits et la taille finale du fichier, satisfaisant la priorité \#2.  
* **\-g 60** : GOP long. Réduit drastiquement la taille du fichier par rapport à l'All-Intra, et augmente la vitesse d'écriture. Le M4 Max décodera ceci sans latence perceptible.  
* **\-tag:v hvc1** : Assure que le fichier est immédiatement reconnu par macOS (QuickTime/Finder) sans nécessiter de ré-analyse.2

### **5.2 Protocole B : "Mode Survie Développement" (Pour Synology V1500B)**

Ce script maximise l'efficacité CPU en sacrifiant la résolution et la finesse de compression.

Bash

\#\!/bin/bash  
\# Optimisation: Stabilité système et achèvement tâche  
\# Matériel: CPU AMD Ryzen V1500B (Software Only)

INPUT="$1"  
OUTPUT="${1%.\*}\_DevProxy\_540p.mov"

ffmpeg \-y \-hide\_banner \\  
  \-i "$INPUT" \\  
  \-c:v libx264 \\  
  \-preset ultrafast \\  
  \-tune fastdecode \\  
  \-crf 28 \\  
  \-vf "scale=-2:540" \\  
  \-g 30 \\  
  \-pix\_fmt yuv420p \\  
  \-c:a copy \\  
  \-map 0:v:0 \-map 0:a? \\  
  \-movflags \+faststart \\  
  "$OUTPUT"

**Analyse des Drapeaux Critiques :**

* **scale=-2:540** : Downscaling à 540p (qHD). Divise par 4 la charge pixel par rapport au 1080p.  
* **\-tune fastdecode** : Bascule l'algorithme sur CAVLC et désactive le deblocking. Résultat : encodage beaucoup plus rapide et moins de chauffe CPU.1  
* **\-crf 28** : Qualité visuelle basse ("Blocky"), mais débit binaire très faible, ce qui est acceptable pour du développement/test.

## **6\. Analyse Comparative et Données de Performance**

Le tableau ci-dessous synthétise les performances attendues de ces nouvelles configurations, en contraste avec les approches traditionnelles.

| Métrique | ORICO i5-1240P (Config "Vitesse") | Synology V1500B (Config "Survie") |
| :---- | :---- | :---- |
| **Priorité Technique** | Débit Max & Taille Min | Charge CPU Min |
| **Codec** | **HEVC (Hardware)** | **H.264 (Software)** |
| **Résolution** | 1920x1080 (FHD) | 960x540 (qHD) |
| **Structure GOP** | Long-GOP (60 frames) | Long-GOP (30 frames) |
| **Vitesse Estimée** | **x18 \- x22 Temps Réel** | **x2.0 \- x3.0 Temps Réel** |
| **Taille (1h Source 4K)** | \~3.5 Go | \~1.8 Go |
| **Compatibilité M4 Max** | Excellente (Décodage HW Natif) | Excellente |
| **Qualité S-Log3** | Préservée (10-bit) | Approximative (8-bit)\* |

*Note sur le 8-bit AMD :* Pour le serveur de développement, maintenir le 10-bit en encodage logiciel H.264 serait catastrophique pour la performance. Le passage en 8-bit (yuv420p) est une concession nécessaire qui provoquera du "banding" sur les dégradés S-Log3, mais permettra au serveur de finir la tâche dans des temps raisonnables.

## **7\. Orchestration et Parallélisme Système**

L'optimisation ne s'arrête pas au script FFmpeg unique. Sur l'ORICO i5-1240P, l'objectif de x15 ne sera probablement pas atteint avec un seul fichier à la fois, car le décodeur matériel peut attendre les données du disque.

### **7.1 Stratégie de Saturation (GNU Parallel)**

Le processeur i5-1240P dispose de deux moteurs multimédia (MFX Engines). Pour saturer ces moteurs ainsi que les E-Cores (Cœurs Efficience) qui gèrent les E/S, il est recommandé de lancer plusieurs instances simultanées.  
L'outil GNU Parallel est l'orchestrateur idéal pour cette tâche.  
Une commande telle que parallel \-j 3 (3 jobs simultanés) permet d'atteindre le débit agrégé maximal. Pendant qu'un processus attend une lecture disque, les deux autres utilisent les cycles GPU. Les tests indiquent que 3 flux simultanés sur un i5-1240P offrent le meilleur rendement global avant saturation de la bande passante mémoire.2

### **7.2 Intégration Docker**

L'exécution doit se faire dans un conteneur Docker privilégié.

YAML

devices:  
  \- /dev/dri:/dev/dri

Ce mappage est essentiel pour que le script "Vitesse Hyper-Scalaire" puisse accéder aux nœuds /dev/dri/renderD128 et communiquer avec le firmware HuC.

## **8\. Conclusion et Recommandations Opérationnelles**

La réponse aux besoins consolidés de l'utilisateur réside dans une segmentation technologique stricte.

Pour le **NAS de Production**, l'abandon du dogme "All-Intra" au profit d'un encodage **HEVC Long-GOP matérielle** permet de tripler les gains : une vitesse de génération maximale (grâce au VDENC et à la réduction des E/S), une taille de fichier minimale (grâce à l'efficacité du H.265), et une fluidité maintenue par la puissance brute du client MacBook Pro M4 Max.

Pour le **NAS de Développement**, l'approche minimaliste (540p, H.264 CAVLC) transforme une machine inadaptée en un outil de travail fonctionnel, capable de fournir des rushes de référence rapidement sans compromettre la stabilité du serveur.

Cette architecture "sur-mesure" exploite chaque once de silicium disponible pour servir la priorité absolue : la vitesse de mise à disposition des médias.

#### **Sources des citations**

1. Optimisation Proxies Vidéo FFmpeg Premiere  
2. Proxy HEVC S-Log3 QSV Intel/Mac