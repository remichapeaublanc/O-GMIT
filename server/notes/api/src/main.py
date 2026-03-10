"""
O-GMIT Brique 3 - Notes API
============================
Backend pour la PWA Offline-First de notes terrain.

Port: 9003
Version: 1.0.0

Fonctionnalités:
- CRUD notes avec champs enrichis (étoiles, tags, GPS, etc.)
- Synchronisation avec confirmation et archivage
- Auto-matching notes → tâches B1 (niveau fichier et carte)
- Lecture des tâches B1 pour le dashboard
- Authentification par token (partagée avec B1/B2)
"""

import os
import logging
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any
from contextlib import contextmanager

from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from auth import verify_token, require_admin, reload_tokens

# =============================================================================
# Configuration du logging
# =============================================================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def makedirs_open(path: str, mode: int = 0o777) -> None:
    """Crée un dossier avec permissions ouvertes (777)."""
    if os.path.exists(path):
        try:
            os.chmod(path, mode)
        except Exception:
            pass
        return
    parts_to_create = []
    current = path
    while current and not os.path.exists(current):
        parts_to_create.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    for dir_path in reversed(parts_to_create):
        try:
            os.mkdir(dir_path)
            os.chmod(dir_path, mode)
        except FileExistsError:
            try:
                os.chmod(dir_path, mode)
            except Exception:
                pass


# =============================================================================
# Application FastAPI
# =============================================================================
app = FastAPI(
    title="O-GMIT Brique 3 - Notes",
    description="API pour la PWA Offline-First de notes terrain",
    version="1.0.0"
)

# =============================================================================
# CORS - Centralisé depuis network.yaml (v13.0)
# =============================================================================
import yaml

def _load_network_yaml() -> dict:
    """Charge network.yaml depuis /app/config/."""
    paths = [
        "/app/config/network.yaml",
        os.environ.get("CONFIG_DIR", "/app/config") + "/network.yaml",
    ]
    for path in paths:
        if path and os.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    return yaml.safe_load(f) or {}
            except Exception as e:
                logger.warning(f"Erreur lecture {path}: {e}")
    return {}

def get_cors_origins() -> list:
    """
    Construit la liste des origines CORS depuis network.yaml.
    Inclut toutes les interfaces Unraid + localhost + Docker.
    v13.0: Support multi-interface Unraid
    """
    if os.environ.get("CORS_ALLOW_ALL", "").lower() == "true":
        return ["*"]

    network = _load_network_yaml()
    origins = []

    # Ports B3 Notes
    ports = network.get("ports", {}).get("notes", {})
    pwa_port = ports.get("pwa", 8030)
    dash_port = ports.get("dash", 8503)

    # Développement local
    origins.extend([
        f"http://localhost:{pwa_port}",
        f"http://localhost:{dash_port}",
        f"http://127.0.0.1:{pwa_port}",
        f"http://127.0.0.1:{dash_port}",
    ])

    # Toutes les interfaces Unraid (post-production: Ethernet uniquement)
    all_interfaces = network.get("network", {}).get("all_interfaces", ["192.168.1.100"])
    for ip in all_interfaces:
        origins.append(f"http://{ip}:{pwa_port}")
        origins.append(f"http://{ip}:{dash_port}")

    # Docker interne
    origins.extend([
        "http://ogmit-notes-pwa",
        "http://ogmit-notes-pwa:80",
        "http://ogmit-notes-dash",
        "http://ogmit-notes-dash:80",
    ])

    # URLs publiques si configurées
    public_urls = network.get("public_urls", {}).get("notes", {})
    if public_urls.get("pwa"):
        origins.append(public_urls["pwa"])
    if public_urls.get("dash"):
        origins.append(public_urls["dash"])

    logger.info(f"CORS chargés: {len(origins)} origines")
    return origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Token", "Authorization"],
)

# =============================================================================
# Configuration
# =============================================================================
DATA_DIR = os.getenv("DATA_DIR", "/app/data")
NAS_ROOT = os.getenv("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")
DB_PATH = os.path.join(DATA_DIR, "notes_b3.db")
TASKS_JSON_PATH = os.path.join(DATA_DIR, "tasks.json")

# Tags prédéfinis pour l'UI
LOCATION_TAGS = ["désert", "mer", "route", "montagne", "ville", "bivouac", "dunes", "piste", "plage", "forêt"]
TIME_OF_DAY = ["matin", "midi", "après-midi", "soir", "nuit", "lever-soleil", "coucher-soleil"]

# =============================================================================
# Modèles Pydantic
# =============================================================================

class NoteCreate(BaseModel):
    """Modèle pour créer/modifier une note"""
    id: str = Field(..., description="UUID généré côté client")
    content: str = Field(..., description="Contenu texte de la note")
    operator: str = Field(..., description="Nom du cadreur principal")
    camera: Optional[str] = Field(None, description="Caméra utilisée")
    day: Optional[str] = Field(None, description="Date de tournage YYYY-MM-DD")

    # Nouveaux champs
    rating: int = Field(0, ge=0, le=5, description="Notation 0-5 étoiles")
    time: Optional[str] = Field(None, description="Heure du rush HH:MM")
    time_of_day: Optional[str] = Field(None, description="Moment: matin, midi, soir...")
    other_operators: Optional[List[str]] = Field(None, description="Autres cadreurs présents")
    competitors: Optional[List[str]] = Field(None, description="Numéros de pilotes/concurrents")
    location_tags: Optional[List[str]] = Field(None, description="Tags de lieu: désert, mer, route...")
    custom_tags: Optional[List[str]] = Field(None, description="Tags personnalisés")

    # GPS
    latitude: Optional[float] = Field(None, description="Latitude GPS")
    longitude: Optional[float] = Field(None, description="Longitude GPS")
    gps_accuracy: Optional[float] = Field(None, description="Précision GPS en mètres")

    # Métadonnées
    scene: Optional[str] = Field(None, description="Numéro de scène")
    shot: Optional[str] = Field(None, description="Numéro de plan")

    # Versioning
    version: int = Field(1, description="Version pour gestion conflits")
    created_at: str = Field(..., description="Date création ISO 8601")
    updated_at: str = Field(..., description="Date modification ISO 8601")


class NoteUpdate(BaseModel):
    """Modèle pour mise à jour partielle d'une note (tous champs optionnels)"""
    content: Optional[str] = Field(None, description="Contenu texte de la note")
    operator: Optional[str] = Field(None, description="Nom du cadreur principal")
    camera: Optional[str] = Field(None, description="Caméra utilisée")
    day: Optional[str] = Field(None, description="Date de tournage YYYY-MM-DD")
    rating: Optional[int] = Field(None, ge=0, le=5, description="Notation 0-5 étoiles")
    time: Optional[str] = Field(None, description="Heure du rush HH:MM")
    time_of_day: Optional[str] = Field(None, description="Moment: matin, midi, soir...")
    other_operators: Optional[List[str]] = Field(None, description="Autres cadreurs présents")
    competitors: Optional[List[str]] = Field(None, description="Numéros de pilotes/concurrents")
    location_tags: Optional[List[str]] = Field(None, description="Tags de lieu: désert, mer, route...")
    custom_tags: Optional[List[str]] = Field(None, description="Tags personnalisés")
    latitude: Optional[float] = Field(None, description="Latitude GPS")
    longitude: Optional[float] = Field(None, description="Longitude GPS")
    gps_accuracy: Optional[float] = Field(None, description="Précision GPS en mètres")
    scene: Optional[str] = Field(None, description="Numéro de scène")
    shot: Optional[str] = Field(None, description="Numéro de plan")


class NoteResponse(BaseModel):
    """Modèle de réponse pour une note"""
    id: str
    content: str
    operator: str
    camera: Optional[str]
    day: Optional[str]
    rating: int
    time: Optional[str]
    time_of_day: Optional[str]
    other_operators: List[str]
    competitors: List[str]
    location_tags: List[str]
    custom_tags: List[str]
    latitude: Optional[float]
    longitude: Optional[float]
    gps_accuracy: Optional[float]
    scene: Optional[str]
    shot: Optional[str]
    version: int
    created_at: str
    updated_at: str
    synced_at: Optional[str]
    archived: bool
    match_level: Optional[str]
    match_confidence: Optional[str]
    linked_tasks: List[str]
    linked_files: List[str]


class SyncRequest(BaseModel):
    """Requête de synchronisation"""
    device_id: str
    operator: str
    notes: List[NoteCreate]
    last_sync: Optional[str] = None


class SyncResponse(BaseModel):
    """Réponse de synchronisation"""
    success: bool
    synced_count: int
    synced_ids: List[str]
    conflicts: List[Dict[str, Any]]
    server_time: str
    message: str


class ArchiveRequest(BaseModel):
    """Requête d'archivage après confirmation"""
    note_ids: List[str]


class LinkRequest(BaseModel):
    """Requête de liaison manuelle"""
    task_id: Optional[str] = None
    file_path: Optional[str] = None
    link_type: str = Field("TASK", description="TASK ou FILE")


# =============================================================================
# Base de données
# =============================================================================

@contextmanager
def get_db():
    """Context manager pour les connexions DB"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db():
    """Initialise la base de données SQLite"""
    makedirs_open(DATA_DIR)

    with get_db() as conn:
        cursor = conn.cursor()

        # Table des notes
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                operator TEXT NOT NULL,
                camera TEXT,
                day TEXT,

                -- Nouveaux champs
                rating INTEGER DEFAULT 0,
                time TEXT,
                time_of_day TEXT,
                other_operators TEXT,
                competitors TEXT,
                location_tags TEXT,
                custom_tags TEXT,

                -- GPS
                latitude REAL,
                longitude REAL,
                gps_accuracy REAL,

                -- Métadonnées
                scene TEXT,
                shot TEXT,

                -- Timestamps
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                synced_at TEXT,

                -- Versioning
                version INTEGER DEFAULT 1,
                device_id TEXT,

                -- Archivage
                archived INTEGER DEFAULT 0,
                archived_at TEXT,

                -- Matching
                match_level TEXT,
                match_confidence TEXT,
                matched_at TEXT,
                matched_by TEXT,

                -- Soft delete
                deleted INTEGER DEFAULT 0,
                deleted_at TEXT,
                deleted_by TEXT
            )
        """)

        # Table des liens notes → tâches
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notes_task_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                note_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                link_type TEXT DEFAULT 'TASK',
                confidence TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                created_by TEXT,
                FOREIGN KEY (note_id) REFERENCES notes(id),
                UNIQUE(note_id, task_id)
            )
        """)

        # Table des liens notes → fichiers
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notes_file_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                note_id TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_name TEXT,
                match_method TEXT,
                confidence TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                created_by TEXT,
                FOREIGN KEY (note_id) REFERENCES notes(id)
            )
        """)

        # Table des devices
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS devices (
                device_id TEXT PRIMARY KEY,
                operator TEXT,
                device_name TEXT,
                user_agent TEXT,
                last_sync TEXT,
                first_seen TEXT,
                sync_count INTEGER DEFAULT 0
            )
        """)

        # Table sync_log
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sync_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT,
                operator TEXT,
                sync_type TEXT,
                notes_count INTEGER DEFAULT 0,
                conflicts INTEGER DEFAULT 0,
                duration_ms INTEGER,
                status TEXT,
                error_message TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Index
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_notes_operator ON notes(operator)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_notes_day ON notes(day)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_notes_archived ON notes(archived)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_notes_match_level ON notes(match_level)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_notes_updated ON notes(updated_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_task_links_note ON notes_task_links(note_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_task_links_task ON notes_task_links(task_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_file_links_note ON notes_file_links(note_id)")

        # Migration: ajouter colonne competitors si elle n'existe pas
        try:
            cursor.execute("SELECT competitors FROM notes LIMIT 1")
        except sqlite3.OperationalError:
            logger.info("Migration: ajout de la colonne 'competitors'")
            cursor.execute("ALTER TABLE notes ADD COLUMN competitors TEXT")

        # Migration: ajouter colonne time si elle n'existe pas
        try:
            cursor.execute("SELECT time FROM notes LIMIT 1")
        except sqlite3.OperationalError:
            logger.info("Migration: ajout de la colonne 'time'")
            cursor.execute("ALTER TABLE notes ADD COLUMN time TEXT")

        conn.commit()

    logger.info(f"Base de données initialisée: {DB_PATH}")


def row_to_note(row: sqlite3.Row, linked_tasks: List[str] = None, linked_files: List[str] = None) -> Dict:
    """Convertit une row SQLite en dict note"""
    return {
        "id": row["id"],
        "content": row["content"],
        "operator": row["operator"],
        "camera": row["camera"],
        "day": row["day"],
        "rating": row["rating"] or 0,
        "time": row["time"],
        "time_of_day": row["time_of_day"],
        "other_operators": json.loads(row["other_operators"]) if row["other_operators"] else [],
        "competitors": json.loads(row["competitors"]) if row["competitors"] else [],
        "location_tags": json.loads(row["location_tags"]) if row["location_tags"] else [],
        "custom_tags": json.loads(row["custom_tags"]) if row["custom_tags"] else [],
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "gps_accuracy": row["gps_accuracy"],
        "scene": row["scene"],
        "shot": row["shot"],
        "version": row["version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "synced_at": row["synced_at"],
        "archived": bool(row["archived"]),
        "match_level": row["match_level"],
        "match_confidence": row["match_confidence"],
        "linked_tasks": linked_tasks or [],
        "linked_files": linked_files or [],
    }


# =============================================================================
# Tâches B1 (lecture seule)
# =============================================================================

def load_b1_tasks() -> List[Dict]:
    """Charge les tâches B1 depuis tasks.json"""
    try:
        if os.path.exists(TASKS_JSON_PATH):
            with open(TASKS_JSON_PATH, 'r') as f:
                data = json.load(f)
                return data.get("jobs", [])
    except Exception as e:
        logger.error(f"Erreur lecture tasks.json: {e}")
    return []


def get_task_by_id(task_id: str) -> Optional[Dict]:
    """Récupère une tâche B1 par son ID"""
    tasks = load_b1_tasks()
    for task in tasks:
        if task.get("id") == task_id:
            return task
    return None


# =============================================================================
# Auto-Matching
# =============================================================================

def auto_match_note(note_id: str, conn: sqlite3.Connection) -> Dict:
    """
    Auto-matching d'une note vers une tâche B1.

    Niveaux:
    - NIVEAU 1 (FILE): operator + camera + day + timestamp → fichier spécifique
    - NIVEAU 2 (TASK): operator + camera + day → tâche/carte

    Si aucun match, retourne match_level=None pour traitement manuel.
    """
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM notes WHERE id = ?", (note_id,))
    note = cursor.fetchone()

    if not note:
        return {"matched": False, "level": None, "message": "Note non trouvée"}

    operator = note["operator"]
    camera = note["camera"]
    day = note["day"]

    if not operator or not day:
        return {"matched": False, "level": None, "message": "Données insuffisantes (operator/day requis)"}

    # Charger les tâches B1
    tasks = load_b1_tasks()

    # NIVEAU 2: Match sur tâche (operator + camera + day)
    matching_tasks = []
    for task in tasks:
        task_operator = task.get("cadreur", "").upper()
        task_camera = task.get("camera", "")
        task_day = task.get("shoot_date", "")

        if task_operator == operator.upper() and task_day == day:
            if camera and task_camera == camera:
                # Match exact avec caméra
                matching_tasks.append((task, "HIGH"))
            elif not camera:
                # Match sans caméra spécifiée
                matching_tasks.append((task, "MEDIUM"))

    if matching_tasks:
        # Prendre le meilleur match
        best_task, confidence = matching_tasks[0]
        task_id = best_task.get("id")

        # Enregistrer le lien
        cursor.execute("""
            INSERT OR REPLACE INTO notes_task_links (note_id, task_id, link_type, confidence, created_by)
            VALUES (?, ?, 'TASK', ?, 'auto')
        """, (note_id, task_id, confidence))

        # Mettre à jour la note
        cursor.execute("""
            UPDATE notes
            SET match_level = 'TASK', match_confidence = ?, matched_at = ?, matched_by = 'auto'
            WHERE id = ?
        """, (confidence, datetime.now().isoformat(), note_id))

        conn.commit()

        return {
            "matched": True,
            "level": "TASK",
            "confidence": confidence,
            "task_id": task_id,
            "message": f"Matched to task {task_id}"
        }

    # Aucun match automatique possible
    return {"matched": False, "level": None, "message": "Aucun match automatique trouvé - validation manuelle requise"}


# =============================================================================
# Lifecycle
# =============================================================================

@app.on_event("startup")
async def startup():
    logger.info("=" * 60)
    logger.info("O-GMIT B3 Notes API v1.0.0 - Démarrage")
    logger.info("=" * 60)
    init_db()
    logger.info(f"Configuration:")
    logger.info(f"  - DATA_DIR: {DATA_DIR}")
    logger.info(f"  - DB_PATH: {DB_PATH}")
    logger.info(f"  - TASKS_JSON: {TASKS_JSON_PATH}")
    logger.info(f"  - Location tags: {LOCATION_TAGS}")
    logger.info(f"  - Time of day: {TIME_OF_DAY}")
    logger.info("=" * 60)


# =============================================================================
# Endpoints PUBLICS
# =============================================================================

@app.get("/health")
async def health_check():
    """Health check de la Brique 3"""
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM notes WHERE deleted = 0")
            notes_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM notes WHERE archived = 0 AND deleted = 0")
            active_count = cursor.fetchone()[0]
            db_status = "ok"
    except Exception as e:
        notes_count = 0
        active_count = 0
        db_status = f"error: {e}"

    return {
        "status": "ok",
        "service": "notes-b3",
        "version": "1.0.0",
        "notes_count": notes_count,
        "active_notes": active_count,
        "database": db_status,
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/api/health")
async def api_health_check():
    """Health check de la Brique 3 (alias pour /health, cohérence avec B1/B2/B4)"""
    return await health_check()


@app.get("/api/info")
async def get_info():
    """Informations sur la Brique 3"""
    return {
        "name": "Notes B3",
        "version": "1.0.0",
        "description": "PWA Offline-First pour notes terrain des cadreurs",
        "features": [
            "Offline-First avec IndexedDB/Dexie",
            "Synchronisation manuelle avec confirmation",
            "Auto-matching vers tâches B1",
            "Notation par étoiles (0-5)",
            "Tags de lieu et moment",
            "Support GPS",
            "Dashboard admin",
        ],
        "location_tags": LOCATION_TAGS,
        "time_of_day": TIME_OF_DAY,
    }


@app.get("/api/config")
async def get_config():
    """Configuration pour la PWA (tags, opérateurs, etc.)"""
    # Charger les opérateurs depuis shared/config
    operators = []
    cameras = []

    try:
        operators_path = "/app/config/operators.json"
        if os.path.exists(operators_path):
            with open(operators_path) as f:
                data = json.load(f)
                operators = data.get("operators", [])
    except Exception as e:
        logger.error(f"Erreur lecture operators.json: {e}")

    try:
        cameras_path = "/app/config/cameras.json"
        if os.path.exists(cameras_path):
            with open(cameras_path) as f:
                data = json.load(f)
                cameras = data.get("cameras", [])
    except Exception as e:
        logger.error(f"Erreur lecture cameras.json: {e}")

    return {
        "operators": operators,
        "cameras": cameras,
        "location_tags": LOCATION_TAGS,
        "time_of_day": TIME_OF_DAY,
    }


# =============================================================================
# Authentification
# =============================================================================

@app.get("/api/auth/validate")
async def validate_token_endpoint(token_info: Dict = Depends(verify_token)):
    """Valide un token API"""
    return {
        "valid": True,
        "name": token_info.get("name"),
        "role": token_info.get("role"),
    }


# =============================================================================
# Synchronisation
# =============================================================================

@app.post("/api/sync", response_model=SyncResponse)
async def sync_notes(
    request: SyncRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    Synchronisation des notes depuis le device.

    1. Reçoit les notes du client
    2. Détecte les conflits (version serveur > client)
    3. Sauvegarde les notes sans conflit
    4. Retourne confirmation pour archivage côté client
    """
    start_time = datetime.now()

    with get_db() as conn:
        cursor = conn.cursor()

        synced_ids = []
        conflicts = []

        # Enregistrer/mettre à jour le device
        cursor.execute("""
            INSERT INTO devices (device_id, operator, last_sync, first_seen, sync_count)
            VALUES (?, ?, ?, ?, 1)
            ON CONFLICT(device_id) DO UPDATE SET
                operator = excluded.operator,
                last_sync = excluded.last_sync,
                sync_count = sync_count + 1
        """, (
            request.device_id,
            request.operator,
            datetime.now().isoformat(),
            datetime.now().isoformat()
        ))

        # Traiter chaque note
        for note in request.notes:
            # Vérifier si la note existe
            cursor.execute("SELECT version FROM notes WHERE id = ?", (note.id,))
            existing = cursor.fetchone()

            if existing and existing["version"] > note.version:
                # CONFLIT: version serveur plus récente
                cursor.execute("SELECT * FROM notes WHERE id = ?", (note.id,))
                server_note = cursor.fetchone()
                conflicts.append({
                    "note_id": note.id,
                    "client_version": note.version,
                    "server_version": existing["version"],
                    "server_content": server_note["content"] if server_note else None,
                })
                continue

            # Sauvegarder/mettre à jour la note
            cursor.execute("""
                INSERT INTO notes (
                    id, content, operator, camera, day,
                    rating, time, time_of_day, other_operators, competitors, location_tags, custom_tags,
                    latitude, longitude, gps_accuracy,
                    scene, shot,
                    created_at, updated_at, synced_at,
                    version, device_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    content = excluded.content,
                    operator = excluded.operator,
                    camera = excluded.camera,
                    day = excluded.day,
                    rating = excluded.rating,
                    time = excluded.time,
                    time_of_day = excluded.time_of_day,
                    other_operators = excluded.other_operators,
                    competitors = excluded.competitors,
                    location_tags = excluded.location_tags,
                    custom_tags = excluded.custom_tags,
                    latitude = excluded.latitude,
                    longitude = excluded.longitude,
                    gps_accuracy = excluded.gps_accuracy,
                    scene = excluded.scene,
                    shot = excluded.shot,
                    updated_at = excluded.updated_at,
                    synced_at = excluded.synced_at,
                    version = excluded.version
            """, (
                note.id,
                note.content,
                note.operator,
                note.camera,
                note.day,
                note.rating,
                note.time,
                note.time_of_day,
                json.dumps(note.other_operators) if note.other_operators else None,
                json.dumps(note.competitors) if note.competitors else None,
                json.dumps(note.location_tags) if note.location_tags else None,
                json.dumps(note.custom_tags) if note.custom_tags else None,
                note.latitude,
                note.longitude,
                note.gps_accuracy,
                note.scene,
                note.shot,
                note.created_at,
                note.updated_at,
                datetime.now().isoformat(),
                note.version + 1,
                request.device_id
            ))

            synced_ids.append(note.id)

            # Auto-matching
            match_result = auto_match_note(note.id, conn)
            if match_result["matched"]:
                logger.info(f"Note {note.id} auto-matched: {match_result}")

        # Log de sync
        duration = (datetime.now() - start_time).total_seconds() * 1000
        cursor.execute("""
            INSERT INTO sync_log (device_id, operator, sync_type, notes_count, conflicts, duration_ms, status)
            VALUES (?, ?, 'PUSH', ?, ?, ?, ?)
        """, (
            request.device_id,
            request.operator,
            len(synced_ids),
            len(conflicts),
            int(duration),
            "SUCCESS" if not conflicts else "PARTIAL"
        ))

        conn.commit()

    return SyncResponse(
        success=len(conflicts) == 0,
        synced_count=len(synced_ids),
        synced_ids=synced_ids,
        conflicts=conflicts,
        server_time=datetime.now().isoformat(),
        message=f"{len(synced_ids)} notes synchronisées" + (f", {len(conflicts)} conflits" if conflicts else "")
    )


@app.post("/api/sync/confirm-archive")
async def confirm_archive(
    request: ArchiveRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    Confirmation d'archivage après sync réussie.
    Le client appelle cet endpoint après avoir reçu la confirmation de sync.
    """
    with get_db() as conn:
        cursor = conn.cursor()

        archived_count = 0
        for note_id in request.note_ids:
            cursor.execute("""
                UPDATE notes
                SET archived = 1, archived_at = ?
                WHERE id = ? AND deleted = 0
            """, (datetime.now().isoformat(), note_id))
            archived_count += cursor.rowcount

        conn.commit()

    return {
        "success": True,
        "archived_count": archived_count,
        "message": f"{archived_count} notes archivées"
    }


# =============================================================================
# Notes CRUD
# =============================================================================

@app.get("/api/notes")
async def get_notes(
    operator: Optional[str] = None,
    day: Optional[str] = None,
    archived: Optional[bool] = None,
    matched: Optional[bool] = None,
    limit: int = Query(100, le=500),
    offset: int = 0,
    token_info: Dict = Depends(verify_token)
):
    """Liste les notes avec filtres"""
    with get_db() as conn:
        cursor = conn.cursor()

        query = "SELECT * FROM notes WHERE deleted = 0"
        params = []

        if operator:
            query += " AND operator = ?"
            params.append(operator)
        if day:
            query += " AND day = ?"
            params.append(day)
        if archived is not None:
            query += " AND archived = ?"
            params.append(1 if archived else 0)
        if matched is not None:
            if matched:
                query += " AND match_level IS NOT NULL"
            else:
                query += " AND match_level IS NULL"

        query += " ORDER BY updated_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        cursor.execute(query, params)
        rows = cursor.fetchall()

        notes = []
        for row in rows:
            # Récupérer les liens
            cursor.execute("SELECT task_id FROM notes_task_links WHERE note_id = ?", (row["id"],))
            linked_tasks = [r["task_id"] for r in cursor.fetchall()]

            cursor.execute("SELECT file_path FROM notes_file_links WHERE note_id = ?", (row["id"],))
            linked_files = [r["file_path"] for r in cursor.fetchall()]

            notes.append(row_to_note(row, linked_tasks, linked_files))

        # Compteur total
        count_query = "SELECT COUNT(*) FROM notes WHERE deleted = 0"
        count_params = []
        if operator:
            count_query += " AND operator = ?"
            count_params.append(operator)
        if day:
            count_query += " AND day = ?"
            count_params.append(day)
        if archived is not None:
            count_query += " AND archived = ?"
            count_params.append(1 if archived else 0)

        cursor.execute(count_query, count_params)
        total = cursor.fetchone()[0]

    return {
        "notes": notes,
        "count": len(notes),
        "total": total,
        "limit": limit,
        "offset": offset
    }


@app.get("/api/notes/unmatched")
async def get_unmatched_notes(
    limit: int = Query(50, le=200),
    token_info: Dict = Depends(verify_token)
):
    """Liste les notes non-rattachées (pour le dashboard)"""
    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM notes
            WHERE deleted = 0 AND match_level IS NULL
            ORDER BY updated_at DESC
            LIMIT ?
        """, (limit,))

        notes = [row_to_note(row) for row in cursor.fetchall()]

    return {"notes": notes, "count": len(notes)}


@app.get("/api/notes/{note_id}")
async def get_note(
    note_id: str,
    token_info: Dict = Depends(verify_token)
):
    """Récupère une note par son ID"""
    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM notes WHERE id = ? AND deleted = 0", (note_id,))
        row = cursor.fetchone()

        if not row:
            raise HTTPException(404, "Note non trouvée")

        # Récupérer les liens
        cursor.execute("SELECT task_id FROM notes_task_links WHERE note_id = ?", (note_id,))
        linked_tasks = [r["task_id"] for r in cursor.fetchall()]

        cursor.execute("SELECT file_path FROM notes_file_links WHERE note_id = ?", (note_id,))
        linked_files = [r["file_path"] for r in cursor.fetchall()]

    return row_to_note(row, linked_tasks, linked_files)


@app.put("/api/notes/{note_id}")
async def update_note(
    note_id: str,
    updates: NoteUpdate,
    token_info: Dict = Depends(verify_token)
):
    """Met à jour une note (mise à jour partielle)"""
    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("SELECT id FROM notes WHERE id = ? AND deleted = 0", (note_id,))
        if not cursor.fetchone():
            raise HTTPException(404, "Note non trouvée")

        # Construire dynamiquement la requête UPDATE avec les champs fournis
        update_fields = []
        values = []

        update_data = updates.model_dump(exclude_unset=True)

        field_mapping = {
            'content': 'content',
            'operator': 'operator',
            'camera': 'camera',
            'day': 'day',
            'rating': 'rating',
            'time': 'time',
            'time_of_day': 'time_of_day',
            'other_operators': 'other_operators',
            'competitors': 'competitors',
            'location_tags': 'location_tags',
            'custom_tags': 'custom_tags',
            'latitude': 'latitude',
            'longitude': 'longitude',
            'gps_accuracy': 'gps_accuracy',
            'scene': 'scene',
            'shot': 'shot'
        }

        for field, column in field_mapping.items():
            if field in update_data:
                update_fields.append(f"{column} = ?")
                value = update_data[field]
                # JSON encode les listes
                if field in ['other_operators', 'competitors', 'location_tags', 'custom_tags']:
                    value = json.dumps(value) if value else None
                values.append(value)

        # Toujours mettre à jour updated_at et version
        update_fields.append("updated_at = ?")
        values.append(datetime.now().isoformat())
        update_fields.append("version = version + 1")

        values.append(note_id)

        cursor.execute(f"""
            UPDATE notes SET {', '.join(update_fields)}
            WHERE id = ?
        """, tuple(values))

        conn.commit()

    return {"success": True, "message": "Note mise à jour"}


@app.delete("/api/notes/{note_id}")
async def delete_note(
    note_id: str,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_admin())
):
    """Supprime une note (soft delete) - ADMIN ONLY"""
    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE notes SET deleted = 1, deleted_at = ?, deleted_by = ?
            WHERE id = ?
        """, (datetime.now().isoformat(), token_info.get("name"), note_id))

        if cursor.rowcount == 0:
            raise HTTPException(404, "Note non trouvée")

        conn.commit()

    logger.info(f"Note {note_id} supprimée par {token_info.get('name')}")
    return {"success": True, "deleted": note_id}


# =============================================================================
# Matching manuel
# =============================================================================

@app.post("/api/notes/{note_id}/link")
async def link_note(
    note_id: str,
    request: LinkRequest,
    token_info: Dict = Depends(verify_token)
):
    """Lie manuellement une note à une tâche ou un fichier"""
    with get_db() as conn:
        cursor = conn.cursor()

        # Vérifier que la note existe
        cursor.execute("SELECT id FROM notes WHERE id = ? AND deleted = 0", (note_id,))
        if not cursor.fetchone():
            raise HTTPException(404, "Note non trouvée")

        if request.link_type == "TASK" and request.task_id:
            # Lier à une tâche
            cursor.execute("""
                INSERT OR REPLACE INTO notes_task_links (note_id, task_id, link_type, confidence, created_by)
                VALUES (?, ?, 'TASK', 'MANUAL', ?)
            """, (note_id, request.task_id, f"admin:{token_info.get('name')}"))

            cursor.execute("""
                UPDATE notes
                SET match_level = 'TASK', match_confidence = 'MANUAL', matched_at = ?, matched_by = ?
                WHERE id = ?
            """, (datetime.now().isoformat(), f"admin:{token_info.get('name')}", note_id))

        elif request.link_type == "FILE" and request.file_path:
            # Lier à un fichier
            cursor.execute("""
                INSERT INTO notes_file_links (note_id, file_path, match_method, confidence, created_by)
                VALUES (?, ?, 'manual', 'MANUAL', ?)
            """, (note_id, request.file_path, f"admin:{token_info.get('name')}"))

            cursor.execute("""
                UPDATE notes
                SET match_level = 'FILE', match_confidence = 'MANUAL', matched_at = ?, matched_by = ?
                WHERE id = ?
            """, (datetime.now().isoformat(), f"admin:{token_info.get('name')}", note_id))

        else:
            raise HTTPException(400, "task_id ou file_path requis")

        conn.commit()

    return {"success": True, "message": "Lien créé"}


@app.delete("/api/notes/{note_id}/links")
async def unlink_note(
    note_id: str,
    token_info: Dict = Depends(verify_token)
):
    """Supprime tous les liens d'une note"""
    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("DELETE FROM notes_task_links WHERE note_id = ?", (note_id,))
        cursor.execute("DELETE FROM notes_file_links WHERE note_id = ?", (note_id,))
        cursor.execute("""
            UPDATE notes
            SET match_level = NULL, match_confidence = NULL, matched_at = NULL, matched_by = NULL
            WHERE id = ?
        """, (note_id,))

        conn.commit()

    return {"success": True, "message": "Liens supprimés"}


# =============================================================================
# Tâches B1 (lecture)
# =============================================================================

@app.get("/api/tasks")
async def get_tasks(
    status: Optional[str] = None,
    day: Optional[str] = None,
    operator: Optional[str] = None,
    limit: int = Query(50, le=200),
    token_info: Dict = Depends(verify_token)
):
    """Liste les tâches B1"""
    tasks = load_b1_tasks()

    # Filtrer
    if status:
        tasks = [t for t in tasks if t.get("status") == status]
    if day:
        tasks = [t for t in tasks if t.get("shoot_date") == day]
    if operator:
        tasks = [t for t in tasks if t.get("cadreur", "").upper() == operator.upper()]

    # Limiter
    tasks = tasks[:limit]

    # Enrichir avec le nombre de notes liées
    with get_db() as conn:
        cursor = conn.cursor()
        for task in tasks:
            cursor.execute(
                "SELECT COUNT(*) FROM notes_task_links WHERE task_id = ?",
                (task.get("id"),)
            )
            task["notes_count"] = cursor.fetchone()[0]

    return {"tasks": tasks, "count": len(tasks)}


@app.get("/api/tasks/{task_id}")
async def get_task(
    task_id: str,
    token_info: Dict = Depends(verify_token)
):
    """Récupère une tâche B1 avec ses notes liées"""
    task = get_task_by_id(task_id)
    if not task:
        raise HTTPException(404, "Tâche non trouvée")

    # Récupérer les notes liées
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT n.* FROM notes n
            JOIN notes_task_links l ON n.id = l.note_id
            WHERE l.task_id = ? AND n.deleted = 0
            ORDER BY n.updated_at DESC
        """, (task_id,))

        notes = [row_to_note(row) for row in cursor.fetchall()]

    task["linked_notes"] = notes
    return task


# =============================================================================
# Statistiques
# =============================================================================

@app.get("/api/stats")
async def get_stats(token_info: Dict = Depends(verify_token)):
    """Statistiques globales"""
    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM notes WHERE deleted = 0")
        total_notes = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM notes WHERE deleted = 0 AND archived = 0")
        active_notes = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM notes WHERE deleted = 0 AND archived = 1")
        archived_notes = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM notes WHERE deleted = 0 AND match_level IS NOT NULL")
        matched_notes = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM notes WHERE deleted = 0 AND match_level IS NULL")
        unmatched_notes = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(DISTINCT operator) FROM notes WHERE deleted = 0")
        operators_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(DISTINCT day) FROM notes WHERE deleted = 0 AND day IS NOT NULL")
        days_count = cursor.fetchone()[0]

        cursor.execute("SELECT AVG(rating) FROM notes WHERE deleted = 0 AND rating > 0")
        avg_rating = cursor.fetchone()[0] or 0

        # Stats par opérateur
        cursor.execute("""
            SELECT operator, COUNT(*) as count, AVG(rating) as avg_rating
            FROM notes WHERE deleted = 0
            GROUP BY operator
            ORDER BY count DESC
        """)
        by_operator = [{"operator": r[0], "count": r[1], "avg_rating": round(r[2] or 0, 1)} for r in cursor.fetchall()]

        # Stats par jour
        cursor.execute("""
            SELECT day, COUNT(*) as count
            FROM notes WHERE deleted = 0 AND day IS NOT NULL
            GROUP BY day
            ORDER BY day DESC
            LIMIT 14
        """)
        by_day = [{"day": r[0], "count": r[1]} for r in cursor.fetchall()]

    return {
        "total_notes": total_notes,
        "active_notes": active_notes,
        "archived_notes": archived_notes,
        "matched_notes": matched_notes,
        "unmatched_notes": unmatched_notes,
        "operators_count": operators_count,
        "days_count": days_count,
        "avg_rating": round(avg_rating, 1),
        "by_operator": by_operator,
        "by_day": by_day,
    }


# =============================================================================
# System Stats (v1.1.0 - Stats Unraid partagées)
# =============================================================================

SYSTEM_STATS_FILE = Path(DATA_DIR) / "system_stats.json"


@app.get("/api/system/stats")
async def get_system_stats(token_info: Dict = Depends(verify_token)):
    """
    Récupère les statistiques système Unraid depuis le fichier JSON partagé.
    Ce fichier est mis à jour toutes les 5 secondes par system_stats_daemon.sh.
    """
    try:
        if SYSTEM_STATS_FILE.exists():
            with open(SYSTEM_STATS_FILE, "r") as f:
                data = json.load(f)
            return {
                "status": "ok",
                "cpu_percent": data.get("cpu_percent", 0),
                "gpu_percent": data.get("gpu_percent", 0),
                "temp_cpu": data.get("temp_cpu"),
                "temp_mb": data.get("temp_mb"),
                "temp_nvme": data.get("temp_nvme"),
                "net_rx_speed": data.get("net_rx_speed", 0),
                "net_tx_speed": data.get("net_tx_speed", 0),
                "disk_used_bytes": data.get("disk_used_bytes", 0),
                "disk_total_bytes": data.get("disk_total_bytes", 0),
                "timestamp": data.get("timestamp"),
            }
        else:
            return {"status": "error", "error": "Stats file not found"}
    except Exception as e:
        logger.error(f"Erreur lecture stats système: {e}")
        return {"status": "error", "error": str(e)}


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9003)
