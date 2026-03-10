"""
O-GMIT Brique 4 - Editor Assistant API
=======================================
Génération XML FCP7 et JSX ExtendScript pour Adobe Premiere Pro.

Port: 9004
Version: 1.0.0

Architecture:
- Lit les données de B1 (fichiers), B2 (proxies), B3 (notes)
- Génère XML FCP7 pour import Premiere
- Génère JSX pour opérations post-import
"""

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime
from pathlib import Path
import os
import json
import logging

from config import get_edit_config, get_cors_origins
from auth import verify_token, verify_token_optional, require_admin, require_permission, reload_tokens
from db import get_db
from xml_generator import FCP7XMLGenerator, generate_project_from_folder, get_media_info
from xml_project_generator import (
    generate_project_from_task,
    generate_project_from_days,
    get_available_days,
    get_available_cameras,
    ProjectGenerationOptions,
)
from jsx_generator import (
    JSXGenerator,
    ProxyMapping,
    LtcClipInfo,
    ColorProfile,
    JSXGenerationOptions,
    get_proxy_mappings_for_task,
    get_color_profiles_from_b2,
    generate_jsx_for_task,
)
from markers_converter import (
    MarkerInfo,
    MarkerConversionOptions,
    notes_to_markers,
    get_markers_for_day,
    get_markers_for_camera,
    get_markers_summary,
)
from media_index import MediaIndex

# Configuration du logging
logging.basicConfig(level=logging.INFO)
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

# Charger la configuration
config = get_edit_config()

app = FastAPI(
    title="O-GMIT Brique 4 - Editor Assistant",
    description="Génération XML FCP7 et JSX ExtendScript pour Adobe Premiere Pro",
    version="1.0.0"
)

# CORS - Origines autorisées (chargées depuis network.yaml)
CORS_ORIGINS = get_cors_origins()

# En dev, ajouter wildcard si variable d'environnement
if os.environ.get("CORS_ALLOW_ALL", "").lower() == "true":
    CORS_ORIGINS = ["*"]
else:
    logger.info(f"[B4 API] CORS origins: {CORS_ORIGINS}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Token", "Authorization"],
)

# Configuration (depuis config.py)
NAS_ROOT = config.data_mount
DATA_DIR = config.data_dir
XML_OUTPUT_DIR = config.xml_output_dir
JSX_OUTPUT_DIR = config.jsx_output_dir
DB_PATH = os.path.join(DATA_DIR, "media_index_brique4.db")

# Créer les dossiers de sortie si nécessaire
for output_dir in [XML_OUTPUT_DIR, JSX_OUTPUT_DIR]:
    if output_dir and not os.path.exists(output_dir):
        try:
            makedirs_open(output_dir)
            logger.info(f"Dossier de sortie créé: {output_dir}")
        except Exception as e:
            logger.warning(f"Impossible de créer le dossier {output_dir}: {e}")

# Index des médias (legacy - sera remplacé par db.readers)
media_index: Optional[MediaIndex] = None

# Database manager pour accès B1/B2/B3
db_manager = None


# ============================================================
# Modèles Pydantic
# ============================================================

class IndexFolderRequest(BaseModel):
    folder_path: str
    extensions: Optional[List[str]] = None
    default_metadata: Optional[Dict] = None


class SearchRequest(BaseModel):
    name: Optional[str] = None
    camera: Optional[str] = None
    day: Optional[str] = None
    scene: Optional[str] = None
    good_only: bool = False
    limit: int = 100


class UpdateMetadataRequest(BaseModel):
    scene: Optional[str] = None
    shot: Optional[str] = None
    take: Optional[str] = None
    camera: Optional[str] = None
    cadreur: Optional[str] = None
    day: Optional[str] = None
    note: Optional[str] = None
    good: Optional[bool] = None
    label_color: Optional[str] = None


class GenerateXMLRequest(BaseModel):
    project_name: str
    clip_ids: Optional[List[int]] = None  # None = tous les clips
    bin_structure: str = "flat"  # flat, by_day, by_camera


class QuickExportRequest(BaseModel):
    folder_path: str
    project_name: str


class GenerateFromTaskRequest(BaseModel):
    """Génération XML à partir d'une tâche B1."""
    task_id: int
    project_name: str
    bin_structure: str = "by_day"  # flat, by_day, by_camera, by_day_camera
    include_notes: bool = True
    mark_good_clips: bool = True
    good_clip_color: str = "Iris"


class GenerateFromDaysRequest(BaseModel):
    """Génération XML pour plusieurs jours de tournage."""
    days: List[str]  # ex: ["2026-01-12"]
    project_name: str
    bin_structure: str = "by_day"
    include_notes: bool = True
    mark_good_clips: bool = True
    # v3.1.0: Options dashboard avancées
    marker_duration_minutes: Optional[float] = None  # Override config si renseigné
    color_clips_by_timecode: bool = True  # Colorer clips selon type timecode
    color_markers_gradient: bool = True  # Gradient blanc→rouge selon rating
    filter_operators: Optional[List[str]] = None  # Filtrer par opérateurs (None = tous)
    # v3.2.0: Résolution et FPS séquence (None = utiliser config 4K UHD @ 25fps)
    sequence_width: Optional[int] = None
    sequence_height: Optional[int] = None
    sequence_timebase: Optional[int] = None
    # v3.2.2: Timeline compacte - séquence commence au premier élément
    compact_timeline: bool = True


# ============================================================
# Startup
# ============================================================

@app.on_event("startup")
async def startup_event():
    """Initialise l'index des médias et les connexions BDD."""
    global media_index, db_manager

    # Créer les répertoires nécessaires
    makedirs_open(XML_OUTPUT_DIR)
    makedirs_open(DATA_DIR)

    # Index des médias local (legacy)
    media_index = MediaIndex(DB_PATH)

    # Connexions aux BDD B1/B2/B3 (lecture seule)
    db_manager = get_db()
    db_status = db_manager.check_databases()
    logger.info(f"Database connections: {db_status}")


# ============================================================
# Endpoints
# ============================================================

@app.get("/health")
@app.get("/api/health")
async def health_check():
    """Healthcheck de la Brique 4 avec état des connexions BDD."""
    stats = media_index.get_statistics() if media_index else {}
    db_status = db_manager.check_databases() if db_manager else {}

    # Vérifier si au moins une BDD externe est accessible
    external_dbs_ok = any(
        db_status.get(key, {}).get("accessible", False)
        for key in ["b1_files_index", "b2_prep_files", "b3_notes"]
    )

    return {
        "status": "healthy",
        "brique": "B4 Edit",
        "version": "1.0.0",
        "timestamp": datetime.now().isoformat(),
        "indexed_clips": stats.get("total_clips", 0),
        "databases": {
            "local_media_index": True,
            "b1_files": db_status.get("b1_files_index", {}).get("accessible", False),
            "b2_proxies": db_status.get("b2_prep_files", {}).get("accessible", False),
            "b3_notes": db_status.get("b3_notes", {}).get("accessible", False),
        },
        "external_dbs_available": external_dbs_ok,
    }


# ============================================================
# Authentification
# ============================================================

@app.get("/api/auth/validate")
async def validate_token_endpoint(token_info: Dict = Depends(verify_token)):
    """
    Valide un token et retourne les informations utilisateur.
    Utilisé par le dashboard pour l'authentification SSO.
    """
    return {
        "valid": True,
        "name": token_info.get("name", "Utilisateur"),
        "role": token_info.get("role", "team"),
        "permissions": token_info.get("permissions", {}),
    }


@app.get("/api/info")
async def get_info():
    """Informations sur la Brique 4"""
    return {
        "name": "Editor Assistant",
        "version": "1.0.0",
        "description": "Génération XML FCP7 et JSX ExtendScript pour Adobe Premiere Pro",
        "paths": {
            "nas_root": NAS_ROOT,
            "xml_output": XML_OUTPUT_DIR,
            "jsx_templates": config.jsx_templates_dir,
            "database": DB_PATH,
        },
        "external_databases": {
            "b1_files": config.b1_files_db,
            "b2_prep": config.b2_prep_db,
            "b3_notes": config.b3_notes_db,
        },
        "supported_formats": [".mov", ".mp4", ".mxf", ".r3d", ".braw", ".avi"],
        "output_formats": {
            "xml": "xmeml v5 (FCP7 XML)",
            "jsx": "ExtendScript pour Adobe Premiere Pro",
        },
    }


# --- Index des médias ---

@app.post("/api/index/folder")
async def index_folder(
    request: IndexFolderRequest,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_index_folders"))
):
    """
    Indexe tous les médias d'un dossier.
    Requiert authentification et permission can_index_folders.
    """
    if not os.path.exists(request.folder_path):
        raise HTTPException(status_code=404, detail=f"Dossier non trouvé: {request.folder_path}")

    report = media_index.index_folder(
        folder_path=request.folder_path,
        extensions=request.extensions,
        default_metadata=request.default_metadata,
    )

    return report


@app.get("/api/index/file")
async def index_single_file(file_path: str, token_info: Dict = Depends(verify_token)):
    """
    Indexe un fichier unique.
    Requiert authentification et permission can_index_folders.
    """
    # SEC: Vérifier la permission
    if not token_info.get("permissions", {}).get("can_index_folders", False):
        raise HTTPException(status_code=403, detail="Permission can_index_folders requise")

    # SEC: Valider que le chemin est dans un répertoire autorisé
    # Le chemin autorisé est défini dans settings.yaml (paths.data_mount)
    allowed_roots = [config.data_mount]
    resolved_path = os.path.realpath(file_path)
    is_allowed = any(
        resolved_path.startswith(os.path.realpath(root) + os.sep)
        for root in allowed_roots if root
    )
    if not is_allowed:
        raise HTTPException(status_code=403, detail="Chemin non autorisé")

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"Fichier non trouvé: {file_path}")

    clip_id = media_index.index_file(file_path)

    if clip_id:
        clip = media_index.get_clip(clip_id)
        return {"success": True, "clip_id": clip_id, "clip": clip}
    else:
        return {"success": False, "error": "Impossible d'extraire les métadonnées"}


@app.post("/api/index/search")
async def search_clips(request: SearchRequest, token_info: Dict = Depends(verify_token)):
    """
    Recherche des clips dans l'index.
    """
    clips = media_index.search(
        name=request.name,
        camera=request.camera,
        day=request.day,
        scene=request.scene,
        good_only=request.good_only,
        limit=request.limit,
    )

    return {"clips": clips, "count": len(clips)}


@app.get("/api/index/clips")
async def get_all_clips(limit: int = 500, token_info: Dict = Depends(verify_token)):
    """
    Retourne tous les clips indexés.
    """
    clips = media_index.search(limit=limit)
    return {"clips": clips, "count": len(clips)}


@app.get("/api/index/clips/{clip_id}")
async def get_clip(clip_id: int, token_info: Dict = Depends(verify_token)):
    """
    Retourne un clip par son ID.
    """
    clip = media_index.get_clip(clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail=f"Clip non trouvé: {clip_id}")
    return clip


@app.put("/api/index/clips/{clip_id}")
async def update_clip(clip_id: int, request: UpdateMetadataRequest, token_info: Dict = Depends(verify_token)):
    """
    Met à jour les métadonnées d'un clip.
    """
    metadata = {k: v for k, v in request.dict().items() if v is not None}

    if not metadata:
        raise HTTPException(status_code=400, detail="Aucune métadonnée à mettre à jour")

    success = media_index.update_clip_metadata(clip_id, metadata)

    if success:
        return {"success": True, "clip": media_index.get_clip(clip_id)}
    else:
        raise HTTPException(status_code=404, detail=f"Clip non trouvé: {clip_id}")


@app.get("/api/index/statistics")
async def get_statistics(token_info: Dict = Depends(verify_token)):
    """
    Retourne les statistiques de l'index.
    """
    return media_index.get_statistics()


# --- Génération XML ---

@app.post("/api/xml/generate")
async def generate_xml(
    request: GenerateXMLRequest,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_generate_xml"))
):
    """
    Génère un fichier XML FCP7 à partir des clips indexés.
    Requiert permission can_generate_xml.
    """
    # Récupérer les clips
    if request.clip_ids:
        clips = [media_index.get_clip(cid) for cid in request.clip_ids]
        clips = [c for c in clips if c]  # Filtrer les None
    else:
        clips = media_index.search(limit=10000)

    if not clips:
        raise HTTPException(status_code=400, detail="Aucun clip à exporter")

    # Créer le générateur
    gen = FCP7XMLGenerator(request.project_name)

    # Créer la structure de bins selon le mode
    if request.bin_structure == "by_day":
        # Grouper par jour
        days = {}
        for clip in clips:
            day = clip.get("day") or "Sans_Date"
            if day not in days:
                days[day] = gen.add_bin(gen.children, day)

        for clip in clips:
            day = clip.get("day") or "Sans_Date"
            _add_clip_to_xml(gen, days[day], clip)

    elif request.bin_structure == "by_camera":
        # Grouper par caméra
        cameras = {}
        for clip in clips:
            camera = clip.get("camera") or "Sans_Camera"
            if camera not in cameras:
                cameras[camera] = gen.add_bin(gen.children, camera)

        for clip in clips:
            camera = clip.get("camera") or "Sans_Camera"
            _add_clip_to_xml(gen, cameras[camera], clip)

    else:
        # Structure plate
        rushes_bin = gen.add_bin(gen.children, "RUSHES")
        for clip in clips:
            _add_clip_to_xml(gen, rushes_bin, clip)

    # Générer le fichier
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{request.project_name}_{timestamp}.xml"
    output_path = os.path.join(XML_OUTPUT_DIR, filename)

    # SEC: Ensure output directory exists
    try:
        makedirs_open(XML_OUTPUT_DIR)
        gen.write(output_path)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Erreur écriture fichier: {e}")

    # Enregistrer dans l'historique
    try:
        media_index.log_export(request.project_name, output_path, len(clips))
    except Exception as e:
        # Log l'erreur mais ne pas échouer - le fichier est déjà généré
        import logging
        logging.warning(f"Failed to log export: {e}")

    return {
        "success": True,
        "project_name": request.project_name,
        "clips_count": len(clips),
        "output_path": output_path,
        "filename": filename,
    }


@app.post("/api/xml/quick-export")
async def quick_export(
    request: QuickExportRequest,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_generate_xml"))
):
    """
    Export rapide : indexe un dossier et génère le XML en une opération.
    Requiert permission can_generate_xml.
    """
    if not os.path.exists(request.folder_path):
        raise HTTPException(status_code=404, detail=f"Dossier non trouvé: {request.folder_path}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{request.project_name}_{timestamp}.xml"
    output_path = os.path.join(XML_OUTPUT_DIR, filename)

    report = generate_project_from_folder(
        folder_path=request.folder_path,
        project_name=request.project_name,
        output_xml=output_path,
    )

    return {
        "success": True,
        "report": report,
        "output_path": output_path,
        "filename": filename,
    }


@app.get("/api/xml/download/{filename}")
async def download_xml(
    filename: str,
    token: Optional[str] = None,
    token_info: Dict = Depends(verify_token_optional)
):
    """
    Télécharge un fichier XML généré.
    Accepte le token via header X-API-Token ou query param ?token=
    """
    # Vérifier authentification (header ou query param)
    if not token_info:
        # Essayer avec le query param
        from auth import get_token_info, get_role_permissions
        if token:
            info = get_token_info(token)
            if info:
                role = info.get('role', 'guest')
                token_info = {"name": info.get('name'), "role": role, "permissions": get_role_permissions(role)}

    if not token_info:
        raise HTTPException(status_code=401, detail="Token API requis")
    # SEC: Sanitize filename to prevent path traversal
    safe_filename = os.path.basename(filename)
    file_path = os.path.join(XML_OUTPUT_DIR, safe_filename)

    # SEC: Verify resolved path is within allowed directory
    resolved_path = os.path.realpath(file_path)
    allowed_dir = os.path.realpath(XML_OUTPUT_DIR)
    if not resolved_path.startswith(allowed_dir + os.sep):
        raise HTTPException(status_code=403, detail="Accès non autorisé")

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"Fichier non trouvé: {safe_filename}")

    return FileResponse(
        file_path,
        media_type="application/xml",
        filename=filename,
    )


@app.get("/api/xml/preview")
async def preview_xml(project_name: str, clip_ids: str = "", token_info: Dict = Depends(verify_token)):
    """
    Prévisualise le XML qui serait généré (retourne le contenu sans fichier).
    """
    # Parser clip_ids
    ids = [int(x) for x in clip_ids.split(",") if x.strip().isdigit()] if clip_ids else []

    if ids:
        clips = [media_index.get_clip(cid) for cid in ids]
        clips = [c for c in clips if c]
    else:
        clips = media_index.search(limit=100)

    if not clips:
        raise HTTPException(status_code=400, detail="Aucun clip")

    gen = FCP7XMLGenerator(project_name)
    rushes_bin = gen.add_bin(gen.children, "RUSHES")

    for clip in clips:
        _add_clip_to_xml(gen, rushes_bin, clip)

    xml_content = gen.to_string()

    return Response(content=xml_content, media_type="application/xml")


@app.get("/api/xml/history")
async def get_export_history(limit: int = 20, token_info: Dict = Depends(verify_token)):
    """
    Retourne l'historique des exports XML.
    """
    history = media_index.get_export_history(limit=limit)
    return {"exports": history}


# --- Utilitaires ---

def _add_clip_to_xml(gen: FCP7XMLGenerator, parent, clip: Dict):
    """Ajoute un clip de la base de données au XML."""
    metadata = {}
    if clip.get("scene"):
        metadata["scene"] = clip["scene"]
    if clip.get("shot"):
        metadata["shot"] = clip["shot"]
    if clip.get("note"):
        metadata["note"] = clip["note"]
    if clip.get("good"):
        metadata["good"] = clip["good"]

    gen.add_clip(
        parent=parent,
        name=clip["name"],
        path=clip["path"],
        duration_frames=clip.get("duration_frames") or 1,
        timebase=clip.get("timebase") or 24,
        ntsc=clip.get("ntsc") or False,
        timecode=clip.get("timecode") or "00:00:00:00",
        metadata=metadata if metadata else None,
        label_color=clip.get("label_color"),
    )


@app.get("/api/media/info")
async def get_media_info_endpoint(file_path: str, token_info: Dict = Depends(verify_token)):
    """
    Extrait les métadonnées d'un fichier média via FFprobe.
    """
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"Fichier non trouvé: {file_path}")

    info = get_media_info(file_path)
    if info:
        return {
            "duration_seconds": info.duration_seconds,
            "duration_frames": info.duration_frames,
            "width": info.width,
            "height": info.height,
            "fps": info.fps,
            "timebase": info.timebase,
            "ntsc": info.ntsc,
            "timecode": info.timecode,
            "audio_channels": info.audio_channels,
        }
    else:
        raise HTTPException(status_code=400, detail="Impossible d'extraire les métadonnées")


# ============================================================
# Endpoints B1/B2/B3 (lecture seule)
# ============================================================

@app.get("/api/databases/status")
async def get_databases_status(token_info: Dict = Depends(verify_token)):
    """Retourne le statut détaillé des connexions aux BDD externes."""
    if not db_manager:
        raise HTTPException(status_code=503, detail="Database manager not initialized")

    return db_manager.check_databases()


@app.get("/api/b1/files")
async def get_b1_files(
    task_id: Optional[int] = None,
    limit: int = 100,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_access_b1_data"))
):
    """
    Récupère les fichiers de B1 Backup.
    Requiert permission can_access_b1_data.

    Args:
        task_id: Filtrer par ID de tâche (optionnel)
        limit: Nombre max de résultats
    """
    if not db_manager:
        raise HTTPException(status_code=503, detail="Database manager not initialized")

    files = db_manager.get_b1_files(task_id)
    return {"files": files[:limit], "count": len(files)}


@app.get("/api/b2/proxies")
async def get_b2_proxies(
    task_id: Optional[int] = None,
    limit: int = 100,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_access_b2_data"))
):
    """
    Récupère les proxies de B2 Prep.
    Requiert permission can_access_b2_data.

    Args:
        task_id: Filtrer par ID de tâche (optionnel)
        limit: Nombre max de résultats
    """
    if not db_manager:
        raise HTTPException(status_code=503, detail="Database manager not initialized")

    proxies = db_manager.get_b2_proxies(task_id)
    return {"proxies": proxies[:limit], "count": len(proxies)}


@app.get("/api/b3/notes")
async def get_b3_notes(
    day: Optional[str] = None,
    camera: Optional[str] = None,
    limit: int = 100,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_access_b3_data"))
):
    """
    Récupère les notes de B3 Notes.
    Requiert permission can_access_b3_data.

    Args:
        day: Filtrer par jour (ex: "J01")
        camera: Filtrer par caméra (ex: "A")
        limit: Nombre max de résultats
    """
    if not db_manager:
        raise HTTPException(status_code=503, detail="Database manager not initialized")

    notes = db_manager.get_b3_notes(day=day, camera=camera)
    return {"notes": notes[:limit], "count": len(notes)}


# ============================================================
# Endpoints XML Generation (Phase 1)
# ============================================================

@app.post("/api/xml/generate-from-task")
async def generate_xml_from_task(
    request: GenerateFromTaskRequest,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_generate_xml"))
):
    """
    Génère un projet XML FCP7 à partir d'une tâche B1.
    Requiert permission can_generate_xml.

    Récupère automatiquement:
    - Fichiers depuis B1 Backup
    - Proxies depuis B2 Prep
    - Notes/métadonnées depuis B3 Notes

    Structure le projet par jour, caméra, ou les deux.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{request.project_name}_{timestamp}.xml"
    output_path = os.path.join(XML_OUTPUT_DIR, filename)

    options = ProjectGenerationOptions(
        bin_structure=request.bin_structure,
        include_notes=request.include_notes,
        mark_good_clips=request.mark_good_clips,
        good_clip_color=request.good_clip_color,
    )

    report = generate_project_from_task(
        task_id=request.task_id,
        project_name=request.project_name,
        output_path=output_path,
        options=options
    )

    if report.errors and report.clips_added == 0:
        raise HTTPException(
            status_code=400,
            detail={"message": "Generation failed", "errors": report.errors}
        )

    return {
        "success": True,
        "project_name": report.project_name,
        "output_path": report.output_path,
        "filename": filename,
        "stats": {
            "clips_total": report.clips_total,
            "clips_added": report.clips_added,
            "clips_failed": report.clips_failed,
            "days_count": report.days_count,
            "cameras_count": report.cameras_count,
            "proxies_found": report.proxies_found,
            "notes_attached": report.notes_attached,
            "generation_time_ms": report.generation_time_ms,
            # v3.2.0: Métriques notes B3
            "notes_total": report.notes_total,
            "notes_matched": report.notes_matched,
            "notes_orphan_time": report.notes_orphan_time,
            "notes_orphan_camera": report.notes_orphan_camera,
            "notes_ignored": report.notes_ignored,
        },
        "errors": report.errors,
        "warnings": report.warnings,
    }


@app.post("/api/xml/generate-from-days")
async def generate_xml_from_days(
    request: GenerateFromDaysRequest,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_generate_xml"))
):
    """
    Génère un projet XML FCP7 pour plusieurs jours de tournage.
    Requiert permission can_generate_xml.

    Utilise les notes B3 pour identifier les clips de chaque jour.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{request.project_name}_{timestamp}.xml"
    output_path = os.path.join(XML_OUTPUT_DIR, filename)

    # v3.1.0: Options étendues avec paramètres dashboard
    # v3.2.0: Ajout résolution et FPS séquence
    # v3.2.2: Ajout compact_timeline
    options_kwargs = {
        "bin_structure": request.bin_structure,
        "include_notes": request.include_notes,
        "mark_good_clips": request.mark_good_clips,
        "marker_duration_minutes": request.marker_duration_minutes,
        "color_clips_by_timecode": request.color_clips_by_timecode,
        "color_markers_gradient": request.color_markers_gradient,
        "filter_operators": request.filter_operators,
        "compact_timeline": request.compact_timeline,
    }
    # v3.2.0: Ajouter résolution/fps seulement si spécifiés (sinon utiliser config)
    if request.sequence_width is not None:
        options_kwargs["sequence_width"] = request.sequence_width
    if request.sequence_height is not None:
        options_kwargs["sequence_height"] = request.sequence_height
    if request.sequence_timebase is not None:
        options_kwargs["default_timebase"] = request.sequence_timebase

    options = ProjectGenerationOptions(**options_kwargs)

    logger.info(f"[XML] Generating project for days={request.days}, project={request.project_name}, options={options}")

    report = generate_project_from_days(
        days=request.days,
        project_name=request.project_name,
        output_path=output_path,
        options=options
    )

    if report.errors and report.clips_added == 0:
        logger.warning(f"[XML] Generation failed for days={request.days}: {report.errors}")
        raise HTTPException(
            status_code=400,
            detail={"message": "Generation failed", "errors": report.errors}
        )

    logger.info(f"[XML] Generated {report.clips_added} clips for project {request.project_name}")

    return {
        "success": True,
        "project_name": report.project_name,
        "output_path": report.output_path,
        "filename": filename,
        "days_requested": request.days,
        "stats": {
            "clips_total": report.clips_total,
            "clips_added": report.clips_added,
            "days_count": report.days_count,
            "cameras_count": report.cameras_count,
            "notes_attached": report.notes_attached,
            "generation_time_ms": report.generation_time_ms,
            # v3.2.0: Métriques notes B3
            "notes_total": report.notes_total,
            "notes_matched": report.notes_matched,
            "notes_orphan_time": report.notes_orphan_time,
            "notes_orphan_camera": report.notes_orphan_camera,
            "notes_ignored": report.notes_ignored,
        },
        "errors": report.errors,
    }


@app.get("/api/xml/available-days")
async def get_xml_available_days(token_info: Dict = Depends(verify_token)):
    """
    Retourne la liste des jours de tournage disponibles.

    Utile pour construire un sélecteur dans le dashboard.
    """
    days = get_available_days()
    return {"days": days, "count": len(days)}


@app.get("/api/xml/available-cameras")
async def get_xml_available_cameras(token_info: Dict = Depends(verify_token)):
    """
    Retourne la liste des caméras disponibles.

    Utile pour filtrer par caméra dans le dashboard.
    """
    cameras = get_available_cameras()
    return {"cameras": cameras, "count": len(cameras)}


# ============================================================
# Endpoints JSX Generation (Phase 2)
# ============================================================

class GenerateJSXRequest(BaseModel):
    """Génération JSX à partir d'une tâche B1."""
    task_id: int
    project_name: str
    include_proxies: bool = True
    include_ltc_mute: bool = True
    include_color_info: bool = True


class GenerateJSXFromDaysRequest(BaseModel):
    """Génération JSX pour plusieurs jours."""
    days: List[str]
    project_name: str
    include_proxies: bool = True
    include_ltc_mute: bool = True


@app.post("/api/jsx/generate-from-task")
async def generate_jsx_from_task_endpoint(
    request: GenerateJSXRequest,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_generate_jsx"))
):
    """
    Génère un script JSX post-import à partir d'une tâche B1.
    Requiert permission can_generate_jsx.

    Le script inclut:
    - Attachement automatique des proxies
    - Mute des pistes audio LTC
    - Instructions pour application LUTs

    Usage dans Premiere:
    1. Importer le XML du projet
    2. File > Scripts > Run Script... > le fichier .jsx généré
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{request.project_name}_{timestamp}_PostImport.jsx"
    output_path = os.path.join(XML_OUTPUT_DIR, filename)

    options = JSXGenerationOptions(
        include_proxies=request.include_proxies,
        include_ltc_mute=request.include_ltc_mute,
        include_color_info=request.include_color_info,
    )

    reports = generate_jsx_for_task(
        task_id=request.task_id,
        project_name=request.project_name,
        output_dir=XML_OUTPUT_DIR,
        options=options
    )

    master_report = reports.get("master")
    if not master_report:
        raise HTTPException(
            status_code=500,
            detail="Failed to generate JSX script"
        )

    if master_report.errors:
        raise HTTPException(
            status_code=400,
            detail={"message": "Generation failed", "errors": master_report.errors}
        )

    return {
        "success": True,
        "project_name": request.project_name,
        "output_path": master_report.output_path,
        "filename": os.path.basename(master_report.output_path),
        "stats": {
            "proxy_count": master_report.proxy_count,
            "ltc_clips_count": master_report.ltc_clips_count,
            "color_profiles_count": master_report.color_profiles_count,
            "generation_time_ms": master_report.generation_time_ms,
        },
        "errors": master_report.errors,
    }


@app.post("/api/jsx/generate-master")
async def generate_jsx_master(
    project_name: str,
    day: Optional[str] = None,
    include_proxies: bool = True,
    include_ltc_mute: bool = True,
    include_color_info: bool = True,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_generate_jsx"))
):
    """
    Génère un script JSX maître avec les données actuelles.
    Requiert permission can_generate_jsx.

    Version simplifiée pour tests sans task_id.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{project_name}_{timestamp}_PostImport.jsx"
    output_path = os.path.join(XML_OUTPUT_DIR, filename)

    gen = JSXGenerator()

    # Récupérer les profils couleur par défaut
    color_profiles = get_color_profiles_from_b2() if include_color_info else []

    report = gen.generate_master_script(
        project_name=project_name,
        output_path=output_path,
        day=day,
        proxy_mappings=[],  # Pas de proxies sans task_id
        ltc_clips=[],       # Pas de LTC sans task_id
        color_profiles=color_profiles
    )

    if report.errors:
        raise HTTPException(
            status_code=400,
            detail={"message": "Generation failed", "errors": report.errors}
        )

    return {
        "success": True,
        "project_name": project_name,
        "output_path": output_path,
        "filename": filename,
        "stats": {
            "proxy_count": report.proxy_count,
            "ltc_clips_count": report.ltc_clips_count,
            "color_profiles_count": report.color_profiles_count,
            "generation_time_ms": report.generation_time_ms,
        },
    }


@app.get("/api/jsx/color-profiles")
async def get_color_profiles(token_info: Dict = Depends(verify_token)):
    """
    Retourne les profils colorimétriques disponibles.

    Utile pour configurer les presets Lumetri correspondants.
    """
    profiles = get_color_profiles_from_b2()
    return {
        "profiles": [
            {
                "bin_name": p.bin_name,
                "preset_name": p.preset_name,
                "color_space": p.color_space,
                "lut_file": p.lut_file
            }
            for p in profiles
        ],
        "count": len(profiles)
    }


@app.get("/api/jsx/download/{filename}")
async def download_jsx(
    filename: str,
    token: Optional[str] = None,
    token_info: Dict = Depends(verify_token_optional)
):
    """
    Télécharge un fichier JSX généré.
    Accepte le token via header X-API-Token ou query param ?token=
    """
    # Vérifier authentification (header ou query param)
    if not token_info:
        from auth import get_token_info, get_role_permissions
        if token:
            info = get_token_info(token)
            if info:
                role = info.get('role', 'guest')
                token_info = {"name": info.get('name'), "role": role, "permissions": get_role_permissions(role)}

    if not token_info:
        raise HTTPException(status_code=401, detail="Token API requis")
    # SEC: Sanitize filename to prevent path traversal
    safe_filename = os.path.basename(filename)
    if not safe_filename.endswith('.jsx'):
        raise HTTPException(status_code=400, detail="Invalid file type")

    file_path = os.path.join(JSX_OUTPUT_DIR, safe_filename)

    # SEC: Verify resolved path is within allowed directory
    resolved_path = os.path.realpath(file_path)
    allowed_dir = os.path.realpath(JSX_OUTPUT_DIR)
    if not resolved_path.startswith(allowed_dir + os.sep):
        raise HTTPException(status_code=403, detail="Accès non autorisé")

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"Fichier non trouvé: {safe_filename}")

    return FileResponse(
        file_path,
        media_type="application/javascript",
        filename=safe_filename,
    )


# ============================================================
# Endpoints Markers (Phase 3)
# ============================================================

@app.get("/api/markers/summary")
async def get_markers_summary_endpoint(
    day: Optional[str] = None,
    camera: Optional[str] = None,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_view_markers"))
):
    """
    Retourne un résumé des marqueurs disponibles.
    Requiert permission can_view_markers.

    Statistiques par rating, opérateur, caméra.
    """
    summary = get_markers_summary(day=day, camera=camera)
    return summary


@app.get("/api/markers/by-day/{day}")
async def get_markers_by_day(
    day: str,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_view_markers"))
):
    """
    Récupère les marqueurs pour un jour de tournage.
    Requiert permission can_view_markers.

    Les notes B3 sont converties au format marqueur O-GMIT:
    [★★★][CADREUR][MULTI?] #NUMÉROS - Description
    """
    markers = get_markers_for_day(day)

    return {
        "day": day,
        "markers": [
            {
                "name": m.name,
                "comment": m.comment,
                "rating": m.rating,
                "operator": m.operator,
                "camera": m.camera,
                "competitors": m.competitors,
                "in_frame": m.in_frame,
            }
            for m in markers
        ],
        "count": len(markers)
    }


@app.get("/api/markers/by-camera/{camera}")
async def get_markers_by_camera(
    camera: str,
    day: Optional[str] = None,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_view_markers"))
):
    """
    Récupère les marqueurs pour une caméra.
    Requiert permission can_view_markers.

    Optionnellement filtré par jour.
    """
    markers = get_markers_for_camera(camera, day=day)

    return {
        "camera": camera,
        "day": day,
        "markers": [
            {
                "name": m.name,
                "comment": m.comment,
                "rating": m.rating,
                "operator": m.operator,
                "in_frame": m.in_frame,
            }
            for m in markers
        ],
        "count": len(markers)
    }


@app.get("/api/markers/preview")
async def preview_markers(
    day: Optional[str] = None,
    camera: Optional[str] = None,
    limit: int = 10,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_permission("can_view_markers"))
):
    """
    Prévisualise les marqueurs qui seraient générés.
    Requiert permission can_view_markers.

    Utile pour vérifier le format avant génération XML.
    """
    options = MarkerConversionOptions()

    if day:
        markers = get_markers_for_day(day, options)
    elif camera:
        markers = get_markers_for_camera(camera, options=options)
    else:
        # Récupérer quelques notes de test
        notes = db_manager.get_b3_notes() if db_manager else []
        markers = notes_to_markers(notes[:limit], options)

    return {
        "preview": [
            {
                "name": m.name,
                "comment": m.comment[:100] + "..." if len(m.comment) > 100 else m.comment,
                "rating": m.rating,
            }
            for m in markers[:limit]
        ],
        "total_available": len(markers),
        "filters": {"day": day, "camera": camera}
    }


# ============================================================
# Endpoints Files (Phase 4)
# ============================================================

def _scan_output_directory(directory: str, file_type: str, files: list) -> None:
    """
    Scanne un dossier pour y trouver les fichiers du type spécifié.

    Args:
        directory: Chemin du dossier à scanner
        file_type: Type de fichier ('xml' ou 'jsx')
        files: Liste où ajouter les fichiers trouvés
    """
    if not directory or not os.path.exists(directory):
        return

    extension = f".{file_type}"
    for filename in os.listdir(directory):
        if not filename.endswith(extension):
            continue

        file_path = os.path.join(directory, filename)
        if not os.path.isfile(file_path):
            continue

        stat = os.stat(file_path)
        files.append({
            "filename": filename,
            "type": file_type,
            "size_bytes": stat.st_size,
            "created_at": datetime.fromtimestamp(stat.st_ctime).isoformat(),
            "directory": directory,  # Pour le téléchargement
        })


@app.get("/api/files/list")
async def list_generated_files(token_info: Dict = Depends(verify_token)):
    """
    Liste tous les fichiers générés (XML et JSX).

    Scanne les deux dossiers de sortie configurés:
    - XML_OUTPUT_DIR pour les fichiers .xml
    - JSX_OUTPUT_DIR pour les fichiers .jsx

    Retourne les fichiers avec métadonnées triés par date décroissante.
    """
    files = []

    # Scanner le dossier XML
    _scan_output_directory(XML_OUTPUT_DIR, "xml", files)

    # Scanner le dossier JSX
    _scan_output_directory(JSX_OUTPUT_DIR, "jsx", files)

    # Trier par date de création décroissante
    files.sort(key=lambda x: x["created_at"], reverse=True)

    logger.info(f"Liste fichiers: {len(files)} trouvés (XML: {XML_OUTPUT_DIR}, JSX: {JSX_OUTPUT_DIR})")

    return {"files": files, "count": len(files)}


@app.delete("/api/files/{filename}")
async def delete_generated_file(
    filename: str,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_admin())
):
    """
    Supprime un fichier généré (XML ou JSX).
    Requiert rôle admin.
    Cherche dans le dossier approprié selon l'extension du fichier.
    """
    # SEC: Sanitize filename to prevent path traversal
    safe_filename = os.path.basename(filename)

    # Déterminer le dossier selon l'extension
    if safe_filename.endswith('.xml'):
        output_dir = XML_OUTPUT_DIR
    elif safe_filename.endswith('.jsx'):
        output_dir = JSX_OUTPUT_DIR
    else:
        raise HTTPException(status_code=400, detail="Type de fichier non supporté")

    file_path = os.path.join(output_dir, safe_filename)

    # SEC: Verify resolved path is within allowed directory
    resolved_path = os.path.realpath(file_path)
    allowed_dir = os.path.realpath(output_dir)
    if not resolved_path.startswith(allowed_dir + os.sep):
        raise HTTPException(status_code=403, detail="Accès non autorisé")

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"Fichier non trouvé: {safe_filename}")

    try:
        os.remove(file_path)
        return {"success": True, "message": f"Fichier {safe_filename} supprimé"}
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Erreur suppression: {e}")


# ============================================================
# System Stats (v1.1.0 - Stats Unraid partagées)
# ============================================================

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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9004)
