# Spécification Architecture Multi-Workers Proxy

**Version:** 1.1.0
**Date:** 2025-12-31
**Auteur:** Claude + Rémi Chapeaublanc
**Statut:** Production

---

## Table des Matières

1. [Vue d'Ensemble](#1-vue-densemble)
2. [Principes Fondamentaux](#2-principes-fondamentaux)
3. [Architecture Technique](#3-architecture-technique)
4. [Gestion des Priorités](#4-gestion-des-priorités)
5. [Cycle de Vie d'un Worker](#5-cycle-de-vie-dun-worker)
6. [Cycle de Vie d'une Tâche](#6-cycle-de-vie-dune-tâche)
7. [Interface Utilisateur](#7-interface-utilisateur)
8. [API Endpoints](#8-api-endpoints)
9. [Base de Données](#9-base-de-données)
10. [Scénarios d'Usage](#10-scénarios-dusage)
11. [Gestion des Erreurs](#11-gestion-des-erreurs)
12. [Évolutions Futures](#12-évolutions-futures)

---

## 1. Vue d'Ensemble

### 1.1 Objectif

Optimiser la génération des proxies vidéo en permettant le traitement parallèle de plusieurs tâches tout en conservant :
- Une isolation complète entre les tâches
- Un contrôle granulaire de la charge système
- Une gestion claire des priorités
- Une interface utilisateur intuitive

### 1.2 Principe Central

```
╔══════════════════════════════════════════════════════════════════════════════╗
║                           RÈGLE FONDAMENTALE                                  ║
║                                                                               ║
║                         1 WORKER = 1 TÂCHE                                    ║
║                                                                               ║
║   • Un worker ne traite qu'UNE SEULE tâche à la fois                         ║
║   • Tous les fichiers de cette tâche sont traités par CE worker              ║
║   • Quand la tâche est terminée, le worker prend la suivante (par priorité)  ║
║   • Les fichiers d'une tâche ne sont JAMAIS répartis entre workers           ║
╚══════════════════════════════════════════════════════════════════════════════╝
```

### 1.3 Configuration par Défaut

| Paramètre | Valeur | Description |
|-----------|--------|-------------|
| Nombre de workers | 3 | Workers disponibles (prep-worker-1, 2, 3) |
| Workers actifs par défaut | 1 | Un seul worker actif au démarrage |
| Parallélisme interne | 1 | Un fichier à la fois par worker (v1.0) |
| Niveaux de priorité | 4 | P0 (urgent) à P3 (basse) |

---

## 2. Principes Fondamentaux

### 2.1 Isolation des Tâches

Chaque tâche est complètement isolée :

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              ISOLATION                                       │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   Worker 1                 Worker 2                 Worker 3                 │
│   ┌─────────────┐         ┌─────────────┐         ┌─────────────┐          │
│   │  TÂCHE A    │         │  TÂCHE B    │         │  TÂCHE C    │          │
│   │  ─────────  │         │  ─────────  │         │  ─────────  │          │
│   │  fichier_1  │         │  fichier_1  │         │  fichier_1  │          │
│   │  fichier_2  │         │  fichier_2  │         │  fichier_2  │          │
│   │  fichier_3  │         │  fichier_3  │         │  ...        │          │
│   │  ...        │         │  ...        │         │             │          │
│   └─────────────┘         └─────────────┘         └─────────────┘          │
│                                                                              │
│   ✓ Si Worker 2 crash → Seule TÂCHE B est impactée                          │
│   ✓ Si TÂCHE A en pause → Workers 2 et 3 continuent                         │
│   ✓ Si TÂCHE B en erreur → Worker 2 passe à la tâche suivante               │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 2.2 Contrôle Utilisateur

L'utilisateur contrôle :
1. **Combien de workers sont actifs** (1, 2 ou 3)
2. **La priorité de chaque tâche** (P0, P1, P2, P3)
3. **Pause/Reprise individuelle** de chaque tâche (via son worker)
4. **Pause globale** de tous les workers

### 2.3 Allocation Automatique

Les workers prennent automatiquement les tâches par priorité :

```
                        QUEUE DES TÂCHES (triée par priorité)
                        ┌─────────────────────────────────────┐
                        │ P0: URGENT_DELIVERY     ← Worker 1  │
                        │ P0: CLIENT_REVIEW       ← Worker 2  │
                        │ P1: SHOOT_PRINCIPAL     ← Worker 3  │
                        │ P1: INTERVIEW_CEO       (en attente)│
                        │ P2: B-ROLL_DRONE        (en attente)│
                        │ P3: ARCHIVES_2024       (en attente)│
                        └─────────────────────────────────────┘

Quand Worker 1 termine "URGENT_DELIVERY" :
  → Il prend automatiquement "INTERVIEW_CEO" (prochaine P1 disponible)
```

---

## 3. Architecture Technique

### 3.1 Composants Docker

```yaml
# docker-compose.yml - Section Workers

services:
  # ═══════════════════════════════════════════════════════════════════════════
  # API CENTRALE
  # ═══════════════════════════════════════════════════════════════════════════
  prep-api:
    container_name: ogmit-prep-api
    build: ./api
    ports:
      - "9002:9002"
    volumes:
      - ${NAS_DATA}:/app/mnt_data
      - ${CONFIG_DIR}:/app/config
      - ./api/data:/app/data
    environment:
      - LOG_LEVEL=INFO
    restart: unless-stopped

  # ═══════════════════════════════════════════════════════════════════════════
  # WORKER 1 - Toujours démarré, activé par défaut
  # ═══════════════════════════════════════════════════════════════════════════
  prep-worker-1:
    container_name: ogmit-prep-worker-1
    build: ./worker
    volumes:
      - ${NAS_DATA}:/app/mnt_data
      - ${CONFIG_DIR}:/app/config
    environment:
      - WORKER_ID=1
      - PREP_API_URL=http://ogmit-prep-api:9002
      - POLL_INTERVAL=5
      - LOG_LEVEL=INFO
      # ┌─────────────────────────────────────────────────────────────────────┐
      # │ ÉVOLUTION FUTURE : Parallélisation interne des fichiers             │
      # │ - MAX_PARALLEL_FILES=2  # Traiter 2 fichiers simultanément          │
      # │ - Désactivé en v1.0, à implémenter si les tests confirment          │
      # │   un gain de performance sans saturation CPU                        │
      # └─────────────────────────────────────────────────────────────────────┘
    depends_on:
      - prep-api
    restart: unless-stopped

  # ═══════════════════════════════════════════════════════════════════════════
  # WORKER 2 - Démarré mais désactivé par défaut (activable via dashboard)
  # ═══════════════════════════════════════════════════════════════════════════
  prep-worker-2:
    container_name: ogmit-prep-worker-2
    build: ./worker
    volumes:
      - ${NAS_DATA}:/app/mnt_data
      - ${CONFIG_DIR}:/app/config
    environment:
      - WORKER_ID=2
      - PREP_API_URL=http://ogmit-prep-api:9002
      - POLL_INTERVAL=5
      - LOG_LEVEL=INFO
    depends_on:
      - prep-api
    restart: unless-stopped

  # ═══════════════════════════════════════════════════════════════════════════
  # WORKER 3 - Démarré mais désactivé par défaut (activable via dashboard)
  # ═══════════════════════════════════════════════════════════════════════════
  prep-worker-3:
    container_name: ogmit-prep-worker-3
    build: ./worker
    volumes:
      - ${NAS_DATA}:/app/mnt_data
      - ${CONFIG_DIR}:/app/config
    environment:
      - WORKER_ID=3
      - PREP_API_URL=http://ogmit-prep-api:9002
      - POLL_INTERVAL=5
      - LOG_LEVEL=INFO
    depends_on:
      - prep-api
    restart: unless-stopped
```

### 3.2 Schéma de Communication

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           FLUX DE COMMUNICATION                                  │
└─────────────────────────────────────────────────────────────────────────────────┘

                              ┌──────────────────┐
                              │    DASHBOARD     │
                              │   (React SPA)    │
                              └────────┬─────────┘
                                       │ HTTP
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────────┐
│                                  prep-api                                         │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │                        ÉTAT CENTRALISÉ                                      │  │
│  │                                                                             │  │
│  │  workers_config = {                                                         │  │
│  │      1: { enabled: True,  paused: False },                                  │  │
│  │      2: { enabled: False, paused: False },                                  │  │
│  │      3: { enabled: False, paused: False },                                  │  │
│  │  }                                                                          │  │
│  │                                                                             │  │
│  │  global_pause = False                                                       │  │
│  │                                                                             │  │
│  │  tasks = [                                                                  │  │
│  │      { id: "xxx", priority: 0, assigned_worker: 1, status: "PROXYING" },    │  │
│  │      { id: "yyy", priority: 1, assigned_worker: None, status: "QUEUED" },   │  │
│  │      ...                                                                    │  │
│  │  ]                                                                          │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────────┘
         │                           │                           │
         │ Heartbeat                 │ Heartbeat                 │ Heartbeat
         │ + claim_task              │ + claim_task              │ + claim_task
         ▼                           ▼                           ▼
┌─────────────────┐       ┌─────────────────┐       ┌─────────────────┐
│  prep-worker-1  │       │  prep-worker-2  │       │  prep-worker-3  │
│  (container)    │       │  (container)    │       │  (container)    │
│                 │       │                 │       │                 │
│  WORKER_ID=1    │       │  WORKER_ID=2    │       │  WORKER_ID=3    │
└─────────────────┘       └─────────────────┘       └─────────────────┘
```

### 3.3 États des Workers

```
                    ┌─────────────────────────────────────────────┐
                    │           ÉTATS D'UN WORKER                  │
                    └─────────────────────────────────────────────┘

┌─────────────┐     Utilisateur      ┌─────────────┐
│  DISABLED   │ ◄──── désactive ────►│   ENABLED   │
│  (inactif)  │      active          │  (standby)  │
└─────────────┘                      └──────┬──────┘
                                            │
                                            │ Tâche disponible
                                            │ (claim_task)
                                            ▼
                                     ┌─────────────┐
                           ┌────────►│   WORKING   │◄────────┐
                           │         │  (actif)    │         │
                           │         └──────┬──────┘         │
                           │                │                │
                    Utilisateur        Utilisateur      Tâche terminée
                    resume             pause            ou erreur
                           │                │                │
                           │                ▼                │
                           │         ┌─────────────┐         │
                           └─────────│   PAUSED    │─────────┘
                                     │  (en pause) │
                                     └─────────────┘


TRANSITIONS POSSIBLES :
───────────────────────
• DISABLED → ENABLED   : Utilisateur active le worker
• ENABLED → DISABLED   : Utilisateur désactive le worker
• ENABLED → WORKING    : Worker prend une tâche (automatique)
• WORKING → PAUSED     : Utilisateur met en pause
• PAUSED → WORKING     : Utilisateur reprend
• WORKING → ENABLED    : Tâche terminée, worker attend la suivante
• WORKING → ENABLED    : Tâche en erreur, worker passe à la suivante
• PAUSED → ENABLED     : Tâche annulée pendant la pause
```

---

## 4. Gestion des Priorités

### 4.1 Niveaux de Priorité

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                         NIVEAUX DE PRIORITÉ                                      │
├──────┬──────────────────┬────────────────────────────────────────────────────────┤
│ Code │ Nom              │ Usage Typique                                          │
├──────┼──────────────────┼────────────────────────────────────────────────────────┤
│  P0  │ URGENT           │ Livraison client aujourd'hui, visionnage immédiat      │
│      │ (rouge)          │ → Traité en PREMIER, interrompt les autres si besoin   │
├──────┼──────────────────┼────────────────────────────────────────────────────────┤
│  P1  │ HAUTE            │ Rushes principaux, scènes importantes                  │
│      │ (orange)         │ → Traité dès qu'un worker est libre                    │
├──────┼──────────────────┼────────────────────────────────────────────────────────┤
│  P2  │ NORMALE          │ B-roll, plans secondaires                              │
│      │ (jaune/défaut)   │ → Priorité par défaut pour nouvelles tâches            │
├──────┼──────────────────┼────────────────────────────────────────────────────────┤
│  P3  │ BASSE            │ Archives, éléments non urgents                         │
│      │ (gris)           │ → Traité quand il n'y a rien d'autre                   │
└──────┴──────────────────┴────────────────────────────────────────────────────────┘
```

### 4.2 Algorithme d'Attribution des Tâches

Quand un worker cherche une tâche :

```python
def get_next_task_for_worker(worker_id: int) -> Optional[Task]:
    """
    Algorithme d'attribution de tâche à un worker.

    RÈGLES (dans l'ordre) :
    1. Prendre la tâche avec la priorité la plus haute (P0 > P1 > P2 > P3)
    2. À priorité égale, prendre la plus ancienne (FIFO)
    3. Ignorer les tâches déjà assignées à un autre worker
    4. Ignorer les tâches en pause ou en erreur

    Returns:
        Task ou None si aucune tâche disponible
    """

    # Requête SQL ordonnée par priorité puis par date de création
    query = """
        SELECT * FROM tasks
        WHERE status = 'QUEUED'                    -- Prêtes à être traitées
          AND assigned_worker_id IS NULL           -- Non assignées
          AND proxy_status = 'PENDING'             -- Proxies à générer
        ORDER BY
            priority ASC,                          -- P0 (0) avant P1 (1), etc.
            created_at ASC                         -- FIFO à priorité égale
        LIMIT 1
    """

    task = execute_query(query)

    if task:
        # Assigner atomiquement au worker
        assign_task_to_worker(task.id, worker_id)

    return task
```

### 4.3 Exemple de Scénario d'Attribution

```
SITUATION INITIALE :
────────────────────
Queue des tâches :
  • [P0] URGENT_DELIVERY     (créé 10:00) - Non assignée
  • [P0] CLIENT_REVIEW       (créé 10:15) - Non assignée
  • [P1] SHOOT_PRINCIPAL     (créé 09:00) - Non assignée
  • [P1] INTERVIEW_CEO       (créé 09:30) - Non assignée
  • [P2] B-ROLL_DRONE        (créé 08:00) - Non assignée

Workers actifs : 3


ÉTAPE 1 - Worker 1 demande une tâche :
──────────────────────────────────────
  → Prend [P0] URGENT_DELIVERY (priorité 0, la plus ancienne P0)

  Queue restante :
    • [P0] CLIENT_REVIEW       ← prochaine P0
    • [P1] SHOOT_PRINCIPAL
    • [P1] INTERVIEW_CEO
    • [P2] B-ROLL_DRONE


ÉTAPE 2 - Worker 2 demande une tâche :
──────────────────────────────────────
  → Prend [P0] CLIENT_REVIEW (dernière P0 disponible)

  Queue restante :
    • [P1] SHOOT_PRINCIPAL     ← prochaine (P1 la plus ancienne)
    • [P1] INTERVIEW_CEO
    • [P2] B-ROLL_DRONE


ÉTAPE 3 - Worker 3 demande une tâche :
──────────────────────────────────────
  → Prend [P1] SHOOT_PRINCIPAL (P1 la plus ancienne)

  Queue restante :
    • [P1] INTERVIEW_CEO       ← prochaine
    • [P2] B-ROLL_DRONE


ÉTAPE 4 - Worker 1 termine URGENT_DELIVERY :
────────────────────────────────────────────
  → Prend [P1] INTERVIEW_CEO (prochaine disponible)

  Queue restante :
    • [P2] B-ROLL_DRONE        ← prochaine


ÉTAT FINAL :
────────────
Worker 1 : [P1] INTERVIEW_CEO   (anciennement URGENT_DELIVERY)
Worker 2 : [P0] CLIENT_REVIEW   (toujours en cours)
Worker 3 : [P1] SHOOT_PRINCIPAL (toujours en cours)

En attente : [P2] B-ROLL_DRONE
```

### 4.4 Changement de Priorité en Cours de Route

L'utilisateur peut modifier la priorité d'une tâche **en attente** :

```
AVANT :
  Queue : [P2] B-ROLL_DRONE (en attente)

UTILISATEUR : Change B-ROLL_DRONE de P2 → P0

APRÈS :
  Queue : [P0] B-ROLL_DRONE (en attente, sera prise en priorité)
```

**Règle importante** : Si une tâche est déjà **en cours** (assignée à un worker), le changement de priorité n'a **pas d'effet immédiat**. Le worker continue jusqu'à la fin. La nouvelle priorité sera prise en compte si la tâche est remise en queue (erreur, pause, etc.).

---

## 5. Cycle de Vie d'un Worker

### 5.1 Diagramme d'États Complet

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                      CYCLE DE VIE D'UN WORKER                                    │
└─────────────────────────────────────────────────────────────────────────────────┘

                                 ┌──────────────┐
                                 │   DÉMARRAGE  │
                                 │  (container) │
                                 └──────┬───────┘
                                        │
                                        ▼
                                 ┌──────────────┐
                                 │ Connexion    │
                                 │ à l'API      │
                                 └──────┬───────┘
                                        │
                                        ▼
                                 ┌──────────────┐
                        ┌───────►│   STANDBY    │◄───────┐
                        │        │ (en attente) │        │
                        │        └──────┬───────┘        │
                        │               │                │
                        │     ┌─────────┴─────────┐      │
                        │     │                   │      │
                        │     ▼                   ▼      │
                        │  Worker             Tâche      │
                        │  désactivé?         dispo?     │
                        │     │                   │      │
                        │     │ Oui               │ Oui  │
                        │     ▼                   ▼      │
                        │  ┌────────┐      ┌──────────┐  │
                        │  │ SLEEP  │      │  CLAIM   │  │
                        │  │ 10s    │      │  TASK    │  │
                        │  └───┬────┘      └────┬─────┘  │
                        │      │                │        │
                        │      └────────────────┼────────┘
                        │                       │
                        │                       ▼
                        │              ┌──────────────┐
                        │              │   WORKING    │
                        │              │  (encodage)  │
                        │              └──────┬───────┘
                        │                     │
                        │     ┌───────────────┼───────────────┐
                        │     │               │               │
                        │     ▼               ▼               ▼
                        │  Pause?         Fichier         Tous les
                        │  demandée       terminé         fichiers OK
                        │     │               │               │
                        │     ▼               ▼               ▼
                        │  ┌────────┐   ┌──────────┐   ┌──────────┐
                        │  │ PAUSED │   │ Prochain │   │  TASK    │
                        │  │        │   │ fichier  │   │ COMPLETE │
                        │  └───┬────┘   └────┬─────┘   └────┬─────┘
                        │      │             │              │
                        │      │             └──────────────┤
                        │      │                            │
                        │      │ Resume                     │
                        │      └────────────────────────────┘
                        │                                   │
                        └───────────────────────────────────┘
```

### 5.2 Pseudo-Code de la Boucle Worker

```python
def worker_main_loop():
    """
    Boucle principale d'un worker.
    Chaque worker exécute cette boucle indépendamment.
    """

    worker_id = int(os.environ["WORKER_ID"])  # 1, 2 ou 3
    api = PrepAPIClient(os.environ["PREP_API_URL"])

    logger.info(f"Worker {worker_id} démarré")

    # Attendre que l'API soit prête
    wait_for_api(api)

    # Charger la configuration FFmpeg
    ffmpeg_config = api.get_ffmpeg_profile()

    current_task = None

    # ═══════════════════════════════════════════════════════════════════════════
    # BOUCLE PRINCIPALE
    # ═══════════════════════════════════════════════════════════════════════════
    while True:
        try:
            # ───────────────────────────────────────────────────────────────────
            # 1. HEARTBEAT - Signaler que le worker est vivant
            # ───────────────────────────────────────────────────────────────────
            heartbeat_response = api.worker_heartbeat(
                worker_id=worker_id,
                current_task_id=current_task.id if current_task else None,
                current_file=get_current_file_name() if current_task else None
            )

            # ───────────────────────────────────────────────────────────────────
            # 2. VÉRIFIER SI LE WORKER EST ACTIVÉ
            # ───────────────────────────────────────────────────────────────────
            if not heartbeat_response.get("worker_enabled"):
                logger.debug(f"Worker {worker_id} désactivé, standby...")
                current_task = None
                time.sleep(10)  # Attente longue si désactivé
                continue

            # ───────────────────────────────────────────────────────────────────
            # 3. VÉRIFIER PAUSE GLOBALE OU INDIVIDUELLE
            # ───────────────────────────────────────────────────────────────────
            if heartbeat_response.get("global_pause"):
                logger.info(f"Worker {worker_id}: pause globale active")
                time.sleep(5)
                continue

            if heartbeat_response.get("worker_paused"):
                logger.info(f"Worker {worker_id}: en pause")
                time.sleep(5)
                continue

            # ───────────────────────────────────────────────────────────────────
            # 4. SI PAS DE TÂCHE EN COURS → EN DEMANDER UNE
            # ───────────────────────────────────────────────────────────────────
            if current_task is None:
                current_task = api.claim_next_task(worker_id)

                if current_task:
                    logger.info(
                        f"Worker {worker_id} prend tâche: {current_task['name']} "
                        f"(priorité P{current_task['priority']}, "
                        f"{current_task['files_count']} fichiers)"
                    )
                else:
                    logger.debug(f"Worker {worker_id}: aucune tâche disponible")
                    time.sleep(POLL_INTERVAL)
                    continue

            # ───────────────────────────────────────────────────────────────────
            # 5. TRAITER LA TÂCHE (fichier par fichier)
            # ───────────────────────────────────────────────────────────────────
            task_result = process_task(api, current_task, ffmpeg_config)

            # ───────────────────────────────────────────────────────────────────
            # 6. GÉRER LE RÉSULTAT
            # ───────────────────────────────────────────────────────────────────
            if task_result == "COMPLETED":
                logger.info(f"Worker {worker_id}: tâche {current_task['name']} terminée")
                current_task = None  # Prêt pour une nouvelle tâche

            elif task_result == "PAUSED":
                logger.info(f"Worker {worker_id}: tâche {current_task['name']} en pause")
                # current_task reste assignée, on attend la reprise

            elif task_result == "ERROR":
                logger.error(f"Worker {worker_id}: tâche {current_task['name']} en erreur")
                current_task = None  # Passer à la tâche suivante

            elif task_result == "KILLED":
                logger.warning(f"Worker {worker_id}: tâche {current_task['name']} annulée")
                current_task = None

            # Petite pause entre les cycles
            time.sleep(1)

        except KeyboardInterrupt:
            logger.info(f"Worker {worker_id}: arrêt demandé (SIGINT)")
            break

        except Exception as e:
            logger.error(f"Worker {worker_id}: erreur inattendue: {e}")
            time.sleep(10)


def process_task(api, task, ffmpeg_config) -> str:
    """
    Traite tous les fichiers d'une tâche.

    Returns:
        "COMPLETED" - Tous les fichiers traités avec succès
        "PAUSED"    - Tâche mise en pause par l'utilisateur
        "ERROR"     - Erreur fatale sur la tâche
        "KILLED"    - Tâche annulée par l'utilisateur
    """

    task_id = task["id"]

    while True:
        # Vérifier les commandes (pause, kill)
        command = api.get_task_command(task_id)

        if command == "PAUSE":
            api.update_task_status(task_id, "PAUSED")
            return "PAUSED"

        if command == "KILL":
            api.update_task_status(task_id, "CANCELLED")
            return "KILLED"

        # Récupérer le prochain fichier de cette tâche
        next_file = api.get_next_file_for_task(task_id)

        if next_file is None:
            # Plus de fichiers → tâche terminée
            api.update_task_status(task_id, "COMPLETED")
            return "COMPLETED"

        # Générer le proxy pour ce fichier
        success = generate_proxy(next_file, ffmpeg_config, api, task_id)

        if not success:
            # Erreur sur un fichier - continuer avec les autres
            # (l'erreur est enregistrée sur le rush, pas la tâche)
            pass

        # ┌─────────────────────────────────────────────────────────────────────┐
        # │ ÉVOLUTION FUTURE : Parallélisation interne                          │
        # │                                                                     │
        # │ Au lieu de traiter UN fichier à la fois, on pourrait utiliser       │
        # │ ThreadPoolExecutor avec MAX_PARALLEL_FILES workers internes :       │
        # │                                                                     │
        # │   with ThreadPoolExecutor(max_workers=MAX_PARALLEL_FILES) as exec:  │
        # │       active_futures = {}                                           │
        # │       while True:                                                   │
        # │           # Remplir les slots                                       │
        # │           while len(active_futures) < MAX_PARALLEL_FILES:           │
        # │               next_file = api.get_next_file_for_task(task_id)       │
        # │               if not next_file: break                               │
        # │               future = exec.submit(generate_proxy, next_file, ...)  │
        # │               active_futures[future] = next_file                    │
        # │           # Attendre qu'un termine                                  │
        # │           done, _ = wait(active_futures, return_when=FIRST_DONE)    │
        # │           for f in done:                                            │
        # │               active_futures.pop(f)                                 │
        # │           if not active_futures and not next_file:                  │
        # │               break  # Tout terminé                                 │
        # │                                                                     │
        # │ Cette optimisation permettrait de mieux utiliser le CPU si un       │
        # │ fichier ne sature pas à lui seul les ressources.                    │
        # └─────────────────────────────────────────────────────────────────────┘

    return "COMPLETED"
```

---

## 6. Cycle de Vie d'une Tâche

### 6.1 États d'une Tâche

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                         ÉTATS D'UNE TÂCHE                                        │
└─────────────────────────────────────────────────────────────────────────────────┘

    ┌────────────┐
    │  CREATED   │  Tâche créée, en attente de scan
    └─────┬──────┘
          │ Scan lancé
          ▼
    ┌────────────┐
    │  SCANNING  │  Analyse des fichiers en cours
    └─────┬──────┘
          │ Scan terminé
          ▼
    ┌────────────┐
    │  SCANNED   │  Fichiers analysés, en attente de proxy
    └─────┬──────┘
          │ Utilisateur clique "Générer Proxies"
          │ (ou automatique selon le mode)
          ▼
    ┌────────────┐
    │   QUEUED   │  Dans la queue, attend un worker disponible
    └─────┬──────┘
          │ Worker prend la tâche
          ▼
    ┌────────────┐
    │  PROXYING  │◄─────┐  En cours de génération des proxies
    └─────┬──────┘      │
          │             │
    ┌─────┴─────┐       │
    │           │       │
    ▼           ▼       │
┌────────┐ ┌────────┐   │
│ PAUSED │ │COMPLETED│   │
│        │ │        │   │
└───┬────┘ └────────┘   │
    │                   │
    │ Resume            │
    └───────────────────┘


AUTRES ÉTATS POSSIBLES :
────────────────────────
• ERROR     : Erreur fatale (ex: dossier source inaccessible)
• CANCELLED : Annulée par l'utilisateur
• ARCHIVED  : Archivée (masquée mais conservée)
```

### 6.2 Relation Tâche-Worker

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                      RELATION TÂCHE ↔ WORKER                                     │
└─────────────────────────────────────────────────────────────────────────────────┘

RÈGLES :
────────
1. Une tâche peut être assignée à UN SEUL worker (ou aucun)
2. Un worker peut traiter UNE SEULE tâche (ou aucune)
3. L'assignation est EXCLUSIVE et ATOMIQUE


Table tasks :
┌──────────────┬──────────┬────────────────────┬──────────────┐
│     id       │ priority │ assigned_worker_id │    status    │
├──────────────┼──────────┼────────────────────┼──────────────┤
│ task_001     │    0     │        1           │  PROXYING    │ ← Worker 1 traite
│ task_002     │    0     │        2           │  PROXYING    │ ← Worker 2 traite
│ task_003     │    1     │       NULL         │   QUEUED     │ ← En attente
│ task_004     │    1     │        3           │   PAUSED     │ ← Worker 3 en pause
│ task_005     │    2     │       NULL         │   QUEUED     │ ← En attente
└──────────────┴──────────┴────────────────────┴──────────────┘


ASSIGNATION ATOMIQUE (évite les race conditions) :
──────────────────────────────────────────────────
-- Worker 2 demande une tâche
UPDATE tasks
SET assigned_worker_id = 2,
    status = 'PROXYING'
WHERE id = (
    SELECT id FROM tasks
    WHERE status = 'QUEUED'
      AND assigned_worker_id IS NULL
    ORDER BY priority ASC, created_at ASC
    LIMIT 1
)
RETURNING *;
```

---

## 7. Interface Utilisateur

### 7.1 Panneau de Contrôle des Workers

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                        CONTRÔLE DES WORKERS                                      │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  Parallélisation :  [● 1 worker] [○ 2 workers] [○ 3 workers]                    │
│                                                                                  │
│  ┌─── Worker 1 ──────────────────────────────────────────────────────────────┐  │
│  │                                                                           │  │
│  │  État : [●] ACTIF                          [⏸ Pause] [⏹ Stop]            │  │
│  │                                                                           │  │
│  │  Tâche : SHOOT_2025-12-10 (P1)                                           │  │
│  │  Progression : [████████████░░░░░░░░] 62% (28/45 fichiers)               │  │
│  │  Fichier : C0028.MP4 → C0028_Proxy.mov                                   │  │
│  │  Vitesse : 2.1x temps réel                                               │  │
│  │                                                                           │  │
│  └───────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│  ┌─── Worker 2 ──────────────────────────────────────────────────────────────┐  │
│  │                                                                           │  │
│  │  État : [●] ACTIF                          [⏸ Pause] [⏹ Stop]            │  │
│  │                                                                           │  │
│  │  Tâche : INTERVIEW_CEO (P0)                                              │  │
│  │  Progression : [██████░░░░░░░░░░░░░░] 31% (4/13 fichiers)                │  │
│  │  Fichier : INT_004.MOV → INT_004_Proxy.mov                               │  │
│  │  Vitesse : 1.8x temps réel                                               │  │
│  │                                                                           │  │
│  └───────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│  ┌─── Worker 3 ──────────────────────────────────────────────────────────────┐  │
│  │                                                                           │  │
│  │  État : [○] INACTIF                        [Activer]                      │  │
│  │                                                                           │  │
│  │  Prochaine tâche si activé :                                             │  │
│  │  → B-ROLL_DRONE (P2) - 8 fichiers                                        │  │
│  │                                                                           │  │
│  └───────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│  ─────────────────────────────────────────────────────────────────────────────  │
│                                                                                  │
│  [⏸ Pause Globale]      CPU : 67%      Queue : 3 tâches en attente            │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 7.2 Sélecteur de Priorité par Tâche

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           LISTE DES TÂCHES                                       │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐   │
│  │  SHOOT_2025-12-10                                                        │   │
│  │  45 fichiers • 128 GB • Sony FX3                                         │   │
│  │                                                                          │   │
│  │  Priorité : [P0 ▼]  État : En cours (Worker 1)                          │   │
│  │             ┌──────────┐                                                 │   │
│  │             │ P0 URGENT│ ← Rouge                                        │   │
│  │             │ P1 HAUTE │ ← Orange                                       │   │
│  │             │ P2 NORMAL│ ← Jaune (défaut)                               │   │
│  │             │ P3 BASSE │ ← Gris                                         │   │
│  │             └──────────┘                                                 │   │
│  │                                                                          │   │
│  │  [▶ Voir fichiers] [⏸ Pause] [🗑 Archiver]                              │   │
│  └──────────────────────────────────────────────────────────────────────────┘   │
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐   │
│  │  INTERVIEW_CEO                                                           │   │
│  │  13 fichiers • 45 GB • Canon C70                                         │   │
│  │                                                                          │   │
│  │  Priorité : [P0 ▼]  État : En cours (Worker 2)                          │   │
│  │                                                                          │   │
│  │  [▶ Voir fichiers] [⏸ Pause] [🗑 Archiver]                              │   │
│  └──────────────────────────────────────────────────────────────────────────┘   │
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐   │
│  │  B-ROLL_DRONE                                                 EN ATTENTE │   │
│  │  8 fichiers • 12 GB • DJI Mini 4 Pro                                     │   │
│  │                                                                          │   │
│  │  Priorité : [P2 ▼]  État : En attente (position 1)                      │   │
│  │                      ↑                                                   │   │
│  │                      Sera la prochaine tâche prise                       │   │
│  │                                                                          │   │
│  │  [▶ Voir fichiers] [⏸ Pause] [🗑 Archiver]                              │   │
│  └──────────────────────────────────────────────────────────────────────────┘   │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 7.3 Changement Dynamique du Nombre de Workers

**Scénario** : L'utilisateur a 3 workers actifs et veut passer à 2.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                     RÉDUCTION DU NOMBRE DE WORKERS                               │
└─────────────────────────────────────────────────────────────────────────────────┘

AVANT :
───────
  Parallélisation : [○ 1] [○ 2] [● 3]

  Worker 1 : SHOOT_2025-12-10 (en cours)
  Worker 2 : INTERVIEW_CEO (en cours)
  Worker 3 : B-ROLL_DRONE (en cours)


UTILISATEUR CLIQUE SUR "2 workers"
──────────────────────────────────

  Parallélisation : [○ 1] [● 2] [○ 3]
                                  ↑
                                  Worker 3 sera désactivé


COMPORTEMENT :
──────────────
  • Worker 3 TERMINE son fichier en cours
  • Worker 3 NE PREND PAS de nouveau fichier
  • Quand Worker 3 a fini son fichier :
    → La tâche B-ROLL_DRONE est REMISE EN QUEUE
    → Worker 3 passe en mode STANDBY (désactivé)
  • Workers 1 et 2 continuent normalement


APRÈS (quand Worker 3 termine son fichier) :
────────────────────────────────────────────
  Worker 1 : SHOOT_2025-12-10 (en cours)
  Worker 2 : INTERVIEW_CEO (en cours)
  Worker 3 : (désactivé - standby)

  Queue : B-ROLL_DRONE (sera reprise par Worker 1 ou 2 quand il se libère)
```

### 7.4 Bouton Pause Globale

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                          PAUSE GLOBALE                                           │
└─────────────────────────────────────────────────────────────────────────────────┘

UTILISATION :
─────────────
  • Cliquer sur [⏸ Pause Globale]
  • TOUS les workers terminent leur fichier en cours
  • AUCUN nouveau fichier n'est pris
  • Le système est en "veille active"


AFFICHAGE EN PAUSE GLOBALE :
────────────────────────────

  ┌─────────────────────────────────────────────────────────────────────┐
  │                                                                      │
  │  ⚠️  PAUSE GLOBALE ACTIVE                                           │
  │                                                                      │
  │  Tous les workers sont en pause.                                    │
  │  Les tâches en cours ont été suspendues.                            │
  │                                                                      │
  │  [▶ Reprendre Tout]                                                 │
  │                                                                      │
  └─────────────────────────────────────────────────────────────────────┘

  Worker 1 : SHOOT_2025-12-10     [PAUSED] - fichier 28/45
  Worker 2 : INTERVIEW_CEO        [PAUSED] - fichier 4/13
  Worker 3 : (inactif)


REPRISE :
─────────
  • Cliquer sur [▶ Reprendre Tout]
  • Tous les workers actifs reprennent là où ils en étaient
```

---

## 8. API Endpoints

### 8.1 Endpoints Workers

```yaml
# =============================================================================
# WORKERS MANAGEMENT
# =============================================================================

# Récupérer l'état de tous les workers
GET /api/v2/workers
Response:
  {
    "workers": [
      {
        "id": 1,
        "enabled": true,
        "status": "WORKING",  # DISABLED, STANDBY, WORKING, PAUSED
        "current_task": {
          "id": "uuid-xxx",
          "name": "SHOOT_2025-12-10",
          "priority": 1,
          "files_total": 45,
          "files_completed": 28,
          "files_processing": 1,
          "current_file": "C0028.MP4"
        },
        "last_heartbeat": "2025-12-12T14:30:00Z",
        "encoding_speed": 2.1
      },
      {
        "id": 2,
        "enabled": true,
        "status": "WORKING",
        "current_task": { ... },
        "last_heartbeat": "2025-12-12T14:30:01Z",
        "encoding_speed": 1.8
      },
      {
        "id": 3,
        "enabled": false,
        "status": "DISABLED",
        "current_task": null,
        "last_heartbeat": "2025-12-12T14:25:00Z",
        "encoding_speed": null
      }
    ],
    "global_pause": false,
    "active_count": 2,
    "queue_length": 3
  }


# Définir le nombre de workers actifs
POST /api/v2/workers/active-count
Body: { "count": 2 }  # 1, 2 ou 3
Response:
  {
    "status": "updated",
    "previous_count": 3,
    "new_count": 2,
    "message": "Worker 3 sera désactivé après son fichier en cours"
  }


# Activer/Désactiver un worker spécifique
POST /api/v2/workers/{worker_id}/enable
Body: { "enabled": true }
Response:
  {
    "status": "updated",
    "worker_id": 3,
    "enabled": true
  }


# Pause/Resume un worker spécifique
POST /api/v2/workers/{worker_id}/pause
Response:
  {
    "status": "paused",
    "worker_id": 2,
    "task_paused": "INTERVIEW_CEO"
  }

POST /api/v2/workers/{worker_id}/resume
Response:
  {
    "status": "resumed",
    "worker_id": 2,
    "task_resumed": "INTERVIEW_CEO"
  }


# Pause/Resume global
POST /api/v2/workers/pause-all
Response:
  {
    "status": "paused",
    "workers_paused": [1, 2],
    "tasks_paused": ["SHOOT_2025-12-10", "INTERVIEW_CEO"]
  }

POST /api/v2/workers/resume-all
Response:
  {
    "status": "resumed",
    "workers_resumed": [1, 2]
  }


# Heartbeat d'un worker (appelé toutes les 5s par chaque worker)
POST /api/v2/workers/{worker_id}/heartbeat
Body: {
  "current_task_id": "uuid-xxx",
  "current_file": "C0028.MP4",
  "encoding_progress": {
    "percent": 45.2,
    "speed": 2.1,
    "eta_seconds": 120
  }
}
Response:
  {
    "worker_enabled": true,
    "worker_paused": false,
    "global_pause": false,
    "task_command": null  # ou "PAUSE", "RESUME", "KILL"
  }


# Worker demande la prochaine tâche
POST /api/v2/workers/{worker_id}/claim-task
Response (si tâche disponible):
  {
    "status": "assigned",
    "task": {
      "id": "uuid-yyy",
      "name": "B-ROLL_DRONE",
      "priority": 2,
      "source_path": "/nas/PROJECT/RUSHES/2025-12-10/DRONE/",
      "files_count": 8
    }
  }
Response (si aucune tâche):
  {
    "status": "no_task",
    "message": "Aucune tâche en attente"
  }
```

### 8.2 Endpoints Tâches (Priorité)

```yaml
# =============================================================================
# TASKS - GESTION PRIORITÉ
# =============================================================================

# Récupérer toutes les tâches avec leur priorité
GET /api/v2/tasks
Response:
  {
    "tasks": [
      {
        "id": "uuid-xxx",
        "name": "SHOOT_2025-12-10",
        "priority": 1,           # P1
        "status": "PROXYING",
        "assigned_worker_id": 1,
        "files_total": 45,
        "files_completed": 28,
        "created_at": "2025-12-10T09:00:00Z"
      },
      ...
    ],
    "queue_order": [  # Ordre de traitement prévu
      "uuid-yyy",     # Prochaine
      "uuid-zzz",     # Ensuite
      ...
    ]
  }


# Modifier la priorité d'une tâche
PATCH /api/v2/tasks/{task_id}/priority
Body: { "priority": 0 }  # P0, P1, P2, P3
Response:
  {
    "status": "updated",
    "task_id": "uuid-yyy",
    "old_priority": 2,
    "new_priority": 0,
    "queue_position": 1,  # Nouvelle position dans la queue
    "message": "Tâche passée en P0 URGENT"
  }


# Pause/Resume une tâche spécifique
POST /api/v2/tasks/{task_id}/pause
Response:
  {
    "status": "paused",
    "task_id": "uuid-xxx",
    "worker_id": 1,  # Worker qui la traitait (maintenant en pause)
    "message": "Tâche mise en pause"
  }

POST /api/v2/tasks/{task_id}/resume
Response:
  {
    "status": "queued",  # ou "resumed" si worker toujours assigné
    "task_id": "uuid-xxx",
    "message": "Tâche remise en queue (priorité P1)"
  }
```

---

## 9. Base de Données

### 9.1 Modifications du Schéma

```sql
-- =============================================================================
-- TABLE: workers_state
-- État persistant des workers (survit aux redémarrages API)
-- =============================================================================
CREATE TABLE IF NOT EXISTS workers_state (
    worker_id       INTEGER PRIMARY KEY,        -- 1, 2 ou 3
    enabled         BOOLEAN DEFAULT FALSE,      -- Worker activé par l'utilisateur
    paused          BOOLEAN DEFAULT FALSE,      -- En pause (individuelle)
    last_heartbeat  TIMESTAMP,                  -- Dernier signe de vie
    current_task_id TEXT REFERENCES tasks(id),  -- Tâche en cours (ou NULL)
    current_file    TEXT,                       -- Fichier en cours
    encoding_speed  REAL,                       -- Vitesse d'encodage actuelle
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Initialisation des 3 workers
INSERT OR IGNORE INTO workers_state (worker_id, enabled) VALUES (1, TRUE);
INSERT OR IGNORE INTO workers_state (worker_id, enabled) VALUES (2, FALSE);
INSERT OR IGNORE INTO workers_state (worker_id, enabled) VALUES (3, FALSE);


-- =============================================================================
-- TABLE: global_settings
-- Paramètres globaux (pause globale, etc.)
-- =============================================================================
CREATE TABLE IF NOT EXISTS global_settings (
    key     TEXT PRIMARY KEY,
    value   TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT OR IGNORE INTO global_settings (key, value) VALUES ('global_pause', 'false');
INSERT OR IGNORE INTO global_settings (key, value) VALUES ('active_workers_count', '1');


-- =============================================================================
-- MODIFICATION TABLE: tasks
-- Ajout colonne priority et assigned_worker_id
-- =============================================================================
ALTER TABLE tasks ADD COLUMN priority INTEGER DEFAULT 2;  -- P2 par défaut
ALTER TABLE tasks ADD COLUMN assigned_worker_id INTEGER;  -- NULL = non assignée

-- Index pour les requêtes de queue
CREATE INDEX IF NOT EXISTS idx_tasks_queue
ON tasks (status, priority, assigned_worker_id, created_at)
WHERE status IN ('QUEUED', 'PROXYING');
```

### 9.2 Requêtes Clés

```sql
-- =============================================================================
-- Récupérer la prochaine tâche pour un worker (atomique)
-- =============================================================================
UPDATE tasks
SET
    assigned_worker_id = :worker_id,
    status = 'PROXYING',
    proxy_started_at = CURRENT_TIMESTAMP
WHERE id = (
    SELECT id FROM tasks
    WHERE status = 'QUEUED'
      AND assigned_worker_id IS NULL
    ORDER BY priority ASC, created_at ASC
    LIMIT 1
)
RETURNING *;


-- =============================================================================
-- Libérer une tâche (quand worker désactivé)
-- =============================================================================
UPDATE tasks
SET
    assigned_worker_id = NULL,
    status = 'QUEUED'
WHERE id = :task_id
  AND assigned_worker_id = :worker_id;


-- =============================================================================
-- Récupérer le prochain fichier d'une tâche
-- =============================================================================
SELECT * FROM rushes
WHERE task_id = :task_id
  AND proxy_status = 'QUEUED'
ORDER BY created_at ASC
LIMIT 1;


-- =============================================================================
-- Vérifier si une tâche est terminée
-- =============================================================================
SELECT
    COUNT(*) as total,
    SUM(CASE WHEN proxy_status IN ('SUCCESS', 'COPIED', 'ERROR', 'SKIPPED') THEN 1 ELSE 0 END) as done
FROM rushes
WHERE task_id = :task_id;

-- Si total == done → Tâche terminée
```

---

## 10. Scénarios d'Usage

### 10.1 Scénario : Début de Journée

```
CONTEXTE :
──────────
  • 5 tâches importées hier soir
  • Utilisateur arrive le matin
  • Veut lancer les proxies


ACTIONS :
─────────
  1. Dashboard affiche :
     - Worker 1 : Actif (standby - pas de tâche en cours)
     - Worker 2 : Inactif
     - Worker 3 : Inactif
     - Queue : 5 tâches en P2

  2. Utilisateur définit les priorités :
     - "URGENT_CLIENT" → P0
     - "SHOOT_PRINCIPAL" → P1
     - Les autres restent P2

  3. Utilisateur clique "Générer Proxies" sur URGENT_CLIENT
     → Tâche passe en QUEUED
     → Worker 1 la prend automatiquement

  4. Utilisateur clique "Générer Proxies" sur les autres tâches
     → Elles passent en QUEUED
     → Triées par priorité dans la queue

  5. Utilisateur active Worker 2 :
     → Worker 2 prend SHOOT_PRINCIPAL (P1)

  6. Utilisateur peut travailler pendant que les proxies se génèrent
```

### 10.2 Scénario : Urgence en Cours de Route

```
CONTEXTE :
──────────
  • Worker 1 : SHOOT_A (P2) - 60% fait
  • Worker 2 : SHOOT_B (P2) - 30% fait
  • Worker 3 : Inactif
  • Appel client : besoin urgent de SHOOT_C


ACTIONS :
─────────
  1. Utilisateur importe SHOOT_C et lance "Générer Proxies"
     → SHOOT_C en QUEUED (P2 par défaut)

  2. Utilisateur change priorité de SHOOT_C en P0
     → SHOOT_C passe en tête de queue

  3. Utilisateur active Worker 3
     → Worker 3 prend SHOOT_C immédiatement (P0)

  4. Workers 1 et 2 continuent leurs tâches P2
     → Pas d'interruption

  5. SHOOT_C sera terminé en premier grâce à P0


ALTERNATIVE :
─────────────
  Si l'utilisateur ne veut pas activer Worker 3 :

  1. Mettre SHOOT_C en P0
  2. Dès que Worker 1 ou 2 finit sa tâche actuelle
     → Il prend SHOOT_C (P0) en priorité
```

### 10.3 Scénario : Saturation CPU

```
CONTEXTE :
──────────
  • 3 workers actifs
  • CPU à 95%
  • Système devient lent


ACTIONS :
─────────
  1. Utilisateur voit le CPU élevé dans le dashboard

  2. Utilisateur passe de 3 à 2 workers :
     [○ 1] [● 2] [○ 3]

  3. Worker 3 :
     → Termine son fichier en cours
     → Ne prend pas de nouveau fichier
     → Sa tâche est REMISE EN QUEUE
     → Passe en mode standby

  4. CPU redescend à ~70%

  5. La tâche de Worker 3 sera reprise par Worker 1 ou 2
     quand ils termineront leurs tâches actuelles
```

---

## 11. Gestion des Erreurs

### 11.1 Erreur sur un Fichier

```
COMPORTEMENT :
──────────────
  • Le fichier en erreur est marqué proxy_status = 'ERROR'
  • Le worker CONTINUE avec le fichier suivant
  • La tâche n'est PAS mise en erreur
  • À la fin, la tâche est "COMPLETED_WITH_ERRORS"


AFFICHAGE DASHBOARD :
─────────────────────
  SHOOT_2025-12-10 : TERMINÉE (43/45 fichiers OK, 2 erreurs)

  [Voir les erreurs]
    • C0012.MP4 : FFmpeg error - codec non supporté
    • C0038.MP4 : Fichier source introuvable
```

### 11.2 Crash d'un Worker

```
DÉTECTION :
───────────
  • Worker n'envoie plus de heartbeat depuis 60 secondes
  • API marque le worker comme "DISCONNECTED"


COMPORTEMENT :
──────────────
  • La tâche du worker crashé est REMISE EN QUEUE
  • Un autre worker (si disponible) la reprend
  • Le fichier en cours est marqué "INTERRUPTED" (sera retraité)


AFFICHAGE DASHBOARD :
─────────────────────
  ⚠️ Worker 2 : Déconnecté depuis 60s

  Tâche "INTERVIEW_CEO" remise en queue (sera reprise)

  [Forcer redémarrage container]
```

### 11.3 Erreur Fatale sur une Tâche

```
CAS D'ERREUR FATALE :
─────────────────────
  • Dossier source supprimé ou inaccessible
  • Espace disque insuffisant pour les proxies
  • Corruption de la base de données


COMPORTEMENT :
──────────────
  • La tâche est marquée "ERROR"
  • Le worker est libéré
  • Le worker prend la tâche suivante dans la queue
  • L'utilisateur est notifié


AFFICHAGE DASHBOARD :
─────────────────────
  ❌ SHOOT_2025-12-10 : ERREUR

  Cause : Dossier source inaccessible
  /nas/PROJECT/RUSHES/2025-12-10/ : Permission denied

  [Réessayer] [Archiver]
```

### 11.4 Mecanismes de Robustesse (v1.1.0)

```
VALIDATION VARIABLES ENVIRONNEMENT :
────────────────────────────────────
  • _safe_int() : Parse POLL_INTERVAL, MAX_CONCURRENT, WORKER_ID avec fallback
  • Si valeur invalide → utilise valeur par défaut + log warning
  • Empêche crash au démarrage si config Docker incorrecte


FERMETURE PROPRE DES PIPES :
────────────────────────────
  • En cas d'exception FFmpeg, fermeture explicite de stderr
  • Évite les processus zombies et threads bloqués
  • Libération correcte des ressources


RETRY FFPROBE :
───────────────
  • _run_ffprobe_with_retry() : 2 tentatives, timeout doublé au retry
  • Gros fichiers (25+ GB) sous charge NAS peuvent timeout au 1er essai
  • Timeout initial : 120s, retry : 240s


VALIDATION LOG_LEVEL :
──────────────────────
  • Whitelist : DEBUG, INFO, WARNING, ERROR, CRITICAL
  • Fallback sur INFO si valeur invalide
```

---

## 12. Évolutions Futures

### 12.1 Parallélisation Interne des Fichiers

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    ÉVOLUTION V1.1 : Parallélisation Interne                      │
└─────────────────────────────────────────────────────────────────────────────────┘

CONCEPT :
─────────
  Actuellement : 1 worker = 1 fichier à la fois
  Évolution    : 1 worker = 2 fichiers simultanés (configurable)


MOTIVATION :
────────────
  • Si FFmpeg n'utilise pas 100% d'un core (cas fréquent avec HEVC)
  • On peut gagner en throughput avec 2 FFmpeg en parallèle
  • À valider par des tests sur le hardware cible


IMPLÉMENTATION :
────────────────
  # Variable d'environnement
  MAX_PARALLEL_FILES=2

  # Dans worker.py
  with ThreadPoolExecutor(max_workers=MAX_PARALLEL_FILES) as executor:
      # ... (voir pseudo-code dans section 5.2)


INTERFACE :
───────────
  Parallélisme par worker : [1 fichier ▼] [2 fichiers ▼]


À TESTER :
──────────
  • Impact CPU avec 1, 2, 3 fichiers parallèles
  • Impact sur la vitesse globale
  • Stabilité mémoire
```

### 12.2 Auto-Scaling Basé CPU

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    ÉVOLUTION V1.2 : Auto-Scaling CPU                             │
└─────────────────────────────────────────────────────────────────────────────────┘

CONCEPT :
─────────
  Le système ajuste automatiquement le nombre de workers actifs
  en fonction de la charge CPU.


RÈGLES POSSIBLES :
──────────────────
  CPU < 50%  → Activer Worker 3 (si désactivé)
  CPU > 85%  → Désactiver Worker 3 (si actif)
  CPU > 95%  → Désactiver Worker 2 (si actif)


INTERFACE :
───────────
  Mode : [○ Manuel] [● Auto]

  Si Auto :
    Cible CPU : [70% ───●─── 90%]
    Workers min : 1    Workers max : 3


NOTE :
──────
  Nécessite un monitoring CPU côté API ou un service dédié.
```

### 12.3 Worker sur Machine Distante

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    ÉVOLUTION V2.0 : Workers Distribués                           │
└─────────────────────────────────────────────────────────────────────────────────┘

CONCEPT :
─────────
  Déporter les workers sur d'autres machines (ex: Orico CF56 Pro)
  pour bénéficier du QSV Intel.


ARCHITECTURE :
──────────────
  NAS Synology (API + Dashboard)
         │
         └─── Réseau local
                    │
         ┌─────────┴──────────┐
         │                    │
   Worker 1-2 (NAS)    Worker 3-4 (Orico CF56)
   CPU software        Intel QSV hardware


PRÉREQUIS :
───────────
  • Montage NFS/SMB du stockage sur la machine distante
  • Réseau rapide (10Gbps recommandé)
  • Configuration Docker sur la machine distante
```

---

## Annexe : Checklist d'Implémentation

```
Phase 1 : Backend API
─────────────────────
[ ] Créer table workers_state
[ ] Créer table global_settings
[ ] Ajouter colonnes priority et assigned_worker_id à tasks
[ ] Endpoint GET /api/v2/workers
[ ] Endpoint POST /api/v2/workers/active-count
[ ] Endpoint POST /api/v2/workers/{id}/enable
[ ] Endpoint POST /api/v2/workers/{id}/pause
[ ] Endpoint POST /api/v2/workers/{id}/resume
[ ] Endpoint POST /api/v2/workers/pause-all
[ ] Endpoint POST /api/v2/workers/resume-all
[ ] Endpoint POST /api/v2/workers/{id}/heartbeat
[ ] Endpoint POST /api/v2/workers/{id}/claim-task
[ ] Endpoint PATCH /api/v2/tasks/{id}/priority

Phase 2 : Worker Refactoring
────────────────────────────
[ ] Nouvelle boucle principale (claim-task pattern)
[ ] Gestion du WORKER_ID
[ ] Heartbeat avec état complet
[ ] Réponse aux commandes (pause/resume/kill)
[ ] Libération propre de la tâche si désactivé

Phase 3 : Docker Compose
────────────────────────
[ ] Définir prep-worker-1, 2, 3
[ ] Variables d'environnement WORKER_ID
[ ] Healthchecks
[ ] Logs séparés par worker

Phase 4 : Dashboard
───────────────────
[ ] Composant WorkersPanel
[ ] Sélecteur nombre de workers actifs
[ ] Affichage état de chaque worker
[ ] Boutons pause/resume par worker
[ ] Bouton pause globale
[ ] Sélecteur priorité par tâche
[ ] Indicateur CPU (si disponible)

Phase 5 : Tests
───────────────
[ ] Test unitaire claim-task atomique
[ ] Test intégration multi-workers
[ ] Test changement priorité
[ ] Test réduction nombre workers
[ ] Test crash worker
[ ] Test pause globale
```

---

**Document en production.**

*Dernière mise à jour : 2025-12-31*
