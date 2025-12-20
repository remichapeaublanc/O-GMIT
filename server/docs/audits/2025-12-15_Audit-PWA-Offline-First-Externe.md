# **Rapport d'Audit Technique et d'Architecture Logicielle : Système "Mobile Offline-First" pour Gestion de Rushs en Environnement Extrême**

Auteur : Architecte Logiciel Sénior, Spécialiste Mobile & Offline-First  
Date : 15 Décembre 2025  
Objet : Audit des risques iOS, sélection d'architecture et stratégie de synchronisation sur réseau local fermé (NAS).

## **1\. Synthèse Managériale et Analyse du Contexte Opérationnel**

### **1.1 Définition de la Mission et Enjeux Critiques**

La mission confiée porte sur la conception, la validation et la sécurisation d'une brique logicielle critique destinée à des cadreurs opérant dans des conditions qualifiées d'extrêmes. Le terme "extrême" ici ne renvoie pas uniquement aux conditions climatiques ou géographiques (désert, haute montagne, zones blanches), mais définit surtout un environnement numérique hostile caractérisé par l'absence totale de connectivité réseau durant les phases de production (tournage) et une connectivité limitée, intermittente et fermée (LAN/Wi-Fi sans Internet) durant les phases de synchronisation au bivouac.

L'application a pour but premier la collecte de métadonnées — notes textuelles, tags, références de plans, géolocalisation, et potentiellement photos de repérage — associées aux rushs vidéo. Cette tâche s'effectue quasi exclusivement en mode déconnecté (*offline*). La synchronisation des données ne survient qu'au retour à la base vie, via un réseau Wi-Fi local hébergé par un serveur NAS (Network Attached Storage), agissant comme puits de données centralisé avant la post-production.

Contrairement à une application grand public où la perte de données, bien que frustrante, est souvent tolérable ou récupérable via un cloud omniprésent, le scénario présent impose une **fiabilité absolue**. La perte de notes de tournage (qui permettent le dérushage, l'identification des "bonnes prises" et le montage ultérieur) représente un coût financier et opérationnel majeur. Une note perdue peut signifier des heures de recherche en post-production, voire l'impossibilité d'identifier un plan spécifique. Dès lors, la notion de "Offline-First" ne doit pas être un simple vernis technologique ajouté à une application web standard, mais le paradigme fondateur de l'architecture.

### **1.2 Périmètre de l'Audit et Méthodologie**

Ce rapport exhaustif couvre les axes fondamentaux demandés par la maîtrise d'ouvrage, en s'appuyant sur une analyse technique rigoureuse des contraintes des systèmes d'exploitation mobiles actuels, et plus spécifiquement iOS, souvent source de complexité dans les projets Web/Hybrides. L'analyse se décompose comme suit :

1. **Audit des Risques iOS (WebKit)** : Une analyse en profondeur des mécanismes d'éviction de données d'Apple (Intelligent Tracking Prevention, Quotas), souvent sous-estimés par les développeurs web, qui menacent directement la pérennité des données locales sur les iPhone/iPad des cadreurs.  
2. **Architecture Applicative Comparative** : Une confrontation technique entre les approches Progressive Web App (PWA), Hybride (Capacitor) et Native, avec une recommandation ferme basée sur la sécurité des données et la maintenabilité.  
3. **Stratégie de Données et Synchronisation** : Le choix critique de la base de données locale (SQLite vs IndexedDB) et la définition détaillée d'un protocole de réplication résilient vers un backend Python hébergé sur NAS.  
4. **Infrastructure Réseau et Déploiement** : La gestion des contraintes HTTPS locales, des certificats SSL en réseau fermé, et du déploiement conteneurisé sur architecture NAS.

L'approche adoptée est celle du "Worst-Case Scenario" : nous concevons le système en partant du principe que le réseau va échouer, que le stockage sera saturé par les vidéos, et que l'OS tentera de tuer les processus d'arrière-plan.

## ---

**2\. Audit Critique de la Plateforme iOS : Le Piège de la Persistance Web**

L'un des risques majeurs identifiés pour ce projet réside paradoxalement dans le choix du matériel : l'utilisation de terminaux iOS (iPhone/iPad) par les cadreurs. Si le matériel Apple est réputé pour sa qualité de construction et ses capacités vidéo, son système d'exploitation impose, via son moteur WebKit (qui propulse Safari mais aussi toutes les vues web sur iOS), des politiques de gestion du stockage extrêmement agressives. Ces politiques entrent en conflit direct avec le besoin métier de conservation de données hors ligne sur de longues périodes sans interaction réseau.

### **2.1 La Politique d'Éviction des 7 Jours (ITP et Script-Writable Storage)**

Il est impératif pour l'équipe de développement de comprendre que sur iOS, le stockage local accessible via JavaScript (IndexedDB, LocalStorage, Cache API, Service Workers) n'est pas considéré comme "persistant" par défaut au sens où l'entend un développeur d'application native. Depuis l'introduction de l'Intelligent Tracking Prevention (ITP) 2.1, et ses renforcements successifs jusqu'à iOS 17 et 18, Safari applique une règle stricte de nettoyage des données pour préserver la vie privée des utilisateurs et limiter le pistage publicitaire.

La règle d'or, souvent ignorée, est la suivante : **tout stockage accessible par script ("Script-Writable Storage") est susceptible d'être intégralement effacé après 7 jours d'inactivité de l'utilisateur sur le site web ou l'application web concernée**.1

#### **Mécanisme et Déclencheur**

Cette "inactivité" est définie par l'absence d'interaction utilisateur explicite (un clic, une touche, une saisie clavier). Le simple fait que l'application soit ouverte en arrière-plan ou qu'un script tourne ne compte pas comme une interaction.

* **Scénario de Risque Métier** : Imaginons un cadreur qui utilise l'application intensivement pendant les 3 premiers jours d'un tournage de deux semaines. Les jours suivants sont consacrés à des déplacements, du repos, ou des tâches ne nécessitant pas de notes (ex: installation technique). Si le cadreur n'ouvre pas l'application et n'interagit pas avec elle pendant plus de 7 jours glissants, iOS est programmé pour considérer les données de cette origine (le site web de l'app) comme obsolètes ou potentiellement traçantes. Au 8ème jour, lors de la réouverture pour une nouvelle session de rushs, l'application pourrait se lancer comme au premier jour, avec une base de données IndexedDB vide. Toutes les notes non synchronisées des 3 premiers jours seraient irrémédiablement perdues.1

#### **Distinction PWA "Home Screen" vs Navigateur**

Historiquement, l'ajout d'une PWA à l'écran d'accueil (Add to Home Screen \- A2HS) offrait une forme d'exemption à cette règle des 7 jours, sanctuarisant le stockage. Cependant, cette protection s'est révélée fragile et dépendante des caprices des mises à jour d'iOS :

* **Volatilité d'iOS 17** : Avec la sortie d'iOS 17.4, Apple a temporairement désactivé le support des Web Apps sur l'écran d'accueil en Union Européenne pour se conformer au Digital Markets Act (DMA), forçant leur ouverture dans le navigateur par défaut et supprimant potentiellement le stockage isolé associé.4 Bien que cette décision ait été partiellement annulée sous la pression des développeurs, cet épisode démontre la volatilité extrême du support PWA chez Apple. Une simple mise à jour mineure de l'OS peut compromettre l'architecture de stockage.  
* **Le "Bug" de l'Inactivité** : Même installée sur l'écran d'accueil, une PWA reste soumise à des heuristiques de nettoyage en cas de non-utilisation prolongée (plusieurs semaines).6 Le système ne garantit pas la pérennité éternelle des données comme il le fait pour une application native compilée.

### **2.2 La Gestion des Quotas et la "Pression de Stockage"**

Outre la limite temporelle, la limite volumétrique est un facteur de risque critique dans votre contexte "Gestion de Rushs". Les cadreurs vont filmer en haute définition (4K, ProRes), saturant rapidement le stockage physique des téléphones.

L'architecture de gestion de stockage d'iOS repose sur le concept de "Storage Pressure". Lorsque l'espace disque disponible devient critique, l'OS cherche agressivement à libérer de l'espace.

* **Hiérarchie de Suppression** : iOS privilégie toujours les données utilisateur "actives" (Photos, Vidéos, Documents iCloud) et les applications natives. Les données des sites web (caches, IndexedDB) sont considérées comme "reconstructibles" (téléchargeables à nouveau depuis le serveur) et sont donc les premières à être purgées.7  
* **Quotas WebKit** : Pour une application WebKit (Safari ou PWA), le quota par origine est généralement limité à environ 60% de l'espace disque total *dans le meilleur des cas* pour une "Browser App", mais peut être beaucoup plus restreint (15-20%) pour une application web classique ou si l'espace global est faible.7 Plus grave, l'OS peut décider d'évincer une origine entière (suppression totale de l'IndexedDB) sans prévenir l'utilisateur ni l'application, rendant toute gestion d'erreur impossible côté code JavaScript.

### **2.3 L'Illusion de la Persistance via API**

La spécification W3C propose une API navigator.storage.persist() permettant à une application web de demander explicitement au navigateur de ne pas nettoyer ses données. Si cette méthode fonctionne relativement bien sur Chrome/Android (où elle demande souvent la permission à l'utilisateur), son implémentation sur iOS est défaillante et opaque.

Les recherches et retours d'expérience montrent que sur iOS (WebKit) :

* L'appel à navigator.storage.persist() renvoie souvent false, même pour une application installée sur l'écran d'accueil.8  
* Safari ne délègue pas cette décision à l'utilisateur (pas de popup "Autoriser ce site à stocker des données?"). La décision est prise par un algorithme interne "Black Box" basé sur l'historique d'interaction.8  
* Même si la méthode renvoie true, la protection n'est pas absolue contre une purge déclenchée par une "pression de stockage" extrême (disque plein), situation nominale pour un téléphone de cadreur.11

### **2.4 Limitations Fonctionnelles du Mode PWA**

Au-delà du risque de perte de données, l'approche PWA pure sur iOS souffre de limitations fonctionnelles qui entravent directement les besoins métier exprimés (Sync, Géolocalisation) :

1. **Absence de Background Sync** : iOS ne supporte pas l'API Background Sync pour les PWA.6 Cela signifie que si un cadreur rentre au bivouac, téléphone verrouillé dans la poche, et entre dans la zone de couverture du Wi-Fi NAS, la synchronisation ne se lancera pas. Il faudra déverrouiller le téléphone et ouvrir l'application au premier plan pour initier le transfert. C'est un point de friction majeur.  
2. **Géolocalisation en Arrière-plan** : Pour géotagguer automatiquement les rushs sans que le cadreur n'ait à sortir son téléphone à chaque plan, l'application doit accéder au GPS en arrière-plan. Cette capacité est strictement interdite aux PWA sur iOS dès lors que l'écran est verrouillé ou que l'utilisateur change d'application.14

### **2.5 Verdict de l'Audit**

**Niveau de Risque : CRITIQUE.**

S'appuyer sur une architecture PWA pure (exécution dans Safari/WebKit) pour stocker des notes uniques, critiques et irremplaçables dans un environnement où le stockage sera sous tension et les connexions rares est une erreur d'ingénierie. Le risque de perte de données par éviction silencieuse (règle des 7 jours ou manque d'espace) est systémique et non mitigable par du code JavaScript. L'application doit impérativement sortir du "bac à sable" web pour la couche de données.

## ---

**3\. Analyse Comparative des Architectures Mobiles**

Pour répondre à l'impératif de sécurité des données tout en conservant une vélocité de développement, nous comparons trois stratégies architecturales.

### **3.1 Option A : Progressive Web App (PWA) Pure**

* **Description** : Application Web standard (HTML/JS/CSS) servie via un Service Worker.  
* **Avantages** : Codebase unique, déploiement instantané (il suffit de mettre à jour les fichiers sur le NAS), pas de soumission aux App Stores.  
* **Inconvénients** : Comme démontré dans l'audit (Section 2), la persistance des données est volatile sur iOS. Pas d'accès aux API natives critiques (Background Geo, Filesystem réel).  
* **Conclusion** : **Disqualifiée** pour la production. Peut servir de prototype, mais inacceptable pour le déploiement terrain.

### **3.2 Option B : Architecture Hybride Native (Capacitor / Ionic)**

* **Description** : Cette approche utilise les technologies web standard pour l'interface utilisateur, mais encapsule l'application dans un conteneur natif (IPA pour iOS, APK pour Android) via **Capacitor**. Capacitor agit comme un pont ("Bridge") entre le code JS et les fonctionnalités natives.15  
* **Mécanisme de Persistance (Le "Game Changer")** : Contrairement à une PWA, une application Capacitor est une vraie application native aux yeux de l'OS. Elle a accès au système de fichiers réel (et non virtuel) et peut utiliser des plugins pour instancier une base de données **SQLite** native. Ce fichier de base de données est stocké dans le dossier "Documents" ou "Library" de l'application, un espace sanctuarisé par iOS qui n'est **jamais** purgé par les algorithmes de nettoyage, sauf désinstallation explicite par l'utilisateur.17  
* **Capacités Offline** : Accès complet aux API natives via plugins (Background Geolocation, Network Status précis, FileSystem pour stocker des photos/médias lourds sans limite de quota navigateur).14  
* **Développement** : Permet à une équipe web de produire du natif sans apprendre Swift/Kotlin.  
* **Mise à jour** : Capacitor supporte des mécanismes de "Live Update" (téléchargement de nouveaux bundles JS/HTML depuis le serveur) qui permettent de mettre à jour la logique métier sans re-compiler le binaire natif, un atout décisif pour des mises à jour au bivouac sans accès à l'App Store.

### **3.3 Option C : Native Pur (Swift/Kotlin) ou Cross-Platform Compilé (Flutter)**

* **Description** : Développement spécifique pour chaque plateforme ou utilisation de Flutter (Dart) qui compile en code machine ARM.  
* **Avantages** : Performance brute maximale (utile pour du traitement vidéo temps réel ou de la 3D), gestion fine des threads. Flutter offre une excellente cohérence visuelle.20  
* **Inconvénients** : Courbe d'apprentissage plus élevée (Dart ou Swift). La gestion de la synchronisation demande des implémentations spécifiques ou l'usage de librairies complexes comme WatermelonDB ou Realm qui nécessitent souvent beaucoup de configuration native ("Eject" dans React Native).  
* **Conclusion** : Une alternative solide, mais potentiellement surdimensionnée ("overkill") si l'application est essentiellement constituée de formulaires de saisie et de listes. Le coût de maintenance de deux bases de code (ou d'une base Flutter complexe) est supérieur à l'approche Hybride.

### **3.4 Tableau Comparatif Décisionnel**

| Critère Critique | PWA (Browser) | Capacitor (Hybride) | Flutter (Natif) |
| :---- | :---- | :---- | :---- |
| **Persistance Données iOS** | ⚠️ **Risque Critique** (7 jours/Éviction) | ✅ **Sûre** (SQLite Natif) | ✅ **Sûre** (SQLite/Isar) |
| **Accès Background** | ❌ Non (sauf rares exceptions) | ✅ Oui (Plugins natifs) | ✅ Oui (Isolates/Services) |
| **Géolocalisation Offline** | ⚠️ Tant que l'app est ouverte | ✅ Oui (Background Geo plugin) | ✅ Oui |
| **Synchronisation** | Manuel (App ouverte) | ✅ Background Fetch possible | ✅ Background Fetch robuste |
| **Coût Développement** | Faible | Moyen | Élevé |
| **Mise à jour (Hors Store)** | Très simple (Reload) | ✅ Possible (Live Update) | ❌ Complexe (Réinstall APK) |

Recommandation d'Architecture : Option B (Capacitor).  
C'est le point d'équilibre optimal. Elle résout le problème fatal de l'éviction iOS grâce à SQLite natif tout en permettant de réutiliser l'expertise Web pour construire l'interface de saisie des notes.

## ---

**4\. Stratégie de Données : Le Paradigme "Local-First"**

Dans un environnement où la connexion est l'exception et non la règle, l'architecture de données doit être inversée par rapport aux standards web actuels. L'état de vérité (*Source of Truth*) n'est pas le serveur, mais le terminal du cadreur. Le serveur NAS devient un simple réceptacle de consolidation et de sauvegarde.

### **4.1 Le Choix de la Base de Données Locale : SQLite via Capacitor**

Pour garantir la pérennité identifiée en section 2, nous excluons formellement IndexedDB et LocalStorage pour les données métier.

**La solution préconisée est l'utilisation de SQLite** via le plugin @capacitor-community/sqlite.17

* **Fiabilité** : SQLite est une base de données transactionnelle (ACID). Elle garantit que si une note est enregistrée, elle est physiquement écrite sur le disque (pas seulement en mémoire). En cas de crash de l'application ou de batterie vide, la base ne sera pas corrompue.  
* **Sécurité** : Le plugin permet d'utiliser SQLCipher pour chiffrer le fichier de base de données à la volée. En cas de vol ou de perte du téléphone dans le désert, les données de production restent inaccessibles sans la clé.  
* **Indépendance** : Le fichier .db généré est un fichier standard. En cas de bug critique de l'application empêchant la sync, il est techniquement possible d'extraire ce fichier via USB et de lire les données sur un ordinateur avec n'importe quel client SQL. C'est une "porte de sortie" de secours inestimable en conditions extrêmes.

### **4.2 Framework de Synchronisation : RxDB vs WatermelonDB**

Développer un moteur de synchronisation "maison" (gestion des diffs, timestamps, résolution de conflits, retry, batching) est une tâche complexe et source de bugs. Il est crucial d'adopter une solution "Offline-First" éprouvée qui s'interface avec SQLite.

#### **Option 1 : RxDB (Reactive Database)**

* **Modèle** : NoSQL, orienté documents (JSON). Très proche de l'écosystème JavaScript.  
* **Architecture de Sync** : RxDB possède un protocole de réplication agnostique très puissant. Il ne nécessite pas forcément CouchDB en backend (bien qu'il soit compatible). Il peut se synchroniser avec n'importe quelle API HTTP (REST, GraphQL) ou via WebSocket.23  
* **Adaptabilité** : RxDB dispose d'un adaptateur performant (rxdb-adapter-sqlite) pour utiliser SQLite comme moteur de stockage sous-jacent dans Capacitor.  
* **Gestion des Conflits** : La logique de résolution de conflits est exécutée côté client. Si le serveur détecte un conflit, il renvoie l'état serveur au client, qui exécute une fonction JavaScript pour fusionner les données. C'est idéal pour soulager le NAS.

#### **Option 2 : WatermelonDB**

* **Modèle** : Relationnel, SQL-centric. Construit spécifiquement pour React Native et SQLite.  
* **Performance** : Extrêmement performant pour des très grands jeux de données (milliers d'enregistrements) grâce à son architecture "Lazy Loading".25  
* **Sync** : Protocole "Pull/Push" basé sur des timestamps. Il demande plus de rigueur dans l'implémentation backend.  
* **Limitations** : Moins flexible que RxDB si le schéma de données des notes évolue fréquemment (ajout de champs "Température", "Type d'objectif", etc. à la volée).

Recommandation : RxDB avec stockage SQLite.  
Pourquoi? La flexibilité du schéma JSON est précieuse pour des "notes de tournage" qui sont par nature polymorphes. De plus, le protocole de réplication de RxDB (support des attachments pour des photos/voix, support WebSocket pour le temps réel futur) est plus complet "out-of-the-box" pour une intégration avec un backend Python personnalisé.24

### **4.3 Architecture du Protocole de Synchronisation (Le "NAS Sync")**

Le scénario "Bivouac" impose une architecture spécifique :

* **Serveur** : NAS Synology ou QNAP.  
* **Réseau** : Wi-Fi Local fermé (ex: 192.168.1.x), potentiellement instable si 20 personnes se connectent.  
* **Contrainte** : Pas d'accès Internet pour valider des tokens ou certificats.

Nous proposons une architecture **Client-Serveur RESTful** optimisée pour le "Burst Sync" (synchronisation rapide et massive le soir).

#### **Le Backend sur NAS (Python/FastAPI)**

L'utilisation de Python sur le NAS est pertinente pour s'interfacer facilement avec le système de fichiers (pour stocker les photos/vidéos associées aux notes) et pour sa facilité de déploiement via Docker. **FastAPI** est recommandé pour sa performance (asynchrone) et sa documentation automatique.

Détail du Protocole de Sync RxDB (Implémentation Python) :  
Le protocole de réplication RxDB v13+ repose sur une approche "Dumb Server" (Serveur Passif).24 Le serveur n'a pas besoin de connaître la logique métier complexe, il sert juste de magasin de versions.

1. **Pull Endpoint (GET /pull)** :  
   * Le client envoie : { lastCheckpoint: \<timestamp\_derniere\_sync\>, limit: 100 }.  
   * Le serveur exécute : SELECT \* FROM notes WHERE updated\_at \> lastCheckpoint ORDER BY updated\_at LIMIT 100\.  
   * Le serveur répond : { documents: \[...\], checkpoint: \<nouveau\_timestamp\_max\> }.  
   * *Avantage* : Si la connexion coupe, le client sait exactement où il s'est arrêté grâce au checkpoint.  
2. **Push Endpoint (POST /push)** :  
   * Le client envoie un tableau de documents modifiés localement.  
   * Le serveur tente d'appliquer les modifications (INSERT ou UPDATE).  
   * **Gestion de Conflit Optimiste** : Si le serveur détecte qu'un document a été modifié par quelqu'un d'autre depuis le dernier Pull (via un timestamp updated\_at supérieur en base), il **rejette** l'écriture (Code 409 Conflict) et renvoie la version actuelle du serveur.  
   * RxDB sur le client reçoit le conflit, et c'est au code client de décider (ex: "Merge" des deux textes de notes, ou "Last Write Wins" forcé).

Ce modèle est extrêmement robuste. Il n'y a pas d'état complexe maintenu sur le serveur (Stateless), ce qui est idéal pour un container Docker sur un NAS aux ressources limitées.

## ---

**5\. Infrastructure Réseau du Bivouac : Le Défi HTTPS et Docker**

L'environnement "Offline LAN" pose un problème technique majeur pour les technologies Web modernes : la sécurité contextuelle.

### **5.1 La Contrainte "Secure Context"**

Les navigateurs modernes (et les WebViews) bloquent l'accès à de nombreuses API puissantes (Service Workers, Géolocalisation, Crypto) si la page n'est pas servie dans un "Secure Context".

* http://localhost est sécurisé.  
* https://... avec un certificat valide est sécurisé.  
* http://192.168.x.x (IP locale du NAS) est considéré comme **insécurisé**.

Si votre application mobile tente de contacter le NAS en HTTP simple, ou si elle tente d'utiliser des fonctionnalités crypto (nécessaires pour RxDB parfois) dans un contexte non sécurisé, cela échouera. De plus, iOS impose par défaut l'App Transport Security (ATS) qui bloque les connexions HTTP claires.

### **5.2 Solutions pour le Bivouac : Contourner le SSL**

#### **Le Problème des Certificats**

Sur un réseau local sans internet, on ne peut pas utiliser de certificats Let's Encrypt standards (qui nécessitent une validation DNS publique). On doit utiliser des certificats auto-signés.  
Or, une application mobile standard refusera de se connecter à un serveur avec un certificat auto-signé inconnu (erreur SSL Handshake). Installer manuellement le certificat racine (Root CA) sur chaque téléphone de cadreur est une tâche lourde et fragile.29

#### **La Solution Architecturale : Capacitor Native HTTP**

L'avantage décisif de Capacitor ici est sa capacité à "sortir" du navigateur pour faire les requêtes réseau.  
Au lieu d'utiliser l'API fetch() standard du navigateur (qui est stricte sur le SSL), nous utiliserons le plugin Capacitor HTTP (ou @capacitor-community/http).

* Ce plugin permet d'exécuter les requêtes HTTP au niveau natif (Swift/Kotlin).  
* Il permet de configurer le "SSL Pinning" ou, dans notre cas, de **désactiver la vérification SSL** pour les IP locales spécifiques du NAS.  
* Cela permet à l'application de communiquer en HTTPS auto-signé (chiffré mais non vérifié) ou même en HTTP clair (si ATS est configuré pour l'autoriser) avec le NAS, sans aucune configuration manuelle sur les téléphones des utilisateurs.

### **5.3 Déploiement sur le NAS (Docker)**

Les NAS modernes (Synology DSM 7+, QNAP QTS) supportent Docker, ce qui est le moyen idéal de déployer le backend Python sans dépendre des paquets exotiques du système NAS.

Attention à l'Architecture CPU :  
Beaucoup de NAS compacts ou d'entrée de gamme utilisent des processeurs ARM64 (comme les Raspberry Pi ou les puces Apple Silicon). D'autres utilisent du x86/AMD64 (Intel Celeron/Atom).

* Il est impératif de construire ("Build") les images Docker pour l'architecture cible du NAS.  
* Python et PostgreSQL ont des images officielles compatibles multi-arch (linux/amd64 et linux/arm64), ce qui simplifie le déploiement.31

**Stack Docker Compose recommandée pour le NAS :**

1. **Service App** : Python FastAPI (API de Sync).  
2. **Service DB** : PostgreSQL (Pour stocker les données consolidées).  
3. **Service Reverse Proxy** (Nginx/Traefik) : Pour gérer le SSL auto-signé et router les requêtes.  
4. **Réseau** : Configuration en mode host ou mappage de ports fixes (ex: 8080\) pour assurer la visibilité sur le LAN.

## ---

**6\. Recommandations Détaillées et Feuille de Route**

Pour réussir cette mission critique "Offline-First", voici la feuille de route technique prescrite, intégrant les éléments manquants identifiés dans l'analyse.

### **6.1 Stack Technologique Cliente (Mobile)**

* **Framework** : **Ionic / Capacitor** (avec React, Vue ou Angular selon expertise équipe).  
* **Stockage Données** : Plugin **@capacitor-community/sqlite**. Utilisation impérative pour les métadonnées.  
* **Stockage Médias** : Plugin **@capacitor/filesystem** pour stocker les photos/sons dans le dossier "Documents" natif. Ne pas stocker de gros BLOBs dans SQLite.  
* **Moteur Sync** : **RxDB** configuré avec l'adaptateur rxdb-adapter-sqlite.  
* **Géolocalisation** : Plugin **@capacitor/geolocation**.  
  * *Configuration iOS* : Dans Info.plist, ajouter NSLocationAlwaysAndWhenInUseUsageDescription si un tracking passif est requis, ou NSLocationWhenInUseUsageDescription si le tag se fait uniquement à la prise de note.  
  * *Note* : Le "Background Geolocation" consomme de la batterie. Prévoir une option pour désactiver le tracking continu si nécessaire.

### **6.2 Stack Technologique Serveur (NAS Bivouac)**

* **Support** : Docker Compose.  
* **Langage** : **Python (FastAPI)**. Robuste, typé (Pydantic), facile à interfacer avec des outils vidéo (FFmpeg) si besoin de traiter des fichiers ultérieurement.  
* **Base de Données** : **PostgreSQL**. Fiabilité éprouvée.  
* **Découverte de Service** : Implémenter un broadcast **mDNS (Bonjour/Avahi)** sur le NAS pour annoncer le service \_http.\_tcp.local. Côté mobile, utiliser un plugin mDNS pour découvrir l'IP du NAS automatiquement sans saisie manuelle.

### **6.3 Gestion du "Worklfow" de Synchronisation**

1. **Phase Tournage (Journée)** : App déconnectée.  
   * Le cadreur crée une note. RxDB écrit dans SQLite.  
   * Si photo/audio : Fichier écrit sur Filesystem, chemin relatif stocké en base.  
   * Géolocalisation récupérée via GPS natif et stockée dans la note.  
2. **Phase Retour Bivouac (Soir)** :  
   * Le cadreur se connecte au Wi-Fi.  
   * L'application détecte le réseau (Network Plugin) et résout l'IP du NAS via mDNS.  
   * **Sync des Données** : RxDB lance la réplication Pull/Push des métadonnées JSON vers l'API Python.  
   * **Sync des Fichiers** : Une fois la note confirmée (ACK du serveur), un processus d'upload séparé envoie les fichiers médias (photos/audio) via un endpoint POST Multipart standard.  
3. **Phase Conflits** :  
   * Si un monteur a annoté le rush sur le NAS entre-temps, RxDB sur le mobile reçoit la mise à jour.  
   * Stratégie de fusion "Smart Merge" (concaténation des notes) implémentée en JS pour ne rien perdre.

### **6.4 Sécurité des Données et Backup**

* **Chiffrement** : Si les téléphones contiennent des infos sensibles, activer le chiffrement SQLCipher sur la base SQLite mobile.  
* **Redondance NAS** : Configurer le NAS en RAID 1 (Miroir).  
* **Backup "Cold Storage"** : Prévoir un script Python sur le NAS qui exporte chaque nuit la base PostgreSQL en fichiers JSON plats sur une clé USB connectée au NAS. C'est l'assurance vie ultime en cas de corruption logicielle.

## **7\. Conclusion**

Le développement d'une application "Offline-First" pour iOS en conditions extrêmes ne tolère pas l'approximation des standards web classiques. Les mécanismes de protection d'Apple (éviction 7 jours) et les contraintes réseaux du bivouac (HTTPS, LAN fermé) sont des obstacles mortels pour une simple PWA.

L'adoption d'une architecture **Hybride (Capacitor) couplée à une base de données locale native (SQLite)** est la seule voie viable pour garantir l'intégrité des notes de tournage. Elle offre la robustesse du natif avec la flexibilité du web. Couplée à un serveur de synchronisation léger sur NAS (Python/Docker) et le protocole de réplication RxDB, vous obtiendrez un système résilient, capable d'encaisser les ruptures de réseau, les batteries faibles et les disques pleins, garantissant que chaque note prise dans le désert arrive intacte sur la table de montage.

### ---

**Annexe Technique A : Schéma de Données et Protocole**

#### **Modèle de Données JSON (RxDB Schema)**

Pour assurer l'unicité des données en mode distribué offline, l'utilisation d'UUID v4 pour les clés primaires est obligatoire.

| Champ | Type | Description |
| :---- | :---- | :---- |
| id | String (UUID) | Clé primaire unique générée sur le mobile. |
| rush\_id | String | Identifiant du média vidéo (Timecode ou nom fichier). |
| content | String | Corps de la note textuelle. |
| media\_paths | Array | Chemins relatifs des photos/vocaux sur le filesystem. |
| gps\_lat | Number | Latitude au moment de la note. |
| gps\_lng | Number | Longitude au moment de la note. |
| updated\_at | Number (Timestamp) | Crucial pour la sync. Mis à jour à chaque edit. |
| is\_deleted | Boolean | "Soft Delete". Indique si la note est supprimée (ne jamais DELETE physiquement). |

#### **Configuration Sync RxDB (Client JS)**

JavaScript

import { createRxDatabase } from 'rxdb';  
import { getRxStorageSQLite } from 'rxdb-storage-sqlite';  
import { CapacitorHttp } from '@capacitor/core';

// Initialisation Base SQLite Native  
const db \= await createRxDatabase({  
  name: 'rushs\_db',  
  storage: getRxStorageSQLite({  
    sqliteBasics: require('@capacitor-community/sqlite')  
  }),  
  multiInstance: false // Performance sur mobile  
});

// Réplication Custom via CapacitorHttp (Bypass SSL)  
const replicationState \= await db.notes.sync({  
    // Adresse résolue via mDNS ou IP statique  
    remote: 'http://192.168.1.10:8080/api/sync',   
    direction: { pull: true, push: true },  
    // Custom Fetcher utilisant le plugin natif  
    fetch: async (url, options) \=\> {  
        const response \= await CapacitorHttp.request({  
            method: options.method,  
            url: url,  
            headers: options.headers,  
            data: options.body,  
            // Option critique pour certificats auto-signés  
            disableSchemeChecks: true   
        });  
        return {  
            ok: response.status \>= 200 && response.status \< 300,  
            status: response.status,  
            json: () \=\> Promise.resolve(response.data)  
        };  
    }  
});

*Fin du Rapport.*

#### **Sources des citations**

1. This can't seriously be how Apple's WebKit engine works, right? : r/webdev \- Reddit, consulté le décembre 15, 2025, [https://www.reddit.com/r/webdev/comments/11qalm2/this\_cant\_seriously\_be\_how\_apples\_webkit\_engine/](https://www.reddit.com/r/webdev/comments/11qalm2/this_cant_seriously_be_how_apples_webkit_engine/)  
2. Expiration Cap Removed From JavaScript Cookies In WebKit Browsers | Simo Ahava's blog, consulté le décembre 15, 2025, [https://www.simoahava.com/privacy/first-party-cookies-webkit-revisited/](https://www.simoahava.com/privacy/first-party-cookies-webkit-revisited/)  
3. Navigating Safari/iOS PWA Limitations and Bugs: Essential Tips and Tricks \- Vinova SG, consulté le décembre 15, 2025, [https://vinova.sg/navigating-safari-ios-pwa-limitations/](https://vinova.sg/navigating-safari-ios-pwa-limitations/)  
4. A note on iOS 17.4 and PWAs \- Ionic Blog, consulté le décembre 15, 2025, [https://ionic.io/blog/a-note-on-ios-17-4-and-pwas](https://ionic.io/blog/a-note-on-ios-17-4-and-pwas)  
5. So, what exactly did Apple break in the EU? \- Blogccasion, consulté le décembre 15, 2025, [https://blog.tomayac.com/2024/02/28/so-what-exactly-did-apple-break-in-the-eu/](https://blog.tomayac.com/2024/02/28/so-what-exactly-did-apple-break-in-the-eu/)  
6. 11 Major Progressive Web App Limitations to iOS Users \- Tigren, consulté le décembre 15, 2025, [https://www.tigren.com/blog/progressive-web-app-limitations/](https://www.tigren.com/blog/progressive-web-app-limitations/)  
7. Updates to Storage Policy \- WebKit, consulté le décembre 15, 2025, [https://webkit.org/blog/14403/updates-to-storage-policy/](https://webkit.org/blog/14403/updates-to-storage-policy/)  
8. Storage quotas and eviction criteria \- Web APIs \- MDN Web Docs, consulté le décembre 15, 2025, [https://developer.mozilla.org/en-US/docs/Web/API/Storage\_API/Storage\_quotas\_and\_eviction\_criteria](https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria)  
9. How to make browser storage persistent on MacOS? \- Stack Overflow, consulté le décembre 15, 2025, [https://stackoverflow.com/questions/57934528/how-to-make-browser-storage-persistent-on-macos](https://stackoverflow.com/questions/57934528/how-to-make-browser-storage-persistent-on-macos)  
10. Persistent storage \- What PWA Can Do Today, consulté le décembre 15, 2025, [https://whatpwacando.today/storage/](https://whatpwacando.today/storage/)  
11. Does navigator.storage.persist() only protect against data removal in the case of storage pressure? \- Stack Overflow, consulté le décembre 15, 2025, [https://stackoverflow.com/questions/78474823/does-navigator-storage-persist-only-protect-against-data-removal-in-the-case-o](https://stackoverflow.com/questions/78474823/does-navigator-storage-persist-only-protect-against-data-removal-in-the-case-o)  
12. How to avoid local web app data being erased? \- Stack Overflow, consulté le décembre 15, 2025, [https://stackoverflow.com/questions/61685257/how-to-avoid-local-web-app-data-being-erased](https://stackoverflow.com/questions/61685257/how-to-avoid-local-web-app-data-being-erased)  
13. Apple's PWA Limitations Are Deliberate, Not Negligence – A Push to Keep Users in the App Store \- Reddit, consulté le décembre 15, 2025, [https://www.reddit.com/r/PWA/comments/1n6e22q/apples\_pwa\_limitations\_are\_deliberate\_not/](https://www.reddit.com/r/PWA/comments/1n6e22q/apples_pwa_limitations_are_deliberate_not/)  
14. Geolocation Capacitor Plugin API, consulté le décembre 15, 2025, [https://capacitorjs.com/docs/apis/geolocation](https://capacitorjs.com/docs/apis/geolocation)  
15. Mobile Application: Should You Choose Capacitor? Use Cases \- Edana, consulté le décembre 15, 2025, [https://edana.ch/en/2025/07/31/should-you-still-choose-capacitor-today-for-which-types-of-mobile-projects-does-it-remain-relevant/](https://edana.ch/en/2025/07/31/should-you-still-choose-capacitor-today-for-which-types-of-mobile-projects-does-it-remain-relevant/)  
16. what is the difference between using Capacitor and using a web-view inside a native app?, consulté le décembre 15, 2025, [https://www.reddit.com/r/webdev/comments/163oeu4/what\_is\_the\_difference\_between\_using\_capacitor/](https://www.reddit.com/r/webdev/comments/163oeu4/what_is_the_difference_between_using_capacitor/)  
17. Storage | Capacitor Documentation, consulté le décembre 15, 2025, [https://capacitorjs.com/docs/guides/storage](https://capacitorjs.com/docs/guides/storage)  
18. Choosing the Right Data Storage Solution: Ionic Storage, Capacitor Preferences, SQLite, or Ionic Secure Storage?, consulté le décembre 15, 2025, [https://ionic.io/blog/choosing-a-data-storage-solution-ionic-storage-capacitor-storage-sqlite-or-ionic-secure-storage](https://ionic.io/blog/choosing-a-data-storage-solution-ionic-storage-capacitor-storage-sqlite-or-ionic-secure-storage)  
19. Filesystem Capacitor Plugin API | Capacitor Documentation, consulté le décembre 15, 2025, [https://capacitorjs.com/docs/apis/filesystem](https://capacitorjs.com/docs/apis/filesystem)  
20. Flutter vs. PWA: Which One Is Right for Your Business? \- LeanCode, consulté le décembre 15, 2025, [https://leancode.co/blog/flutter-vs-pwa](https://leancode.co/blog/flutter-vs-pwa)  
21. Flutter Apps vs PWAs \- Which Should You Build? \- MobiLoud, consulté le décembre 15, 2025, [https://www.mobiloud.com/blog/flutter-vs-pwa](https://www.mobiloud.com/blog/flutter-vs-pwa)  
22. What database solution to choose for offline data storage (complex data) \- Capacitor \- Ionic Forum, consulté le décembre 15, 2025, [https://forum.ionicframework.com/t/what-database-solution-to-choose-for-offline-data-storage-complex-data/238856](https://forum.ionicframework.com/t/what-database-solution-to-choose-for-offline-data-storage-complex-data/238856)  
23. RxDB \- JavaScript Database, consulté le décembre 15, 2025, [https://rxdb.info/](https://rxdb.info/)  
24. RxDB realtime Sync Engine for Local-First Apps | RxDB \- JavaScript Database, consulté le décembre 15, 2025, [https://rxdb.info/replication.html](https://rxdb.info/replication.html)  
25. Synchronization \- WatermelonDB, consulté le décembre 15, 2025, [https://watermelondb.dev/docs/Sync/Intro](https://watermelondb.dev/docs/Sync/Intro)  
26. Offline-First Database Comparison \- Hacker News, consulté le décembre 15, 2025, [https://news.ycombinator.com/item?id=28995268](https://news.ycombinator.com/item?id=28995268)  
27. RxDB – The Ultimate Offline Database with Sync and Encryption, consulté le décembre 15, 2025, [https://rxdb.info/articles/offline-database.html](https://rxdb.info/articles/offline-database.html)  
28. RxDB 13.0.0 \- A New Era of Replication | RxDB \- JavaScript Database, consulté le décembre 15, 2025, [https://rxdb.info/releases/13.0.0.html](https://rxdb.info/releases/13.0.0.html)  
29. vite-plugin-mkcert \- NPM, consulté le décembre 15, 2025, [https://www.npmjs.com/package/vite-plugin-mkcert](https://www.npmjs.com/package/vite-plugin-mkcert)  
30. Self signed SSL certificates on iOS \- Jozef Cipa, consulté le décembre 15, 2025, [https://jozefcipa.com/blog/self-signed-ssl-certificates-on-ios/](https://jozefcipa.com/blog/self-signed-ssl-certificates-on-ios/)  
31. Installation \- Guide | ElectricSQL, consulté le décembre 15, 2025, [https://electric-sql.com/docs/guides/installation](https://electric-sql.com/docs/guides/installation)  
32. Can I install Docker on arm8 based Synology Nas \- Stack Overflow, consulté le décembre 15, 2025, [https://stackoverflow.com/questions/52520008/can-i-install-docker-on-arm8-based-synology-nas](https://stackoverflow.com/questions/52520008/can-i-install-docker-on-arm8-based-synology-nas)