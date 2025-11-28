# 🧠 O-GMIT Orchestrator - Serveur (Cerveau)
**Version :** v10.16 (PWA améliorée + Smart Ingest)
**Architecture :** Docker (FastAPI + Streamlit + PWA) sur Synology DSM

Le Serveur est le cœur du système O-GMIT. Il est hébergé sur le NAS Synology et remplit quatre fonctions critiques :
1.  **API (Port 9000) :** Reçoit les statuts des agents et gère la mémoire des doublons.
2.  **UI Dashboard (Port 8501) :** Interface Web de pilotage pour le Data Manager (Validation humaine).
3.  **PWA (Port 8080) :** Agent Web pour upload depuis n'importe quel navigateur (v10.16).
4.  **Vérificateur :** Analyse l'intégrité des fichiers reçus (xxHash) directement sur les disques du NAS.

---

## 🏛️ 1. Philosophie & Sécurité

O-GMIT a été conçu pour remplacer les copies manuelles hasardeuses par un processus industriel basé sur 4 piliers :
* **Standardisation :** Force le rangement (`PROJET/RUSHES/DATE/CADREUR/CARTE`).
* **Sécurité :** Vérification par empreinte numérique (xxHash) et non simple taille.
* **Accessibilité :** Fonctionne en local (10GbE) comme à distance (4G via VPN).
* **Intelligence (v8) :** Mémorise toutes les copies passées pour détecter les doublons et permettre une "Réparation Chirurgicale" en cas de crash.

---

## ⚙️ 2. Pré-requis Infrastructure

### A. Matériel & OS
* **NAS Synology** compatible Docker (Série "+" conseillée, ex: DS1621+).
* **DSM 7.x** installé.
* **Accès SSH** activé (pour le déploiement et la maintenance).

### B. Logiciels Synology
Installez ces paquets via le "Centre de Paquets" :
* **Container Manager** (anciennement Docker).
* **Tailscale** (Indispensable pour que les agents distants voient le serveur).

---

## 🚀 3. Installation Pas à Pas

### Étape 1 : Structure des Fichiers
Créez un dossier racine sur le NAS (ex: `/volume1/O-GMIT_Server`) et déposez-y l'arborescence complète fournie :

```text
/volume1/O-GMIT_Server/
├── docker-compose.yml    # Orchestration des conteneurs
├── .env                  # Configuration des ports
├── api/                  # Code source du Cerveau (FastAPI)
│   ├── Dockerfile
│   ├── requirements.txt
│   └── src/              # (Contient main.py et state.py)
├── ui/                   # Code source du Visage (Streamlit)
│   ├── Dockerfile
│   ├── requirements.txt
│   └── src/              # (Contient main.py)
├── config/               # Fichiers de configuration (settings.yaml)
└── data/                 # Base de données JSON (Ne pas supprimer en prod !)
````

### Étape 2 : Configuration (`.env`)

Assurez-vous que le fichier `.env` est présent à la racine :

```bash
LOG_LEVEL=INFO
# Port de l'Interface Web (Pour les humains)
UI_PORT=8501
# Port de l'API (Pour les robots/agents)
API_PORT=9000
```

### Étape 3 : Configuration Docker (`docker-compose.yml`)

**⚠️ Point Critique :** Le serveur doit pouvoir lire les fichiers vidéos pour les vérifier.
Vérifiez que le mapping des volumes correspond à votre architecture NAS :

```yaml
    volumes:
      # Mapping du dossier partagé "O-GMIT_Data" vers le dossier interne "/app/mnt_data"
      # Le flag ":ro" (Read-Only) protège vos rushes d'une suppression accidentelle par le serveur.
      - /volume1/O-GMIT_Data:/app/mnt_data:ro
```

-----

## ▶️ 4. Démarrage & Maintenance

Toutes les commandes se lancent depuis le dossier racine en SSH (`cd /volume1/O-GMIT_Server`).

### Démarrage Initial (ou après mise à jour code)

Cette commande reconstruit les images et lance les services en arrière-plan.

```bash
sudo docker-compose up -d --build
```

### Redémarrage Rapide

Si vous changez juste une configuration ou si l'API semble figée :

```bash
sudo docker-compose restart
```

### Voir les Logs (Diagnostic)

Pour voir ce qui se passe en temps réel (connexions agents, erreurs) :

```bash
# Pour l'API (Le Cerveau)
sudo docker-compose logs -f api

# Pour l'Interface (Le Visage)
sudo docker-compose logs -f ui
```

-----

## 🔍 5. Utilisation de l'Interface (Dashboard)

Accédez à l'interface via `http://<IP_NAS>:8501` (ou via l'IP Tailscale).

### Comprendre les Statuts (Code Couleur v8)

Depuis la v8, les couleurs ont une signification sémantique stricte :

  * **🟢 VERIFIED\_OK (Vert) :** **Succès Total.** La copie est finie, le serveur a relu les fichiers, l'intégrité est 100% validée. Les données sont sûres.
  * **🔵 EJECTED / CANCELLED (Bleu) :** **Info Neutre.** L'opération a été annulée par l'utilisateur ou la carte a été éjectée. Ce n'est pas une erreur technique, mais une action volontaire. (Pas de barre de progression trompeuse).
  * **🔴 FAILED / CORRUPTED (Rouge) :** **Erreur Critique.** Câble arraché, disque plein ou corruption de fichier. Il faut relancer l'opération (Option "Réparer").
  * **🟡 DUPLICATE\_DETECTED (Jaune) :** **Action Requise.** L'Agent est en pause. Il a détecté une carte déjà connue. Il attend que vous cliquiez sur un bouton :
      * *Annuler :* Éjecte la carte.
      * *Nouvelle Copie :* Force un dossier incrémenté (`_02`).
      * *Réparer :* Reprend la copie là où elle s'était arrêtée (Idéal après un crash).

-----

## 🛠 6. FAQ & Dépannage

| Problème | Cause Probable | Solution |
| :--- | :--- | :--- |
| **Interface affiche "API hors ligne"** | Le conteneur API est arrêté. | Lancez `sudo docker ps` pour vérifier. Si besoin : `sudo docker-compose restart api`. |
| **Erreur rouge "Device not configured"** | La carte a été débranchée brutalement. | Réinsérez la carte. L'interface proposera "Réparer". Cliquez dessus pour finir la copie proprement. |
| **Le serveur ne détecte pas les fichiers** | Mauvais mapping Docker. | Vérifiez que le volume `/volume1/O-GMIT_Data` est bien monté dans `docker-compose.yml`. |
| **Comment effacer l'historique ?** | Reset Usine nécessaire. | Arrêtez le serveur (`down`), supprimez `data/tasks.json`, et relancez (`up -d`). |
| **L'interface affiche des doublons/fantômes** | Cache navigateur ou version v7. | Rafraîchissez la page (F5). La v8.5 possède un système anti-fantôme robuste. |

-----

## 🔒 7. Note Technique (Architecture v10.16)

  * **Base de Données :** Fichier plat `data/tasks.json` chargé en RAM pour la performance.
  * **Détection Doublons :** Indexation mémoire au démarrage (Signature = Taille + Hash Partiel).
  * **Sécurité :** L'API n'a **aucun droit d'écriture** sur les rushes (Montage Read-Only). Elle ne peut pas effacer vos fichiers par erreur. Seul l'Agent (Mac) écrit.
  * **Réseau :** L'API écoute sur le port 9000. Assurez-vous que le Pare-feu du Synology autorise ce port pour le sous-réseau Tailscale (`100.x.x.x`).

<!-- end list -->



## 🔒 Sécurité & Sauvegarde

  * **Base de données :** Tout l'historique est dans `data/tasks.json`. Sauvegardez ce fichier régulièrement.
  * **Accès :** L'application n'a **aucune authentification intégrée**.
      * Ne l'exposez JAMAIS directement sur Internet (Port Forwarding).
      * Utilisez toujours le VPN **Tailscale** ou le réseau local pour y accéder.

<!-- end list -->
