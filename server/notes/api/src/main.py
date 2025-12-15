"""
O-GMIT Brique 3 - Operators Notes API
======================================
Backend pour la PWA Offline-First de notes terrain.

Port: 9003
Version: 0.2.0

Fonctionnalités:
- Synchronisation des notes (avec gestion conflits)
- Upload d'images (invités)
- Authentification par token (partagée avec B1/B2)
"""

import os
import logging
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime
import sqlite3
import uuid
import json
from pathlib import Path

from auth import verify_token, verify_token_optional, require_admin, reload_tokens

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="O-GMIT Brique 3 - Operators Notes",
    description="API pour la PWA Offline-First de notes terrain",
    version="0.2.0"
)

# =============================================================================
# CORS - Origines autorisées
# =============================================================================
CORS_ORIGINS = [
    "http://localhost:8030",       # PWA B3 local
    "http://127.0.0.1:8030",       # PWA B3 local
    "http://192.168.1.200:8030",   # PWA B3 NAS
    "http://ogmit-notes-pwa",      # PWA B3 Docker interne
    "http://ogmit-notes-pwa:80",   # PWA B3 Docker interne
    "http://localhost:9003",       # API elle-même (dev)
    "http://192.168.1.200:9003",   # API NAS
]

# En dev, ajouter wildcard si variable d'environnement
if os.environ.get("CORS_ALLOW_ALL", "").lower() == "true":
    CORS_ORIGINS = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Token", "Authorization"],
)

# Configuration
DATA_DIR = os.getenv("DATA_DIR", "/app/data")
NAS_ROOT = os.getenv("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")
UPLOADS_DIR = os.path.join(NAS_ROOT, "NOTES_UPLOADS")
DB_PATH = os.path.join(DATA_DIR, "operators_notes.db")


# ============================================================
# Modèles Pydantic
# ============================================================

class Note(BaseModel):
    id: str  # UUID généré par le client
    content: str
    operator: str
    scene: Optional[str] = None
    shot: Optional[str] = None
    camera: Optional[str] = None
    day: Optional[str] = None
    tags: Optional[List[str]] = None
    created_at: str
    updated_at: str
    version: int = 1
    images: Optional[List[str]] = None  # Liste des IDs d'images


class SyncRequest(BaseModel):
    device_id: str
    notes: List[Note]
    last_sync: Optional[str] = None


class SyncResponse(BaseModel):
    synced: List[str]  # IDs des notes synchronisées
    conflicts: List[dict]  # Notes en conflit
    server_notes: List[Note]  # Notes du serveur (nouvelles/modifiées)
    server_time: str


# ============================================================
# Base de données
# ============================================================

def init_db():
    """Initialise la base de données SQLite"""
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(UPLOADS_DIR, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Table des notes
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notes (
            id TEXT PRIMARY KEY,
            content TEXT NOT NULL,
            operator TEXT NOT NULL,
            scene TEXT,
            shot TEXT,
            camera TEXT,
            day TEXT,
            tags TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            version INTEGER DEFAULT 1,
            deleted INTEGER DEFAULT 0
        )
    """)

    # Table des images
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS images (
            id TEXT PRIMARY KEY,
            note_id TEXT,
            filename TEXT NOT NULL,
            mime_type TEXT,
            size_bytes INTEGER,
            uploaded_by TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (note_id) REFERENCES notes(id)
        )
    """)

    # Table des devices (pour suivi sync)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS devices (
            device_id TEXT PRIMARY KEY,
            last_seen TEXT,
            user_agent TEXT
        )
    """)

    # Index
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_notes_updated ON notes(updated_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_notes_operator ON notes(operator)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_images_note ON images(note_id)")

    conn.commit()
    conn.close()
    logger.info(f"Base de données initialisée: {DB_PATH}")


# ============================================================
# Lifecycle
# ============================================================

@app.on_event("startup")
async def startup():
    logger.info("=" * 60)
    logger.info("O-GMIT B3 Notes API - Démarrage")
    logger.info("=" * 60)
    init_db()
    logger.info(f"Configuration:")
    logger.info(f"  - DATA_DIR: {DATA_DIR}")
    logger.info(f"  - UPLOADS_DIR: {UPLOADS_DIR}")
    logger.info("=" * 60)
    logger.info("API prête - http://0.0.0.0:9003")
    logger.info("=" * 60)


# ============================================================
# Endpoints PUBLICS (pas d'auth)
# ============================================================

@app.get("/health")
async def health_check():
    """Healthcheck de la Brique 3 (PUBLIC)"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM notes WHERE deleted = 0")
        notes_count = cursor.fetchone()[0]
        conn.close()
        db_status = "ok"
    except Exception as e:
        notes_count = 0
        db_status = f"error: {e}"

    return {
        "status": "ok",
        "service": "operators-notes",
        "version": "0.2.0",
        "notes_count": notes_count,
        "database": db_status,
        "auth_enabled": True,
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/api/info")
async def get_info():
    """Informations sur la Brique 3 (PUBLIC)"""
    return {
        "name": "Operators Notes",
        "version": "0.2.0",
        "description": "PWA Offline-First pour notes terrain et uploads invités",
        "features": [
            "Offline-First avec IndexedDB",
            "Synchronisation automatique",
            "Gestion des conflits",
            "Upload d'images compressées",
            "Authentification par token",
        ],
        "paths": {
            "data_dir": DATA_DIR,
            "uploads_dir": UPLOADS_DIR,
        }
    }


# ============================================================
# Authentification
# ============================================================

@app.get("/api/auth/validate")
async def validate_token_endpoint(token_info: Dict = Depends(verify_token)):
    """
    Valide un token API et retourne les informations utilisateur.
    Utilisé par la PWA pour vérifier l'authentification.

    Header requis: X-API-Token
    """
    return {
        "valid": True,
        "name": token_info.get("name"),
        "role": token_info.get("role"),
        "permissions": token_info.get("permissions", {}),
    }


@app.post("/api/auth/reload")
async def reload_tokens_endpoint(token_info: Dict = Depends(verify_token)):
    """Recharge les tokens depuis le fichier (admin uniquement)."""
    if token_info.get("role") != "admin":
        raise HTTPException(403, "Permission refusée: admin requis")

    reload_tokens()
    return {"status": "reloaded", "message": "Tokens rechargés"}


# ============================================================
# Synchronisation (PROTÉGÉ)
# ============================================================

@app.post("/api/notes/sync", response_model=SyncResponse)
async def sync_notes(
    request: SyncRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    Synchronise les notes entre client et serveur.

    Gestion des conflits:
    - Si version serveur > version client → conflit
    - Renvoie la version serveur pour résolution manuelle
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    synced = []
    conflicts = []

    # Enregistrer le device
    cursor.execute("""
        INSERT OR REPLACE INTO devices (device_id, last_seen)
        VALUES (?, ?)
    """, (request.device_id, datetime.now().isoformat()))

    # Traiter chaque note du client
    for note in request.notes:
        # Vérifier si la note existe
        cursor.execute("SELECT * FROM notes WHERE id = ?", (note.id,))
        existing = cursor.fetchone()

        if existing:
            # Vérifier la version
            if existing["version"] > note.version:
                # CONFLIT : version serveur plus récente
                conflicts.append({
                    "note_id": note.id,
                    "client_version": note.version,
                    "server_version": existing["version"],
                    "server_data": {
                        "id": existing["id"],
                        "content": existing["content"],
                        "operator": existing["operator"],
                        "scene": existing["scene"],
                        "shot": existing["shot"],
                        "camera": existing["camera"],
                        "day": existing["day"],
                        "tags": json.loads(existing["tags"]) if existing["tags"] else [],
                        "created_at": existing["created_at"],
                        "updated_at": existing["updated_at"],
                        "version": existing["version"],
                    }
                })
            else:
                # Mettre à jour (version client >= serveur)
                cursor.execute("""
                    UPDATE notes SET
                        content = ?,
                        operator = ?,
                        scene = ?,
                        shot = ?,
                        camera = ?,
                        day = ?,
                        tags = ?,
                        updated_at = ?,
                        version = ?
                    WHERE id = ?
                """, (
                    note.content,
                    note.operator,
                    note.scene,
                    note.shot,
                    note.camera,
                    note.day,
                    json.dumps(note.tags) if note.tags else None,
                    note.updated_at,
                    note.version + 1,  # Incrémenter la version
                    note.id
                ))
                synced.append(note.id)
        else:
            # Nouvelle note
            cursor.execute("""
                INSERT INTO notes (id, content, operator, scene, shot, camera, day, tags, created_at, updated_at, version)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                note.id,
                note.content,
                note.operator,
                note.scene,
                note.shot,
                note.camera,
                note.day,
                json.dumps(note.tags) if note.tags else None,
                note.created_at,
                note.updated_at,
                1
            ))
            synced.append(note.id)

    # Récupérer les notes modifiées depuis last_sync
    server_notes = []
    if request.last_sync:
        cursor.execute("""
            SELECT * FROM notes
            WHERE updated_at > ? AND deleted = 0
            ORDER BY updated_at
        """, (request.last_sync,))

        for row in cursor.fetchall():
            server_notes.append(Note(
                id=row["id"],
                content=row["content"],
                operator=row["operator"],
                scene=row["scene"],
                shot=row["shot"],
                camera=row["camera"],
                day=row["day"],
                tags=json.loads(row["tags"]) if row["tags"] else [],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                version=row["version"],
            ))

    conn.commit()
    conn.close()

    logger.info(f"Sync: {len(synced)} synced, {len(conflicts)} conflicts, {len(server_notes)} server notes")

    return SyncResponse(
        synced=synced,
        conflicts=conflicts,
        server_notes=server_notes,
        server_time=datetime.now().isoformat()
    )


# ============================================================
# Notes CRUD (PROTÉGÉ)
# ============================================================

@app.get("/api/notes")
async def get_all_notes(
    operator: Optional[str] = None,
    day: Optional[str] = None,
    limit: int = 100,
    token_info: Dict = Depends(verify_token)
):
    """Récupère les notes (filtres optionnels)"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    query = "SELECT * FROM notes WHERE deleted = 0"
    params = []

    if operator:
        query += " AND operator = ?"
        params.append(operator)
    if day:
        query += " AND day = ?"
        params.append(day)

    query += " ORDER BY updated_at DESC LIMIT ?"
    params.append(limit)

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    notes = []
    for row in rows:
        notes.append({
            "id": row["id"],
            "content": row["content"],
            "operator": row["operator"],
            "scene": row["scene"],
            "shot": row["shot"],
            "camera": row["camera"],
            "day": row["day"],
            "tags": json.loads(row["tags"]) if row["tags"] else [],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "version": row["version"],
        })

    return {"notes": notes, "count": len(notes)}


@app.get("/api/notes/{note_id}")
async def get_note(
    note_id: str,
    token_info: Dict = Depends(verify_token)
):
    """Récupère une note par son ID"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM notes WHERE id = ? AND deleted = 0", (note_id,))
    row = cursor.fetchone()

    # Récupérer les images associées
    cursor.execute("SELECT id, filename FROM images WHERE note_id = ?", (note_id,))
    images = [{"id": r["id"], "filename": r["filename"]} for r in cursor.fetchall()]

    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="Note non trouvée")

    return {
        "id": row["id"],
        "content": row["content"],
        "operator": row["operator"],
        "scene": row["scene"],
        "shot": row["shot"],
        "camera": row["camera"],
        "day": row["day"],
        "tags": json.loads(row["tags"]) if row["tags"] else [],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "version": row["version"],
        "images": images,
    }


@app.delete("/api/notes/{note_id}")
async def delete_note(
    note_id: str,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_admin())
):
    """Supprime une note (soft delete) - ADMIN ONLY"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE notes SET deleted = 1, updated_at = ?
        WHERE id = ?
    """, (datetime.now().isoformat(), note_id))

    affected = cursor.rowcount
    conn.commit()
    conn.close()

    if affected == 0:
        raise HTTPException(status_code=404, detail="Note non trouvée")

    logger.info(f"Note {note_id} supprimée par {token_info.get('name')}")
    return {"success": True, "deleted": note_id}


# ============================================================
# Upload d'images (PROTÉGÉ)
# ============================================================

@app.post("/api/images/upload")
async def upload_image(
    file: UploadFile = File(...),
    note_id: Optional[str] = Form(None),
    uploaded_by: str = Form(...),
    token_info: Dict = Depends(verify_token)
):
    """
    Upload une image (compressée par le client).

    L'image peut être associée à une note ou être standalone (invité).
    """
    # Générer un ID unique
    image_id = str(uuid.uuid4())

    # Déterminer le chemin de stockage
    date_folder = datetime.now().strftime("%Y-%m-%d")
    save_dir = Path(UPLOADS_DIR) / date_folder
    save_dir.mkdir(parents=True, exist_ok=True)

    # Nom de fichier sécurisé
    ext = Path(file.filename).suffix.lower() or ".jpg"
    filename = f"{image_id}{ext}"
    file_path = save_dir / filename

    # Sauvegarder le fichier
    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)

    # Enregistrer en base
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO images (id, note_id, filename, mime_type, size_bytes, uploaded_by)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        image_id,
        note_id,
        str(file_path),
        file.content_type,
        len(content),
        uploaded_by
    ))

    conn.commit()
    conn.close()

    logger.info(f"Image {image_id} uploadée par {token_info.get('name')}")

    return {
        "success": True,
        "image_id": image_id,
        "filename": filename,
        "size_bytes": len(content),
        "path": str(file_path),
    }


@app.get("/api/images/{image_id}")
async def get_image_info(
    image_id: str,
    token_info: Dict = Depends(verify_token)
):
    """Récupère les infos d'une image"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM images WHERE id = ?", (image_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="Image non trouvée")

    return {
        "id": row["id"],
        "note_id": row["note_id"],
        "filename": row["filename"],
        "mime_type": row["mime_type"],
        "size_bytes": row["size_bytes"],
        "uploaded_by": row["uploaded_by"],
        "created_at": row["created_at"],
    }


# ============================================================
# Statistiques (PROTÉGÉ)
# ============================================================

@app.get("/api/statistics")
async def get_statistics(token_info: Dict = Depends(verify_token)):
    """Statistiques globales"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM notes WHERE deleted = 0")
    notes_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM images")
    images_count = cursor.fetchone()[0]

    cursor.execute("SELECT SUM(size_bytes) FROM images")
    images_size = cursor.fetchone()[0] or 0

    cursor.execute("SELECT DISTINCT operator FROM notes WHERE deleted = 0")
    operators = [r[0] for r in cursor.fetchall()]

    cursor.execute("SELECT DISTINCT day FROM notes WHERE deleted = 0 AND day IS NOT NULL")
    days = [r[0] for r in cursor.fetchall()]

    conn.close()

    return {
        "notes_count": notes_count,
        "images_count": images_count,
        "images_size_mb": round(images_size / (1024 * 1024), 2),
        "operators": operators,
        "days": days,
    }


# ============================================================
# Main
# ============================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9003)
