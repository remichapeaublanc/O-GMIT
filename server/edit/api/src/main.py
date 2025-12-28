"""
O-GMIT Brique 4 - Editor Assistant API
=======================================
Génération XML FCP7 pour Adobe Premiere Pro.

Port: 9004
Version: 0.1.0
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime
import os
import tempfile

from xml_generator import FCP7XMLGenerator, generate_project_from_folder, get_media_info
from media_index import MediaIndex


app = FastAPI(
    title="O-GMIT Brique 4 - Editor Assistant",
    description="Génération XML FCP7 pour Adobe Premiere Pro",
    version="0.1.0"
)

# CORS - Origines autorisées (dashboard B4, API locale)
CORS_ORIGINS = [
    "http://localhost:8504",       # Dashboard B4 local
    "http://127.0.0.1:8504",       # Dashboard B4 local
    "http://192.168.1.200:8504",   # Dashboard B4 NAS
    "http://ogmit-edit-dash",      # Dashboard B4 Docker interne
    "http://ogmit-edit-dash:80",   # Dashboard B4 Docker interne
    "http://localhost:9004",       # API elle-même (dev)
    "http://192.168.1.200:9004",   # API NAS
]

# En dev, ajouter wildcard si variable d'environnement
if os.environ.get("CORS_ALLOW_ALL", "").lower() == "true":
    CORS_ORIGINS = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Token", "Authorization"],
)

# Configuration
NAS_ROOT = os.getenv("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")
DATA_DIR = os.getenv("DATA_DIR", "/app/data")
XML_OUTPUT_DIR = os.path.join(NAS_ROOT, "XML_Exports")
DB_PATH = os.path.join(DATA_DIR, "media_index_brique4.db")

# Index des médias
media_index: Optional[MediaIndex] = None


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


# ============================================================
# Startup
# ============================================================

@app.on_event("startup")
async def startup_event():
    """Initialise l'index des médias."""
    global media_index
    os.makedirs(XML_OUTPUT_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)
    media_index = MediaIndex(DB_PATH)


# ============================================================
# Endpoints
# ============================================================

@app.get("/health")
async def health_check():
    """Healthcheck de la Brique 4"""
    stats = media_index.get_statistics() if media_index else {}
    return {
        "status": "healthy",
        "service": "editor-assistant",
        "version": "0.1.0",
        "indexed_clips": stats.get("total_clips", 0),
    }


@app.get("/api/info")
async def get_info():
    """Informations sur la Brique 4"""
    return {
        "name": "Editor Assistant",
        "version": "0.1.0",
        "description": "Génération XML FCP7 pour Adobe Premiere Pro",
        "paths": {
            "nas_root": NAS_ROOT,
            "xml_output": XML_OUTPUT_DIR,
            "database": DB_PATH,
        },
        "supported_formats": [".mov", ".mp4", ".mxf", ".r3d", ".braw", ".avi"],
        "output_format": "xmeml v5 (FCP7 XML)",
    }


# --- Index des médias ---

@app.post("/api/index/folder")
async def index_folder(request: IndexFolderRequest):
    """
    Indexe tous les médias d'un dossier.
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
async def index_single_file(file_path: str):
    """
    Indexe un fichier unique.
    """
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"Fichier non trouvé: {file_path}")

    clip_id = media_index.index_file(file_path)

    if clip_id:
        clip = media_index.get_clip(clip_id)
        return {"success": True, "clip_id": clip_id, "clip": clip}
    else:
        return {"success": False, "error": "Impossible d'extraire les métadonnées"}


@app.post("/api/index/search")
async def search_clips(request: SearchRequest):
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
async def get_all_clips(limit: int = 500):
    """
    Retourne tous les clips indexés.
    """
    clips = media_index.search(limit=limit)
    return {"clips": clips, "count": len(clips)}


@app.get("/api/index/clips/{clip_id}")
async def get_clip(clip_id: int):
    """
    Retourne un clip par son ID.
    """
    clip = media_index.get_clip(clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail=f"Clip non trouvé: {clip_id}")
    return clip


@app.put("/api/index/clips/{clip_id}")
async def update_clip(clip_id: int, request: UpdateMetadataRequest):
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
async def get_statistics():
    """
    Retourne les statistiques de l'index.
    """
    return media_index.get_statistics()


# --- Génération XML ---

@app.post("/api/xml/generate")
async def generate_xml(request: GenerateXMLRequest):
    """
    Génère un fichier XML FCP7 à partir des clips indexés.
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
        os.makedirs(XML_OUTPUT_DIR, exist_ok=True)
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
async def quick_export(request: QuickExportRequest):
    """
    Export rapide : indexe un dossier et génère le XML en une opération.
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
async def download_xml(filename: str):
    """
    Télécharge un fichier XML généré.
    """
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
async def preview_xml(project_name: str, clip_ids: str = ""):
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
async def get_export_history(limit: int = 20):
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
async def get_media_info_endpoint(file_path: str):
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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9004)
