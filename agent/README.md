# 📘 O-GMIT Orchestrator - Agent (Client)
**Version :** v8.5.2 Stable (Smart Ingest & Surgical Repair)
**Architecture :** Hybride (Local LAN / Distant VPN)

O-GMIT est une solution d'ingest vidéo sécurisée. L'Agent (ce programme) tourne sur le Mac, détecte les cartes mémoires, génère une empreinte numérique unique, et demande instructions au Serveur avant de lancer toute copie.

---

## ⚙️ 1. Pré-requis (Avant l'installation)

### A. Environnement Mac
* **macOS 12+** (Monterey ou plus récent conseillé).
* **Connexion Internet** (Pour l'installation et le mode distant).

### B. Outils Système (Critique)
L'agent a besoin d'une version récente de `rsync` pour les fonctions de réparation chirurgicale.
Ouvrez le **Terminal** et lancez :
```bash
brew install rsync
````

*(Si vous n'avez pas Homebrew, installez-le via https://brew.sh/)*.

### C. Accès Réseau (Tailscale)

Pour fonctionner à distance (hors du studio), vous devez être connecté au VPN privé :

1.  Installez **Tailscale** (Mac App Store).
2.  Connectez-vous avec le compte fourni.
3.  Vérifiez que le statut est **"Connected"**.

-----

## 🚀 2. Installation & Configuration

### Étape 1 : Montage du Disque (Indispensable)

L'agent a besoin d'accéder physiquement au stockage du NAS via le Finder (SMB).

1.  Dans le Finder, faites **Cmd + K** ("Se connecter au serveur").
2.  Entrez l'adresse du NAS :
      * **Au Studio (Local) :** `smb://192.168.1.200` (Adaptez l'IP locale si besoin)
      * **À Distance (VPN) :** `smb://100.64.0.1`
3.  Connectez-vous avec l'utilisateur : `ogmit_agent`.
4.  Montez le volume : **`O-GMIT_Data`**.
5.  *Vérifiez que l'icône du disque est bien présente sur votre Bureau.*

### Étape 2 : Installation de l'Agent

1.  Ouvrez le Terminal.
2.  Glissez-déposez le dossier `O-GMIT_Agent` dans le terminal :
    ```bash
    cd /chemin/vers/le/dossier/O-GMIT_Agent
    ```
3.  Lancez le script d'installation (mise à jour des dépendances v8) :
    ```bash
    sh install.sh
    ```

### Étape 3 : Configuration (Assistant)

Lancez l'assistant pour connecter l'Agent au Cerveau (Serveur) :

```bash
python3 setup_wizard.py
```

*L'assistant créera le fichier `.env` nécessaire au démarrage.*

-----

## ▶️ 3. Utilisation Quotidienne

1.  **Vérifiez** que le volume `O-GMIT_Data` est monté.
2.  **Lancez l'Agent** :
    ```bash
    ./start_agent.sh
    ```
3.  Rendez-vous sur l'interface web : `https://ingest.example.com`

### Workflow Intelligent v8 ("Smart Ingest")

L'Agent ne copie plus aveuglément. Il analyse d'abord la carte (Signature Rapide).

  * **Cas A : Nouvelle Carte**

      * L'Agent détecte que cette carte n'a jamais été copiée.
      * Il lance la copie automatiquement.
      * **Succès :** La barre devient Verte (✅) et la carte s'éjecte automatiquement.

  * **Cas B : Doublon Détecté (Carte déjà vue)**

      * L'Agent se met en **PAUSE** et attend votre décision.
      * L'interface affiche une alerte **⚠️ DOUBLON DÉTECTÉ**.
      * Vous avez 3 choix :
        1.  🔴 **Annuler :** Éjecte la carte. Ne touche à rien. (Statut Bleu `⏏️`).
        2.  🟠 **Nouvelle Copie :** Force une copie complète dans un nouveau dossier incrémenté (`_02`, `_03`...). Sécurité maximale.
        3.  🟢 **Réparer :** (Pour les crashs précédents) Reprend la copie vers le **même dossier**. Analyse le contenu et ne télécharge que les fichiers manquants ou corrompus ("Surgical Repair").

-----

## 🚦 Comprendre les Couleurs (Statuts)

| Couleur | Statut | Signification |
| :--- | :--- | :--- |
| **Vert** ✅ | **VERIFIED\_OK** | **Succès Total.** Les données sont sur le NAS et intègres à 100%. |
| **Bleu** ℹ️ | **EJECTED / CANCELLED** | **Opération annulée.** Aucune donnée n'a été validée, mais c'est une action volontaire. |
| **Rouge** ❌ | **FAILED / CORRUPTED** | **Erreur Critique.** Disque arraché, réseau coupé ou corruption de fichier. Action requise. |
| **Jaune** ⚠️ | **DUPLICATE\_DETECTED** | **En Attente.** L'agent attend que vous cliquiez sur un bouton. |

-----

## 🛠 Dépannage (FAQ)

| Problème | Cause Probable | Solution |
| :--- | :--- | :--- |
| **L'Agent reste bloqué sur "Doublon détecté"** | Attente décision. | Allez sur l'Interface Web et cliquez sur un bouton (Annuler/Copier/Réparer). |
| **L'Agent n'apparaît pas dans l'interface** | Mauvaise URL ou Timeout. | L'agent v8 est plus réactif. Vérifiez que `./start_agent.sh` tourne bien. |
| **Erreur "Permission Denied" au démarrage** | Droits d'exécution manquants. | Tapez : `chmod +x start_agent.sh` |
| **La copie ne démarre pas (Erreur mkdir)** | Le volume NAS n'est pas monté. | Vérifiez que `O-GMIT_Data` est visible sur le bureau. |
| **La carte ne s'éjecte pas à la fin** | Copie échouée ou stoppée. | L'éjection auto ne se fait QUE si le statut est **VERIFIED\_OK**. Sinon, éjectez manuellement. |
| **Erreur "Device not configured"** | Carte arrachée. | La carte a été retirée pendant la copie. Réinsérez-la et choisissez **"Réparer"**. |
| **La réparation semble ne rien faire** | Fichiers déjà bons. | Si `rsync` voit que les fichiers sont déjà présents et valides, il ne fait rien. C'est normal \! |

-----

## 🔒 Note Technique (Architecture v8.5.2)

  * **Structure Dossiers :** `/nas/PROJET/RUSHES/DATE/CADREUR/CARTE`.
  * **Signature Rapide :** L'agent identifie les cartes par une empreinte unique (Taille + Hash partiel).
  * **Mémoire Serveur :** Le serveur retient l'historique de toutes les copies pour détecter les doublons.
  * **Surgical Repair :** Mode utilisant `rsync --checksum --inplace --no-whole-file` pour réparer les gros fichiers corrompus sans re-transfert complet.

<!-- end list -->
