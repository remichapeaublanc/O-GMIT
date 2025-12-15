#!/usr/bin/env python3
"""
O-GMIT B2 Prep - Migration Script v1 -> v2
==========================================
Migre les données de prep_index.db vers les 3 nouvelles bases.

Usage:
    python migrate_from_v1.py [--dry-run] [--backup]

Version: 1.0.0
Date: 2025-12-13
"""

import sqlite3
import logging
import argparse
import shutil
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional

# Ajouter le répertoire parent au path pour les imports
sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_data_dir() -> str:
    """Récupère data_dir depuis la config centralisée."""
    try:
        from config import get_prep_config
        return get_prep_config().data_dir
    except ImportError:
        # Fallback si config non disponible (exécution standalone)
        import os
        return os.getenv("DATA_DIR", "/app/data")


# Chemins (via config centralisée)
DATA_DIR = get_data_dir()
OLD_DB_PATH = str(Path(DATA_DIR) / "prep_index.db")

# Mapping des anciens statuts vers les nouveaux
STATUS_MAPPING = {
    # Ancien -> Nouveau
    "PENDING": "READY",           # Avant scan
    "SYNCED": "READY",            # Après sync B1, prêt pour scan
    "SCANNING": "SCANNING",       # Scan en cours
    "SCANNED": "SCANNED",         # Scan terminé
    "EXTRACTED": "SCANNED",       # Métadonnées extraites -> considéré comme scanné
    "QUEUED": "QUEUED",           # En queue proxy
    "PROXYING": "PROXYING",       # Génération en cours
    "COMPLETED": "DONE",          # Terminé
    "COMPLETED_WITH_ERRORS": "DONE_WITH_ERRORS",
    "PAUSED": "PAUSED",           # En pause
    "PAUSED_MID_TRANSCODE": "PAUSED",  # Pause pendant transcode
    "ERROR": "ERROR",             # Erreur
    "ARCHIVED": "DONE",           # Archivé -> considéré comme terminé
}

# Mapping proxy_status -> ProxyStatus
PROXY_STATUS_MAPPING = {
    "PENDING": "PENDING",
    "QUEUED": "PENDING",
    "GENERATING": "GENERATING",
    "DONE": "DONE",
    "ERROR": "FAILED",
    "SKIPPED": "SKIPPED",
    "COPIED": "DONE",
}


class MigrationError(Exception):
    """Erreur durant la migration."""
    pass


def backup_old_db(old_path: str) -> str:
    """Crée une sauvegarde de l'ancienne base."""
    backup_path = f"{old_path}.backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    shutil.copy2(old_path, backup_path)
    logger.info(f"Backup created: {backup_path}")
    return backup_path


def get_old_db(db_path: str) -> sqlite3.Connection:
    """Connexion à l'ancienne base."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_new_dbs(data_dir: str):
    """Initialise les nouvelles bases avec leurs schémas."""
    from . import DatabaseManager

    # Créer l'instance qui va initialiser les schémas
    db = DatabaseManager(data_dir)

    # Forcer l'initialisation en accédant aux propriétés
    _ = db.tasks
    _ = db.queues
    _ = db.files

    logger.info("New databases initialized")
    return db


def migrate_tasks(old_conn: sqlite3.Connection, db) -> Dict[str, int]:
    """
    Migre les tâches de l'ancienne base vers prep_tasks.db.

    Returns:
        Mapping ancien_id -> nouveau_id
    """
    logger.info("Migrating tasks...")
    id_mapping = {}

    cursor = old_conn.execute("""
        SELECT * FROM tasks ORDER BY created_at
    """)

    for row in cursor:
        old_id = row["id"]
        old_status = row["status"] or "PENDING"
        new_status = STATUS_MAPPING.get(old_status, "READY")

        # Créer la tâche dans la nouvelle base
        try:
            # Extraire les infos de shoot_date et project
            shoot_date = row["shoot_date"] or datetime.now().strftime("%Y-%m-%d")
            project_name = row["project_name"] or "UNKNOWN_PROJECT"

            # Créer via l'API
            new_id = db.tasks.create_task(
                b1_job_id=row["job_id"] or old_id,
                b1_signature=old_id,  # Utiliser l'ancien ID comme signature
                project_name=project_name,
                shoot_date=shoot_date,
                source_path=row["source_path"],
                operator_name=row["operator_name"],
                camera_name=row["camera_name"],
                card_label=None,
                b1_expected_files=row["expected_files"] or 0,
                b1_expected_size=row["expected_size"] or 0,
            )

            # Mettre à jour le statut et les compteurs
            with db.tasks._get_conn() as conn:
                conn.execute("""
                    UPDATE tasks SET
                        status = ?,
                        files_total = ?,
                        files_video_master = ?,
                        files_audio = ?,
                        files_photo = ?,
                        files_symbiote = ?,
                        files_system = ?,
                        proxies_total = ?,
                        proxies_completed = ?,
                        proxies_failed = ?,
                        assigned_worker_id = ?,
                        scan_started_at = ?,
                        scan_completed_at = ?,
                        proxy_started_at = ?,
                        proxy_completed_at = ?,
                        created_at = ?,
                        updated_at = ?
                    WHERE id = ?
                """, (
                    new_status,
                    row["total_files"] or 0,
                    row["rush_count"] or 0,
                    row["audio_count"] or 0,
                    row["photo_count"] or 0,
                    row["symbiote_count"] or 0,
                    row["parasite_count"] or 0,
                    row["rush_count"] or 0,
                    row["proxy_generated"] or 0,
                    row["proxy_error"] or 0,
                    row["assigned_worker_id"],
                    row["started_at"],
                    row["started_at"],  # Pas de champ scan_completed_at dans l'ancien
                    row["started_at"],
                    row["completed_at"],
                    row["created_at"] or datetime.now().isoformat(),
                    row["updated_at"] or datetime.now().isoformat(),
                    new_id
                ))
                conn.commit()

            id_mapping[old_id] = new_id
            logger.debug(f"Task migrated: {old_id} -> {new_id} ({old_status} -> {new_status})")

        except Exception as e:
            logger.error(f"Failed to migrate task {old_id}: {e}")
            continue

    logger.info(f"Migrated {len(id_mapping)} tasks")
    return id_mapping


def migrate_rushes(old_conn: sqlite3.Connection, db, task_mapping: Dict[str, int]) -> Dict[str, int]:
    """
    Migre les rushes vers prep_files.db (table files).

    Returns:
        Mapping ancien_rush_id -> nouveau_file_id
    """
    logger.info("Migrating rushes to files...")
    file_mapping = {}

    cursor = old_conn.execute("""
        SELECT * FROM rushes ORDER BY created_at
    """)

    # Mapping category -> classification
    CATEGORY_TO_CLASSIFICATION = {
        "video": "VIDEO_MASTER",
        "video_master": "VIDEO_MASTER",
        "video_proxy": "VIDEO_PROXY",
        "audio": "AUDIO",
    }

    for row in cursor:
        old_id = row["id"]
        old_task_id = row["task_id"]

        # Vérifier que la tâche a été migrée
        if old_task_id not in task_mapping:
            logger.warning(f"Rush {old_id} references unknown task {old_task_id}, skipping")
            continue

        new_task_id = task_mapping[old_task_id]

        # Déterminer la classification
        category = row["category"] or "video"
        classification = CATEGORY_TO_CLASSIFICATION.get(category, "VIDEO_MASTER")

        try:
            # Ajouter le fichier
            new_id = db.files.add_file(
                task_id=new_task_id,
                filename=row["filename"],
                relative_path=row["relative_path"],
                absolute_path=row["source_path"],
                file_size=row["file_size"] or 0,
                classification=db.files.models.FileClassification(classification),
                classification_reason=f"Migrated from v1 (category: {category})",
                file_hash=row["deep_hash"],
            )

            # Mettre à jour les métadonnées
            db.files.update_file_metadata(
                file_id=new_id,
                duration_ms=row["duration_ms"],
                width=row["width"],
                height=row["height"],
                framerate=row["framerate"],
                codec_name=row["codec_video"],
                codec_profile=row["profile"],
                pixel_format=row["pix_fmt"],
                bit_depth=row["bit_depth"],
                color_space=row["color_space"],
                color_transfer=row["color_transfer"],
                bitrate=row["avg_bitrate"],
                audio_codec=row["codec_audio"],
                audio_channels=row["audio_channels"],
                audio_sample_rate=row["audio_sample_rate"],
            )

            file_mapping[old_id] = new_id
            logger.debug(f"Rush migrated: {old_id} -> {new_id}")

        except Exception as e:
            logger.error(f"Failed to migrate rush {old_id}: {e}")
            continue

    logger.info(f"Migrated {len(file_mapping)} rushes to files")
    return file_mapping


def migrate_proxies(old_conn: sqlite3.Connection, db, file_mapping: Dict[str, int], task_mapping: Dict[str, int]):
    """Migre les proxies vers prep_files.db (table proxies)."""
    logger.info("Migrating proxies...")

    # Besoin de récupérer le task_id depuis les rushes
    cursor = old_conn.execute("""
        SELECT p.*, r.task_id FROM proxies p
        JOIN rushes r ON p.rush_id = r.id
        ORDER BY p.created_at
    """)

    count = 0
    for row in cursor:
        old_rush_id = row["rush_id"]
        old_task_id = row["task_id"]

        if old_rush_id not in file_mapping:
            logger.warning(f"Proxy references unknown rush {old_rush_id}, skipping")
            continue

        if old_task_id not in task_mapping:
            continue

        new_file_id = file_mapping[old_rush_id]
        new_task_id = task_mapping[old_task_id]

        try:
            proxy_id = db.files.create_proxy(
                file_id=new_file_id,
                task_id=new_task_id,
                proxy_filename=Path(row["proxy_path"]).name,
                proxy_path=row["proxy_path"],
                ffmpeg_profile_id="dev_current",  # Profil par défaut
            )

            # Marquer comme terminé si déjà généré
            generation_type = row["generation_type"]
            if generation_type in ("generated", "copied"):
                db.files.complete_proxy_generation(
                    proxy_id=proxy_id,
                    success=True,
                    proxy_size=row["proxy_size"],
                    duration_ms=row["generation_duration_ms"],
                )

            count += 1

        except Exception as e:
            logger.error(f"Failed to migrate proxy for rush {old_rush_id}: {e}")
            continue

    logger.info(f"Migrated {count} proxies")


def migrate_symbiotes(old_conn: sqlite3.Connection, db, task_mapping: Dict[str, int], file_mapping: Dict[str, int]):
    """Migre les symbiotes vers prep_files.db."""
    logger.info("Migrating symbiotes...")

    cursor = old_conn.execute("SELECT * FROM symbiotes")

    count = 0
    for row in cursor:
        old_task_id = row["task_id"]
        old_rush_id = row["rush_id"]

        if old_task_id not in task_mapping:
            continue

        new_task_id = task_mapping[old_task_id]

        try:
            # Ajouter comme fichier
            file_id = db.files.add_file(
                task_id=new_task_id,
                filename=row["filename"],
                relative_path=row["relative_path"],
                absolute_path=row["source_path"],
                file_size=row["file_size"] or 0,
                classification=db.files.models.FileClassification.SYMBIOTE,
                classification_reason=f"Symbiote type: {row['symbiote_type']}",
            )

            # Lier au rush parent si disponible
            if old_rush_id and old_rush_id in file_mapping:
                parent_file_id = file_mapping[old_rush_id]
                symbiote_type = row["symbiote_type"] or "UNKNOWN"

                # Mapper le type
                type_mapping = {
                    "xml": "XML_METADATA",
                    "srt": "SUBTITLE",
                    "ale": "ALE",
                    "bim": "BIM",
                    "edl": "EDL",
                }
                mapped_type = type_mapping.get(symbiote_type.lower(), "UNKNOWN")

                db.files.link_symbiote(
                    file_id=file_id,
                    parent_video_id=parent_file_id,
                    symbiote_type=db.files.models.SymbioteType(mapped_type)
                )

            count += 1

        except Exception as e:
            logger.error(f"Failed to migrate symbiote: {e}")
            continue

    logger.info(f"Migrated {count} symbiotes")


def migrate_config(old_conn: sqlite3.Connection, db):
    """Migre la configuration pipeline et workers."""
    logger.info("Migrating config...")

    # Pipeline config
    row = old_conn.execute("SELECT * FROM pipeline_config WHERE id = 1").fetchone()
    if row:
        mode = row["mode"] or "MANUAL"
        db.queues.update_config(
            pipeline_mode=mode,
            auto_sync_enabled=bool(row["auto_sync_enabled"]),
            auto_sync_interval_seconds=row["auto_sync_interval"] or 300,
        )
        logger.info(f"Pipeline mode: {mode}")

    # Queue state
    row = old_conn.execute("SELECT * FROM queue_state WHERE id = 1").fetchone()
    if row:
        db.queues.set_global_pause(bool(row["is_paused"]))
        logger.info(f"Global pause: {row['is_paused']}")

    # Workers state
    cursor = old_conn.execute("SELECT * FROM workers_state ORDER BY worker_id")
    active_count = 0
    for row in cursor:
        worker_id = row["worker_id"]
        if row["enabled"]:
            active_count = max(active_count, worker_id)

    if active_count > 0:
        db.queues.set_active_workers_count(active_count)
        logger.info(f"Active workers: {active_count}")


def run_migration(dry_run: bool = False, create_backup: bool = True):
    """
    Exécute la migration complète.

    Args:
        dry_run: Si True, n'écrit rien, juste analyse
        create_backup: Si True, crée une sauvegarde de l'ancienne base
    """
    logger.info("=" * 60)
    logger.info("O-GMIT B2 Prep - Migration v1 -> v2")
    logger.info("=" * 60)

    old_db_path = Path(OLD_DB_PATH)
    if not old_db_path.exists():
        logger.error(f"Old database not found: {old_db_path}")
        return False

    if dry_run:
        logger.info("DRY RUN MODE - No changes will be made")

    # Backup
    if create_backup and not dry_run:
        backup_old_db(str(old_db_path))

    # Connexion à l'ancienne base
    old_conn = get_old_db(str(old_db_path))

    # Stats avant migration
    stats = {}
    for table in ["tasks", "rushes", "symbiotes", "proxies"]:
        count = old_conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        stats[table] = count
        logger.info(f"Old {table}: {count} rows")

    if dry_run:
        old_conn.close()
        logger.info("Dry run complete. No changes made.")
        return True

    # Initialiser les nouvelles bases
    db = init_new_dbs(DATA_DIR)

    # Migrer dans l'ordre
    task_mapping = migrate_tasks(old_conn, db)
    file_mapping = migrate_rushes(old_conn, db, task_mapping)
    migrate_proxies(old_conn, db, file_mapping, task_mapping)
    migrate_symbiotes(old_conn, db, task_mapping, file_mapping)
    migrate_config(old_conn, db)

    old_conn.close()

    # Stats après migration
    logger.info("=" * 60)
    logger.info("Migration complete!")
    logger.info(f"Tasks: {stats['tasks']} -> {len(task_mapping)} migrated")
    logger.info(f"Rushes: {stats['rushes']} -> {len(file_mapping)} migrated")
    logger.info("=" * 60)

    return True


def main():
    parser = argparse.ArgumentParser(description="Migrate B2 Prep database from v1 to v2")
    parser.add_argument("--dry-run", action="store_true", help="Analyze without making changes")
    parser.add_argument("--no-backup", action="store_true", help="Skip backup creation")
    args = parser.parse_args()

    success = run_migration(
        dry_run=args.dry_run,
        create_backup=not args.no_backup
    )

    return 0 if success else 1


if __name__ == "__main__":
    exit(main())
