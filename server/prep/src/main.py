"""
O-GMIT Brique 2 - Rushes Preparation API
=========================================
Filtrage, organisation et génération de proxies.

Port: 9002
Version: 0.1.0
"""

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime
import os

from filter_rules import (
    identify_source,
    scan_and_filter,
    classify_file,
    FILTER_RULES,
    FileCategory,
)
from organizer import (
    create_organized_structure,
    organize_multiple_cards,
    generate_manifest,
)
from proxy_factory import (
    ProxyFactory,
    ProxyJob,
    ProxyStatus,
    check_qsv_available,
)


app = FastAPI(
    title="O-GMIT Brique 2 - Rushes Preparation",
    description="Filtrage multi-fabricants, organisation et génération de proxies",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuration
NAS_ROOT = os.getenv("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")
PROXY_OUTPUT_DIR = os.path.join(NAS_ROOT, "Proxies")
ORGANIZED_ROOT = os.path.join(NAS_ROOT, "Organized")

# Instance globale du Proxy Factory
proxy_factory: Optional[ProxyFactory] = None


# ============================================================
# Modèles Pydantic
# ============================================================

class ScanRequest(BaseModel):
    path: str
    include_proxies: bool = False


class OrganizeRequest(BaseModel):
    source_path: str
    cadreur: str
    camera: str
    use_symlinks: bool = True
    date_override: Optional[str] = None


class OrganizeMultipleRequest(BaseModel):
    cards: List[Dict]
    use_symlinks: bool = True


class ProxyRequest(BaseModel):
    input_path: str
    job_id: Optional[str] = None


class BatchProxyRequest(BaseModel):
    input_paths: List[str]


# ============================================================
# Endpoints
# ============================================================

@app.get("/health")
async def health_check():
    """Healthcheck de la Brique 2"""
    qsv_available = check_qsv_available()
    return {
        "status": "healthy",
        "service": "preparation",
        "version": "0.1.0",
        "features": {
            "qsv_available": qsv_available,
            "proxy_factory_running": proxy_factory is not None and proxy_factory._running,
        }
    }


@app.get("/api/info")
async def get_info():
    """Informations sur la Brique 2"""
    return {
        "name": "Rushes Preparation",
        "version": "0.1.0",
        "description": "Filtrage, organisation et génération de proxies",
        "supported_manufacturers": list(FILTER_RULES.keys()),
        "paths": {
            "nas_root": NAS_ROOT,
            "proxy_output": PROXY_OUTPUT_DIR,
            "organized_root": ORGANIZED_ROOT,
        }
    }


# --- Filtrage ---

@app.post("/api/filter/identify")
async def identify_manufacturer(request: ScanRequest):
    """
    Identifie le fabricant d'une carte/volume.

    Retourne le type de source et les règles applicables.
    """
    if not os.path.exists(request.path):
        raise HTTPException(status_code=404, detail=f"Chemin non trouvé: {request.path}")

    source_type = identify_source(request.path)
    rules = FILTER_RULES.get(source_type, FILTER_RULES["UNKNOWN"])

    return {
        "path": request.path,
        "source_type": source_type,
        "rules": {
            "master_extensions": rules.master_ext,
            "symbiote_extensions": rules.symbiote_ext,
            "proxy_extensions": rules.proxy_ext,
            "ignore_extensions": rules.ignore_ext,
            "preserve_structure": rules.preserve_structure,
            "rename_allowed": rules.rename_allowed,
        }
    }


@app.post("/api/filter/scan")
async def scan_volume(request: ScanRequest):
    """
    Scan complet d'un volume avec classification des fichiers.

    Retourne la liste des masters, symbiotes, proxies et parasites.
    """
    if not os.path.exists(request.path):
        raise HTTPException(status_code=404, detail=f"Chemin non trouvé: {request.path}")

    result = scan_and_filter(request.path, include_proxies=request.include_proxies)

    # Ajouter des statistiques formatées
    total_mb = result["stats"]["masters_size_bytes"] / (1024 * 1024)
    result["stats"]["masters_size_formatted"] = f"{total_mb:.2f} MB"

    return result


@app.get("/api/filter/classify")
async def classify_single_file(file_path: str, source_type: str = "UNKNOWN"):
    """
    Classifie un fichier unique selon les règles du fabricant.
    """
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"Fichier non trouvé: {file_path}")

    category = classify_file(file_path, source_type)

    return {
        "file_path": file_path,
        "source_type": source_type,
        "category": category.value,
        "action": "COPY" if category in [FileCategory.MASTER, FileCategory.SYMBIOTE] else "SKIP",
    }


# --- Organisation ---

@app.post("/api/organize")
async def organize_card(request: OrganizeRequest):
    """
    Organise une carte/volume en structure YYYY-MM-DD/Cadreur/Camera.
    """
    if not os.path.exists(request.source_path):
        raise HTTPException(status_code=404, detail=f"Chemin non trouvé: {request.source_path}")

    report = create_organized_structure(
        source_path=request.source_path,
        destination_base=ORGANIZED_ROOT,
        cadreur=request.cadreur,
        camera=request.camera,
        use_symlinks=request.use_symlinks,
        date_override=request.date_override,
    )

    return report


@app.post("/api/organize/batch")
async def organize_multiple(request: OrganizeMultipleRequest):
    """
    Organise plusieurs cartes en une seule opération.
    """
    for card in request.cards:
        if not os.path.exists(card.get("source_path", "")):
            raise HTTPException(status_code=404, detail=f"Chemin non trouvé: {card.get('source_path')}")

    reports = organize_multiple_cards(
        cards=request.cards,
        destination_base=ORGANIZED_ROOT,
        use_symlinks=request.use_symlinks,
    )

    return {"reports": reports, "total_cards": len(reports)}


@app.get("/api/organize/manifest")
async def get_manifest():
    """
    Génère le manifeste des rushes organisés.
    """
    if not os.path.exists(ORGANIZED_ROOT):
        raise HTTPException(status_code=404, detail="Aucun rush organisé trouvé")

    manifest = generate_manifest(ORGANIZED_ROOT)
    return manifest


# --- Proxy Factory ---

@app.on_event("startup")
async def startup_event():
    """Démarre le Proxy Factory au lancement"""
    global proxy_factory
    os.makedirs(PROXY_OUTPUT_DIR, exist_ok=True)
    proxy_factory = ProxyFactory(
        output_dir=PROXY_OUTPUT_DIR,
        max_workers=2,  # 2 jobs parallèles par défaut
        use_qsv=check_qsv_available(),
    )
    proxy_factory.start()


@app.on_event("shutdown")
async def shutdown_event():
    """Arrête le Proxy Factory proprement"""
    global proxy_factory
    if proxy_factory:
        proxy_factory.stop()


@app.post("/api/proxy/create")
async def create_proxy(request: ProxyRequest):
    """
    Ajoute un fichier à la queue de transcodage proxy.
    """
    if not os.path.exists(request.input_path):
        raise HTTPException(status_code=404, detail=f"Fichier non trouvé: {request.input_path}")

    if proxy_factory is None:
        raise HTTPException(status_code=503, detail="Proxy Factory non démarré")

    job = proxy_factory.add_job(request.input_path, request.job_id)

    return {
        "job_id": job.id,
        "status": job.status.value,
        "input_path": job.input_path,
        "output_path": job.output_path,
        "queue_position": proxy_factory.job_queue.qsize(),
    }


@app.post("/api/proxy/batch")
async def create_batch_proxies(request: BatchProxyRequest):
    """
    Ajoute plusieurs fichiers à la queue de transcodage.
    """
    if proxy_factory is None:
        raise HTTPException(status_code=503, detail="Proxy Factory non démarré")

    jobs = []
    for path in request.input_paths:
        if os.path.exists(path):
            job = proxy_factory.add_job(path)
            jobs.append({
                "job_id": job.id,
                "input_path": job.input_path,
                "status": job.status.value,
            })

    return {
        "jobs_created": len(jobs),
        "jobs": jobs,
        "queue_size": proxy_factory.job_queue.qsize(),
    }


@app.get("/api/proxy/status")
async def get_proxy_status():
    """
    Retourne le statut global du Proxy Factory.
    """
    if proxy_factory is None:
        raise HTTPException(status_code=503, detail="Proxy Factory non démarré")

    return proxy_factory.get_queue_status()


@app.get("/api/proxy/jobs")
async def get_all_proxy_jobs():
    """
    Retourne tous les jobs de proxy.
    """
    if proxy_factory is None:
        raise HTTPException(status_code=503, detail="Proxy Factory non démarré")

    jobs = proxy_factory.get_all_jobs()
    return {
        "jobs": [
            {
                "id": j.id,
                "status": j.status.value,
                "progress_percent": j.progress_percent,
                "fps": j.fps,
                "eta_seconds": j.eta_seconds,
                "input_path": j.input_path,
                "output_path": j.output_path,
                "error_message": j.error_message,
                "started_at": j.started_at,
                "completed_at": j.completed_at,
            }
            for j in jobs
        ]
    }


@app.get("/api/proxy/jobs/{job_id}")
async def get_proxy_job(job_id: str):
    """
    Retourne un job de proxy spécifique.
    """
    if proxy_factory is None:
        raise HTTPException(status_code=503, detail="Proxy Factory non démarré")

    job = proxy_factory.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job non trouvé: {job_id}")

    return {
        "id": job.id,
        "status": job.status.value,
        "progress_percent": job.progress_percent,
        "fps": job.fps,
        "eta_seconds": job.eta_seconds,
        "input_path": job.input_path,
        "output_path": job.output_path,
        "error_message": job.error_message,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9001)
