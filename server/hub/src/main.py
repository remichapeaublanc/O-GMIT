"""
O-GMIT Control Center - Brique 0
================================
Monitoring unifié de toutes les briques O-GMIT et santé du NAS.

Port: 8000

Fonctionnalités:
- Vue d'ensemble de toutes les briques
- Statut des containers Docker
- Métriques système (CPU, RAM, Stockage)
- Alertes et notifications
"""

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, Response
import httpx
import asyncio
from datetime import datetime
from typing import Optional, Dict
import os

# v12.6: Configuration centralisée via network_config.py (plus de yaml hardcodé)
# v13.0: CORS dynamiques depuis network.yaml (multi-interface Unraid)
from network_config import (
    get_nas_ip,
    get_port,
    get_local_url,
    get_container_name,
    get_cors_origins
)

# v12.7: Authentification par token
from auth import verify_token, get_token_info

# v13.1: Version unique pour cohérence (header, health, footer)
VERSION = "0.5.0"

# v12.6: Timeout health check (pourrait venir de constants.yaml si nécessaire)
HEALTH_CHECK_TIMEOUT = 5.0

app = FastAPI(
    title="O-GMIT Control Center",
    description="Monitoring unifié des briques O-GMIT",
    version=VERSION
)

# CORS - Origines autorisées (dynamiques depuis network.yaml)
# v13.0: Support multi-interface Unraid (Thunderbolt, WiFi, Ethernet)
CORS_ORIGINS = get_cors_origins()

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

# v12.6: IP du NAS depuis network_config.py (charge network.yaml centralisé)
NAS_HOST = get_nas_ip()

# v12.6: Configuration des modules - ports dynamiques depuis network.yaml
# Ordre d'affichage: Upload Web (PWA) en premier, puis Backup, etc.
MODULES = [
    {
        "id": "upload-web",
        "name": "Upload Web",
        "description": "Interface web pour lancer des transferts",
        "api_url": f"http://{get_container_name('backup', 'api')}:{get_port('backup', 'api')}",
        "ui_url": f"http://{NAS_HOST}:{get_port('backup', 'pwa')}",
        "ui_type": "web",
        "icon": "📤",
        "port": get_port("backup", "pwa"),
        "category": "backup"
    },
    {
        "id": "backup",
        "name": "Backup",
        "description": "Administration des transferts et agents",
        "api_url": f"http://{get_container_name('backup', 'api')}:{get_port('backup', 'api')}",
        "ui_url": f"http://{NAS_HOST}:{get_port('backup', 'dash')}",
        "ui_type": "dashboard",
        "icon": "💾",
        "port": get_port("backup", "dash"),
        "category": "backup"
    },
    {
        "id": "prep",
        "name": "Preparation",
        "description": "Filtrage, organisation et proxies",
        "api_url": f"http://ogmit-prep-api:{get_port('prep', 'api')}",
        "ui_url": f"http://{NAS_HOST}:{get_port('prep', 'dash')}",
        "ui_type": "dashboard",
        "icon": "🎬",
        "port": get_port("prep", "dash"),
        "category": "prep"
    },
    {
        "id": "notes",
        "name": "Notes",
        "description": "Gestion des notes terrain",
        "api_url": f"http://ogmit-notes-api:{get_port('notes', 'api')}",
        "ui_url": f"http://{NAS_HOST}:{get_port('notes', 'dash')}",
        "ui_type": "dashboard",
        "icon": "📝",
        "port": get_port("notes", "dash"),
        "category": "notes"
    },
    {
        "id": "edit",
        "name": "Edit",
        "description": "Generation XML pour Premiere Pro",
        "api_url": f"http://ogmit-edit-api:{get_port('edit', 'api')}",
        "ui_url": f"http://{NAS_HOST}:{get_port('edit', 'dash')}",
        "ui_type": "dashboard",
        "icon": "🎞️",
        "port": get_port("edit", "dash"),
        "category": "edit"
    }
]

# Convertir en dict pour compatibilité API
BRIQUES = {m["id"]: m for m in MODULES}


async def check_brique_health(brique_id: str, brique_config: dict) -> dict:
    """Vérifie la santé d'une brique via son endpoint /health ou /api/health"""
    result = {
        "id": brique_id,
        "name": brique_config["name"],
        "description": brique_config["description"],
        "icon": brique_config["icon"],
        "ui_url": brique_config.get("ui_url", ""),
        "ui_type": brique_config.get("ui_type", "dashboard"),
        "port": brique_config["port"],
        "category": brique_config.get("category", brique_id),
        "status": "unknown",
        "details": None,
        "last_check": datetime.now().isoformat()
    }

    try:
        async with httpx.AsyncClient(timeout=HEALTH_CHECK_TIMEOUT) as client:
            # Essayer /api/health puis /health
            for endpoint in ["/api/health", "/health"]:
                try:
                    response = await client.get(f"{brique_config['api_url']}{endpoint}")
                    if response.status_code == 200:
                        result["status"] = "online"
                        result["details"] = response.json() if response.headers.get("content-type", "").startswith("application/json") else None
                        return result
                except:
                    continue

            result["status"] = "offline"
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)

    return result


# v13.1: Chemin vers le fichier de stats système (collecté par daemon Unraid)
SYSTEM_STATS_FILE = os.environ.get("SYSTEM_STATS_FILE", "/app/shared/data/system_stats.json")


def format_speed(bytes_per_sec: float) -> str:
    """Formate un débit en unité lisible"""
    if bytes_per_sec >= 1024**2:
        return f"{bytes_per_sec / (1024**2):.1f} MB/s"
    elif bytes_per_sec >= 1024:
        return f"{bytes_per_sec / 1024:.1f} KB/s"
    else:
        return f"{bytes_per_sec:.0f} B/s"


async def get_system_metrics() -> dict:
    """
    Récupère les métriques système depuis le fichier partagé system_stats.json
    (collecté par le daemon Unraid toutes les 5s)
    """
    import json

    # Valeurs par défaut si fichier non disponible
    default_metrics = {
        "cpu": {"percent": 0, "cores": 0},
        "gpu": {"percent": 0},
        "memory": {"total_gb": 0, "used_gb": 0, "available_gb": 0, "percent": 0},
        "disks": [],
        "temperatures": {"cpu": 0, "mb": 0, "nvme": 0},
        "network": {"rx_speed": 0, "tx_speed": 0, "rx_formatted": "0 B/s", "tx_formatted": "0 B/s"},
        "timestamp": datetime.now().isoformat(),
        "source": "default"
    }

    try:
        if not os.path.exists(SYSTEM_STATS_FILE):
            print(f"⚠️ Fichier stats non trouvé: {SYSTEM_STATS_FILE}")
            return default_metrics

        with open(SYSTEM_STATS_FILE, 'r') as f:
            stats = json.load(f)

        # Calculer le pourcentage disque
        disk_used = stats.get("disk_used_bytes", 0)
        disk_total = stats.get("disk_total_bytes", 1)
        disk_percent = round((disk_used / disk_total) * 100, 1) if disk_total > 0 else 0

        return {
            "cpu": {
                "percent": stats.get("cpu_percent", 0),
                "cores": 10  # i5-1235U = 10 cores (2P + 8E)
            },
            "gpu": {
                "percent": stats.get("gpu_percent", 0)
            },
            "memory": {
                # Note: RAM non collectée par le daemon actuel, à ajouter si besoin
                "total_gb": 0,
                "used_gb": 0,
                "available_gb": 0,
                "percent": 0
            },
            "disks": [{
                "mountpoint": "/mnt/user/DATA",
                "device": "array",
                "total_gb": round(disk_total / (1024**3), 1),
                "used_gb": round(disk_used / (1024**3), 1),
                "free_gb": round((disk_total - disk_used) / (1024**3), 1),
                "percent": disk_percent
            }],
            "temperatures": {
                "cpu": stats.get("temp_cpu", 0),
                "mb": stats.get("temp_mb", 0),
                "nvme": stats.get("temp_nvme", 0)
            },
            "network": {
                "rx_speed": stats.get("net_rx_speed", 0),
                "tx_speed": stats.get("net_tx_speed", 0),
                "rx_formatted": format_speed(stats.get("net_rx_speed", 0)),
                "tx_formatted": format_speed(stats.get("net_tx_speed", 0))
            },
            "timestamp": stats.get("timestamp", datetime.now().isoformat()),
            "source": "system_stats.json"
        }
    except Exception as e:
        print(f"❌ Erreur lecture stats système: {e}")
        return default_metrics


# ============================================================
# ENDPOINTS API
# ============================================================

@app.get("/health")
async def health_check():
    """Healthcheck du Control Center"""
    return {"status": "healthy", "service": "control-center", "version": VERSION}


# ============================================================
# AUTHENTIFICATION
# ============================================================

@app.get("/api/auth/validate")
async def validate_token_endpoint(token_info: Dict = Depends(verify_token)):
    """Valide un token API"""
    return {
        "valid": True,
        "name": token_info.get("name"),
        "role": token_info.get("role"),
    }


async def _get_all_briques_internal():
    """Fonction interne pour récupérer les briques (utilisée par get_overview)."""
    tasks = [check_brique_health(module["id"], module) for module in MODULES]
    results = await asyncio.gather(*tasks)
    return {"briques": results, "timestamp": datetime.now().isoformat()}


@app.get("/api/briques")
async def get_all_briques(token_info: Dict = Depends(verify_token)):
    """Retourne le statut de tous les modules (dans l'ordre defini)"""
    return await _get_all_briques_internal()


@app.get("/api/briques/{brique_id}")
async def get_brique_status(brique_id: str, token_info: Dict = Depends(verify_token)):
    """Retourne le statut d'une brique spécifique"""
    if brique_id not in BRIQUES:
        raise HTTPException(status_code=404, detail=f"Brique '{brique_id}' non trouvée")

    return await check_brique_health(brique_id, BRIQUES[brique_id])


@app.get("/api/system")
async def get_system_status(token_info: Dict = Depends(verify_token)):
    """Retourne les métriques système du NAS"""
    return await get_system_metrics()


@app.get("/api/overview")
async def get_overview(token_info: Dict = Depends(verify_token)):
    """Vue d'ensemble complète : briques + système"""
    briques_task = asyncio.create_task(_get_all_briques_internal())
    system_task = asyncio.create_task(get_system_metrics())

    briques_result, system_result = await asyncio.gather(briques_task, system_task)

    # Compter les briques par statut
    status_counts = {"online": 0, "offline": 0, "error": 0, "unknown": 0}
    for brique in briques_result["briques"]:
        status_counts[brique["status"]] = status_counts.get(brique["status"], 0) + 1

    # Alertes
    alerts = []
    if system_result["cpu"]["percent"] > 80:
        alerts.append({"level": "warning", "message": f"CPU élevé: {system_result['cpu']['percent']}%"})
    if system_result["memory"]["percent"] > 85:
        alerts.append({"level": "warning", "message": f"Mémoire élevée: {system_result['memory']['percent']}%"})
    for disk in system_result["disks"]:
        if disk["percent"] > 90:
            alerts.append({"level": "critical", "message": f"Disque {disk['mountpoint']} plein: {disk['percent']}%"})
    if status_counts["offline"] > 0:
        alerts.append({"level": "error", "message": f"{status_counts['offline']} brique(s) hors ligne"})

    return {
        "briques": briques_result["briques"],
        "briques_summary": status_counts,
        "system": system_result,
        "alerts": alerts,
        "timestamp": datetime.now().isoformat()
    }


# ============================================================
# DOCKER CONTAINER MANAGEMENT
# ============================================================

# v13.1: Liste containers dynamique - filtre par préfixe "ogmit-"
OGMIT_CONTAINER_PREFIX = "ogmit-"

import socket
import json as json_module

DOCKER_SOCKET = "/var/run/docker.sock"


def docker_request(method: str, path: str, body: dict = None) -> dict:
    """Effectue une requête HTTP brute vers le socket Docker"""
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.connect(DOCKER_SOCKET)

        # Construire la requête HTTP
        if body:
            body_str = json_module.dumps(body)
            request = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: {len(body_str)}\r\n\r\n{body_str}"
        else:
            request = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\n\r\n"

        sock.sendall(request.encode())

        # Lire la réponse
        response = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            response += chunk
            # Vérifier si on a reçu la fin des données
            if b"\r\n\r\n" in response:
                headers, body_data = response.split(b"\r\n\r\n", 1)
                # Chercher Content-Length ou fin de données
                if b"Content-Length:" in headers:
                    for line in headers.split(b"\r\n"):
                        if line.startswith(b"Content-Length:"):
                            content_length = int(line.split(b":")[1].strip())
                            while len(body_data) < content_length:
                                chunk = sock.recv(4096)
                                if not chunk:
                                    break
                                body_data += chunk
                            break
                    break
                elif b"Transfer-Encoding: chunked" in headers:
                    # Gérer le chunked encoding basiquement
                    if body_data.endswith(b"0\r\n\r\n"):
                        break
                else:
                    break

        sock.close()

        # Parser la réponse
        if b"\r\n\r\n" in response:
            _, body_data = response.split(b"\r\n\r\n", 1)
            # Gérer chunked encoding
            if b"\r\n" in body_data and body_data[0:1].isalnum():
                # C'est probablement du chunked, extraire les données
                try:
                    # Format: size\r\ndata\r\n...0\r\n\r\n
                    parts = []
                    remaining = body_data
                    while remaining:
                        if b"\r\n" not in remaining:
                            break
                        size_str, remaining = remaining.split(b"\r\n", 1)
                        try:
                            size = int(size_str, 16)
                        except ValueError:
                            parts.append(size_str)
                            break
                        if size == 0:
                            break
                        parts.append(remaining[:size])
                        remaining = remaining[size+2:]  # Skip \r\n after data
                    body_data = b"".join(parts)
                except:
                    pass
            return json_module.loads(body_data.decode('utf-8', errors='ignore'))
        return {}
    except Exception as e:
        print(f"❌ Erreur requête Docker: {e}")
        return {}


async def get_containers_status() -> list:
    """Récupère le statut de tous les containers O-GMIT (préfixe ogmit-)"""
    containers_info = []

    try:
        # Récupérer la liste des containers
        data = docker_request("GET", "/containers/json?all=true")

        if isinstance(data, list):
            for container in data:
                name = container.get("Names", [""])[0].lstrip("/")
                # v13.1: Filtre dynamique par préfixe au lieu de liste hardcodée
                if name.startswith(OGMIT_CONTAINER_PREFIX):
                    containers_info.append({
                        "name": name,
                        "status": container.get("State", "unknown"),
                        "image": container.get("Image", "unknown"),
                        "created": container.get("Created", 0),
                        "ports": [f"{p.get('PrivatePort')}/{p.get('Type')}" for p in container.get("Ports", [])],
                        "stats": {}  # Stats requièrent des requêtes supplémentaires
                    })
    except Exception as e:
        print(f"❌ Erreur récupération containers: {e}")

    # Trier par nom
    containers_info.sort(key=lambda x: x['name'])
    return containers_info


@app.get("/api/containers")
async def get_containers(token_info: Dict = Depends(verify_token)):
    """Retourne le statut de tous les containers O-GMIT"""
    containers = await get_containers_status()
    return {
        "containers": containers,
        "total": len(containers),
        "running": len([c for c in containers if c["status"] == "running"]),
        "timestamp": datetime.now().isoformat()
    }


def get_container_id(container_name: str) -> str:
    """Récupère l'ID d'un container par son nom"""
    data = docker_request("GET", f"/containers/json?all=true&filters={{\"name\":[\"{container_name}\"]}}")
    if isinstance(data, list) and len(data) > 0:
        return data[0].get("Id", "")
    return ""


def get_container_status(container_id: str) -> dict:
    """Récupère le statut détaillé d'un container"""
    data = docker_request("GET", f"/containers/{container_id}/json")
    if isinstance(data, dict):
        state = data.get("State", {})
        return {
            "status": state.get("Status", "unknown"),
            "running": state.get("Running", False),
            "exit_code": state.get("ExitCode", 0),
            "error": state.get("Error", ""),
            "started_at": state.get("StartedAt", ""),
            "finished_at": state.get("FinishedAt", "")
        }
    return {"status": "unknown", "running": False}


def get_container_logs(container_id: str, tail: int = 20) -> str:
    """Récupère les dernières lignes de logs d'un container"""
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.connect(DOCKER_SOCKET)
        sock.settimeout(5)

        request = f"GET /containers/{container_id}/logs?stdout=true&stderr=true&tail={tail} HTTP/1.1\r\nHost: localhost\r\n\r\n"
        sock.sendall(request.encode())

        response = b""
        while True:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                response += chunk
                if len(response) > 32768:  # Limite 32KB
                    break
            except socket.timeout:
                break

        sock.close()

        # Parser la réponse HTTP
        if b"\r\n\r\n" in response:
            _, body = response.split(b"\r\n\r\n", 1)
            # Les logs Docker ont un header de 8 bytes par ligne (stream type + size)
            # On nettoie ça pour avoir du texte lisible
            lines = []
            pos = 0
            while pos < len(body):
                if pos + 8 > len(body):
                    break
                # Header: 1 byte stream type, 3 bytes padding, 4 bytes size (big endian)
                size = int.from_bytes(body[pos+4:pos+8], 'big')
                pos += 8
                if pos + size > len(body):
                    size = len(body) - pos
                line = body[pos:pos+size].decode('utf-8', errors='ignore').strip()
                if line:
                    lines.append(line)
                pos += size
            return "\n".join(lines[-tail:])
        return ""
    except Exception as e:
        return f"Erreur récupération logs: {e}"


@app.get("/api/containers/{container_name}/logs")
async def get_logs(container_name: str, tail: int = 30):
    """Récupère les logs d'un container"""
    if not container_name.startswith(OGMIT_CONTAINER_PREFIX):
        raise HTTPException(status_code=400, detail=f"Container '{container_name}' non autorisé (préfixe ogmit- requis)")

    container_id = get_container_id(container_name)
    if not container_id:
        raise HTTPException(status_code=404, detail=f"Container '{container_name}' non trouvé")

    logs = get_container_logs(container_id, tail)
    status = get_container_status(container_id)

    return {
        "container": container_name,
        "status": status,
        "logs": logs,
        "timestamp": datetime.now().isoformat()
    }


@app.post("/api/containers/{container_name}/restart")
async def restart_container(container_name: str):
    """Redémarre un container"""
    if not container_name.startswith(OGMIT_CONTAINER_PREFIX):
        raise HTTPException(status_code=400, detail=f"Container '{container_name}' non autorisé (préfixe ogmit- requis)")

    try:
        container_id = get_container_id(container_name)
        if not container_id:
            raise HTTPException(status_code=404, detail=f"Container '{container_name}' non trouvé")

        docker_request("POST", f"/containers/{container_id}/restart?t=30")

        # Attendre un peu et vérifier le statut
        import time
        time.sleep(2)
        status = get_container_status(container_id)

        if status["running"]:
            return {
                "status": "success",
                "message": f"Container {container_name} redémarré avec succès",
                "container_status": status,
                "timestamp": datetime.now().isoformat()
            }
        else:
            # Container pas running, récupérer les logs d'erreur
            logs = get_container_logs(container_id, 15)
            raise HTTPException(
                status_code=500,
                detail={
                    "message": f"Container {container_name} n'a pas redémarré correctement",
                    "exit_code": status.get("exit_code", "?"),
                    "error": status.get("error", ""),
                    "logs": logs
                }
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur restart: {str(e)}")


@app.post("/api/containers/{container_name}/stop")
async def stop_container(container_name: str):
    """Arrête un container"""
    if not container_name.startswith(OGMIT_CONTAINER_PREFIX):
        raise HTTPException(status_code=400, detail=f"Container '{container_name}' non autorisé (préfixe ogmit- requis)")

    if container_name == "ogmit-hub":
        raise HTTPException(status_code=400, detail="Impossible d'arrêter le Hub depuis le Hub")

    try:
        container_id = get_container_id(container_name)
        if not container_id:
            raise HTTPException(status_code=404, detail=f"Container '{container_name}' non trouvé")

        docker_request("POST", f"/containers/{container_id}/stop?t=30")
        return {"status": "success", "message": f"Container {container_name} arrêté", "timestamp": datetime.now().isoformat()}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur stop: {str(e)}")


@app.post("/api/containers/{container_name}/start")
async def start_container(container_name: str):
    """Démarre un container"""
    if not container_name.startswith(OGMIT_CONTAINER_PREFIX):
        raise HTTPException(status_code=400, detail=f"Container '{container_name}' non autorisé (préfixe ogmit- requis)")

    try:
        container_id = get_container_id(container_name)
        if not container_id:
            raise HTTPException(status_code=404, detail=f"Container '{container_name}' non trouvé")

        docker_request("POST", f"/containers/{container_id}/start")

        # Attendre un peu et vérifier le statut
        import time
        time.sleep(2)
        status = get_container_status(container_id)

        if status["running"]:
            return {
                "status": "success",
                "message": f"Container {container_name} démarré avec succès",
                "container_status": status,
                "timestamp": datetime.now().isoformat()
            }
        else:
            # Container pas running, récupérer les logs d'erreur
            logs = get_container_logs(container_id, 15)
            raise HTTPException(
                status_code=500,
                detail={
                    "message": f"Container {container_name} n'a pas démarré correctement",
                    "exit_code": status.get("exit_code", "?"),
                    "error": status.get("error", ""),
                    "logs": logs
                }
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur start: {str(e)}")


# ============================================================
# INTERFACE WEB INTÉGRÉE
# ============================================================

@app.get("/")
async def root():
    """Page d'accueil du Control Center"""
    html_content = """
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>O-GMIT Control Center</title>
    <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🚀</text></svg>" />
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
            min-height: 100vh;
            color: #e8e8e8;
        }
        .container { max-width: 1400px; margin: 0 auto; padding: 20px; }

        /* Header */
        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 20px 0;
            border-bottom: 1px solid #333;
            margin-bottom: 30px;
        }
        .header h1 { font-size: 1.8em; color: #fff; }
        .header h1 span { color: #4facfe; }
        .status-badge {
            padding: 8px 16px;
            border-radius: 20px;
            font-size: 0.9em;
            font-weight: 500;
        }
        .status-healthy { background: #00c853; color: #fff; }
        .status-warning { background: #ffab00; color: #000; }
        .status-error { background: #ff1744; color: #fff; }

        /* System Metrics */
        .metrics-bar {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin-bottom: 30px;
        }
        .metric-card {
            background: rgba(255,255,255,0.05);
            border-radius: 12px;
            padding: 15px 20px;
            border: 1px solid rgba(255,255,255,0.1);
        }
        .metric-card h3 { font-size: 0.85em; color: #888; margin-bottom: 8px; }
        .metric-value { font-size: 1.8em; font-weight: 600; }
        .metric-bar {
            height: 6px;
            background: #333;
            border-radius: 3px;
            margin-top: 10px;
            overflow: hidden;
        }
        .metric-bar-fill {
            height: 100%;
            border-radius: 3px;
            transition: width 0.5s ease;
        }
        .fill-ok { background: linear-gradient(90deg, #00c853, #69f0ae); }
        .fill-warning { background: linear-gradient(90deg, #ffab00, #ffd600); }
        .fill-critical { background: linear-gradient(90deg, #ff1744, #ff5252); }

        /* Alerts */
        .alerts-container { margin-bottom: 30px; }
        .alert {
            padding: 12px 20px;
            border-radius: 8px;
            margin-bottom: 10px;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .alert-warning { background: rgba(255, 171, 0, 0.2); border-left: 4px solid #ffab00; }
        .alert-error { background: rgba(255, 23, 68, 0.2); border-left: 4px solid #ff1744; }
        .alert-critical { background: rgba(255, 23, 68, 0.3); border-left: 4px solid #ff1744; }

        /* Modules Grid - 5 cards on one line */
        .modules-grid {
            display: grid;
            grid-template-columns: repeat(5, 1fr);
            gap: 15px;
        }
        @media (max-width: 1200px) {
            .modules-grid { grid-template-columns: repeat(3, 1fr); }
        }
        @media (max-width: 800px) {
            .modules-grid { grid-template-columns: repeat(2, 1fr); }
        }
        @media (max-width: 500px) {
            .modules-grid { grid-template-columns: 1fr; }
        }
        .module-card {
            background: rgba(255,255,255,0.05);
            border-radius: 12px;
            padding: 15px;
            border: 1px solid rgba(255,255,255,0.1);
            transition: transform 0.2s, box-shadow 0.2s;
            position: relative;
            overflow: hidden;
        }
        .module-card:hover {
            transform: translateY(-3px);
            box-shadow: 0 8px 20px rgba(0,0,0,0.3);
        }
        .module-card.online { border-color: #00c853; }
        .module-card.offline { border-color: #ff1744; opacity: 0.7; }

        .module-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            margin-bottom: 10px;
        }
        .module-icon { font-size: 2em; }
        .module-status {
            width: 10px;
            height: 10px;
            border-radius: 50%;
            animation: pulse 2s infinite;
        }
        .module-status.online { background: #00c853; }
        .module-status.offline { background: #ff1744; animation: none; }
        .module-status.unknown { background: #888; animation: none; }

        @keyframes pulse {
            0%, 100% { opacity: 1; transform: scale(1); }
            50% { opacity: 0.7; transform: scale(1.1); }
        }

        .module-name { font-size: 1.1em; font-weight: 600; margin-bottom: 3px; }
        .module-desc { color: #888; font-size: 0.75em; margin-bottom: 12px; line-height: 1.3; }

        .module-stats {
            display: flex;
            gap: 12px;
            margin-bottom: 12px;
            padding: 10px;
            background: rgba(0,0,0,0.2);
            border-radius: 6px;
        }
        .module-stat { text-align: center; flex: 1; }
        .module-stat-value { font-size: 1.1em; font-weight: 600; color: #4facfe; }
        .module-stat-label { font-size: 0.65em; color: #888; }

        .module-btn {
            display: block;
            width: 100%;
            padding: 10px;
            background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
            color: #000;
            text-decoration: none;
            text-align: center;
            border-radius: 6px;
            font-weight: 600;
            font-size: 0.85em;
            transition: opacity 0.2s;
        }
        .module-btn:hover { opacity: 0.9; }
        .module-btn.disabled {
            background: #444;
            color: #888;
            pointer-events: none;
        }

        /* Footer */
        .footer {
            text-align: center;
            padding: 30px 0;
            color: #666;
            font-size: 0.85em;
        }

        /* Loading */
        .loading {
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 200px;
        }
        .spinner {
            width: 40px;
            height: 40px;
            border: 3px solid #333;
            border-top-color: #4facfe;
            border-radius: 50%;
            animation: spin 1s linear infinite;
        }
        @keyframes spin { to { transform: rotate(360deg); } }

        /* Section Headers */
        .section-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin: 30px 0 20px 0;
            padding-bottom: 10px;
            border-bottom: 1px solid #333;
        }
        .section-header h2 { font-size: 1.3em; color: #fff; }
        .section-header .badge {
            background: rgba(79, 172, 254, 0.2);
            color: #4facfe;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 0.85em;
        }

        /* Containers Grid */
        .containers-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 15px;
            margin-bottom: 30px;
        }
        .container-card {
            background: rgba(255,255,255,0.03);
            border-radius: 12px;
            padding: 15px;
            border: 1px solid rgba(255,255,255,0.08);
        }
        .container-card.running { border-left: 3px solid #00c853; }
        .container-card.exited { border-left: 3px solid #ff1744; }
        .container-card.paused { border-left: 3px solid #ffab00; }

        .container-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
        }
        .container-name {
            font-weight: 600;
            font-size: 0.95em;
            color: #fff;
        }
        .container-status {
            font-size: 0.75em;
            padding: 2px 8px;
            border-radius: 10px;
            text-transform: uppercase;
        }
        .container-status.running { background: rgba(0, 200, 83, 0.2); color: #00c853; }
        .container-status.exited { background: rgba(255, 23, 68, 0.2); color: #ff1744; }
        .container-status.paused { background: rgba(255, 171, 0, 0.2); color: #ffab00; }

        .container-stats {
            display: flex;
            gap: 15px;
            margin: 10px 0;
            font-size: 0.8em;
            color: #888;
        }
        .container-stat { display: flex; align-items: center; gap: 5px; }

        .container-actions {
            display: flex;
            gap: 8px;
            margin-top: 12px;
        }
        .container-btn {
            flex: 1;
            padding: 6px 10px;
            border: none;
            border-radius: 6px;
            font-size: 0.8em;
            cursor: pointer;
            transition: opacity 0.2s;
        }
        .container-btn:hover { opacity: 0.8; }
        .container-btn:disabled { opacity: 0.4; cursor: not-allowed; }
        .container-btn.restart { background: #4facfe; color: #000; }
        .container-btn.stop { background: #ff5252; color: #fff; }
        .container-btn.start { background: #00c853; color: #fff; }
        .container-btn.logs { background: #666; color: #fff; }

        /* Tabs */
        .tabs {
            display: flex;
            gap: 10px;
            margin-bottom: 20px;
        }
        .tab {
            padding: 10px 20px;
            background: rgba(255,255,255,0.05);
            border: 1px solid rgba(255,255,255,0.1);
            border-radius: 8px;
            color: #888;
            cursor: pointer;
            transition: all 0.2s;
        }
        .tab:hover { background: rgba(255,255,255,0.1); }
        .tab.active {
            background: rgba(79, 172, 254, 0.2);
            border-color: #4facfe;
            color: #4facfe;
        }
        .tab-content { display: none; }
        .tab-content.active { display: block; }

        /* Login Form */
        .login-container {
            min-height: 100vh;
            display: flex;
            justify-content: center;
            align-items: center;
            padding: 20px;
        }
        .login-box {
            width: 100%;
            max-width: 400px;
            background: rgba(255,255,255,0.05);
            border-radius: 16px;
            padding: 40px;
            border: 1px solid rgba(255,255,255,0.1);
        }
        .login-logo {
            text-align: center;
            margin-bottom: 30px;
        }
        .login-logo .icon { font-size: 4em; }
        .login-logo h1 { font-size: 1.5em; margin-top: 15px; }
        .login-logo p { color: #888; font-size: 0.9em; margin-top: 5px; }
        .login-form .form-group { margin-bottom: 20px; }
        .login-form label {
            display: block;
            margin-bottom: 8px;
            font-size: 0.9em;
            color: #888;
        }
        .login-form input {
            width: 100%;
            padding: 14px 16px;
            background: rgba(0,0,0,0.3);
            border: 1px solid rgba(255,255,255,0.1);
            border-radius: 8px;
            color: #fff;
            font-size: 1em;
            transition: border-color 0.2s;
        }
        .login-form input:focus {
            outline: none;
            border-color: #4facfe;
        }
        .login-form button {
            width: 100%;
            padding: 14px;
            background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
            border: none;
            border-radius: 8px;
            color: #000;
            font-size: 1em;
            font-weight: 600;
            cursor: pointer;
            transition: opacity 0.2s;
        }
        .login-form button:hover { opacity: 0.9; }
        .login-form button:disabled { opacity: 0.5; cursor: not-allowed; }
        .login-error {
            background: rgba(255, 23, 68, 0.2);
            border: 1px solid rgba(255, 23, 68, 0.3);
            border-radius: 8px;
            padding: 12px;
            margin-bottom: 20px;
            color: #ff5252;
            font-size: 0.9em;
            display: none;
        }
        .login-error.show { display: block; }
        .login-version {
            text-align: center;
            margin-top: 30px;
            font-size: 0.8em;
            color: #666;
        }

        /* Logout button */
        .logout-btn {
            background: rgba(255, 23, 68, 0.2);
            border: 1px solid rgba(255, 23, 68, 0.3);
            color: #ff5252;
            padding: 8px 16px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 0.85em;
            transition: all 0.2s;
            margin-left: 15px;
        }
        .logout-btn:hover {
            background: rgba(255, 23, 68, 0.3);
        }
        .user-info {
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .user-name {
            color: #888;
            font-size: 0.9em;
        }
    </style>
</head>
<body>
    <!-- Login Form -->
    <div id="login-view" class="login-container" style="display: none;">
        <div class="login-box">
            <div class="login-logo">
                <div class="icon">🚀</div>
                <h1>O-GMIT Control Center</h1>
                <p>Monitoring unifié des briques</p>
            </div>
            <form class="login-form" id="login-form">
                <div id="login-error" class="login-error"></div>
                <div class="form-group">
                    <label for="token">Token d'accès</label>
                    <input type="password" id="token" placeholder="Entrez votre token..." autofocus>
                </div>
                <button type="submit" id="login-btn">Se connecter</button>
            </form>
            <div class="login-version">Control Center v__VERSION__</div>
        </div>
    </div>

    <!-- Dashboard -->
    <div id="dashboard-view" style="display: none;">
    <div class="container">
        <header class="header">
            <h1>O-GMIT <span>Control Center</span></h1>
            <div style="display: flex; align-items: center;">
                <div id="global-status" class="status-badge">Chargement...</div>
                <div class="user-info">
                    <span class="user-name" id="user-name"></span>
                    <button class="logout-btn" onclick="logout()">Déconnexion</button>
                </div>
            </div>
        </header>

        <section class="metrics-bar" id="metrics">
            <div class="loading"><div class="spinner"></div></div>
        </section>

        <section class="alerts-container" id="alerts"></section>

        <div class="tabs">
            <div class="tab active" data-tab="modules">Modules</div>
            <div class="tab" data-tab="containers">Containers Docker</div>
        </div>

        <div id="tab-modules" class="tab-content active">
            <section class="modules-grid" id="modules">
                <div class="loading"><div class="spinner"></div></div>
            </section>
        </div>

        <div id="tab-containers" class="tab-content">
            <section class="containers-grid" id="containers">
                <div class="loading"><div class="spinner"></div></div>
            </section>
        </div>

        <footer class="footer">
            O-GMIT Control Center v__VERSION__ | Rafraichissement automatique toutes les 5s
        </footer>
    </div>
    </div><!-- End dashboard-view -->

    <script>
        // ==========================================
        // AUTHENTICATION (SSO via cookies)
        // ==========================================
        // v12.7: Clés de cookie partagées entre toutes les briques O-GMIT
        const COOKIE_TOKEN_KEY = 'ogmit_token';
        const COOKIE_USER_KEY = 'ogmit_user';
        const COOKIE_ROLE_KEY = 'ogmit_role'; // v13.0: Stockage du rôle
        // Fallback localStorage (migration)
        const LEGACY_TOKEN_KEY = 'ogmit_hub_token';
        const LEGACY_USER_KEY = 'ogmit_hub_user';

        // Variable pour auto-refresh (doit être déclarée avant les fonctions)
        let autoRefreshInterval = null;

        // SSO: Extraire le domaine racine pour partager les cookies entre sous-domaines
        function getRootDomain() {
            const parts = window.location.hostname.split('.');
            // Ex: dashboard-backup.example.com -> .example.com
            if (parts.length >= 2) {
                return '.' + parts.slice(-2).join('.');
            }
            return ''; // IP ou localhost
        }
        const SSO_DOMAIN = getRootDomain();
        console.log('[SSO] Root domain for cookies:', SSO_DOMAIN || '(none - IP/localhost)');

        // Cookie helpers (SSO avec domain partagé)
        function setCookie(name, value, days = 7) {
            const expires = new Date(Date.now() + days * 864e5).toUTCString();
            const domain = SSO_DOMAIN ? `; domain=${SSO_DOMAIN}` : '';
            const cookieStr = `${name}=${encodeURIComponent(value)}; expires=${expires}; path=/${domain}; SameSite=Lax`;
            document.cookie = cookieStr;
            console.log('[SSO] Cookie SET:', name, 'domain:', SSO_DOMAIN || 'default');
        }

        function getCookie(name) {
            const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
            return match ? decodeURIComponent(match[2]) : null;
        }

        function deleteCookie(name) {
            const domain = SSO_DOMAIN ? `; domain=${SSO_DOMAIN}` : '';
            document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/${domain}`;
            console.log('[SSO] Cookie DELETED:', name);
        }

        // Token management (SSO + localStorage fallback)
        // v13.1: Support accès via IP avec localStorage
        function getToken() {
            // 1. Priorité: cookie SSO (sous-domaines)
            const cookieToken = getCookie(COOKIE_TOKEN_KEY);
            if (cookieToken) return cookieToken;
            // 2. Fallback: localStorage (accès via IP)
            const localToken = localStorage.getItem('ogmit_token');
            if (localToken) return localToken;
            // 3. Migration depuis legacy localStorage
            const legacyToken = localStorage.getItem(LEGACY_TOKEN_KEY);
            if (legacyToken) {
                setCookie(COOKIE_TOKEN_KEY, legacyToken);
                localStorage.setItem('ogmit_token', legacyToken);
                localStorage.removeItem(LEGACY_TOKEN_KEY);
                localStorage.removeItem(LEGACY_USER_KEY);
                return legacyToken;
            }
            return null;
        }

        // v13.0: setToken prend maintenant aussi le rôle
        // v13.1: Stocke AUSSI dans localStorage pour accès via IP (fallback)
        function setToken(token, userName, userRole) {
            // Cookies SSO (pour sous-domaines)
            setCookie(COOKIE_TOKEN_KEY, token);
            setCookie(COOKIE_USER_KEY, userName);
            if (userRole) setCookie(COOKIE_ROLE_KEY, userRole);
            // localStorage (fallback pour accès via IP)
            localStorage.setItem('ogmit_token', token);
            localStorage.setItem('ogmit_user', userName);
            if (userRole) localStorage.setItem('ogmit_role', userRole);
        }

        function clearToken() {
            // Cookies SSO
            deleteCookie(COOKIE_TOKEN_KEY);
            deleteCookie(COOKIE_USER_KEY);
            deleteCookie(COOKIE_ROLE_KEY);
            // localStorage
            localStorage.removeItem('ogmit_token');
            localStorage.removeItem('ogmit_user');
            localStorage.removeItem('ogmit_role');
            // Legacy (migration)
            localStorage.removeItem(LEGACY_TOKEN_KEY);
            localStorage.removeItem(LEGACY_USER_KEY);
        }

        function isAuthenticated() {
            return !!getToken();
        }

        // Helper pour les requêtes API authentifiées
        async function fetchWithAuth(url, options = {}) {
            const token = getToken();
            const headers = {
                ...options.headers,
                'X-API-Token': token
            };
            return fetch(url, { ...options, headers });
        }

        function showLogin() {
            document.getElementById('login-view').style.display = 'flex';
            document.getElementById('dashboard-view').style.display = 'none';
        }

        // v13.0: showDashboard async - récupère nom ET rôle, revalide si cookies manquants
        async function showDashboard() {
            document.getElementById('login-view').style.display = 'none';
            document.getElementById('dashboard-view').style.display = 'block';

            // SSO: récupérer nom et rôle depuis les cookies partagés
            let userName = getCookie(COOKIE_USER_KEY);
            let userRole = getCookie(COOKIE_ROLE_KEY);

            // v13.0: Si cookies SSO manquants (accès par IP), revalider le token
            if (!userName || !userRole) {
                const token = getToken();
                if (token) {
                    try {
                        const result = await validateToken(token);
                        if (result.valid && result.name) {
                            userName = result.name;
                            userRole = result.role || '';
                            // Stocker dans cookies pour les prochaines fois
                            setCookie(COOKIE_USER_KEY, userName);
                            if (userRole) setCookie(COOKIE_ROLE_KEY, userRole);
                        }
                    } catch (e) {
                        console.error('[SSO] Erreur revalidation token:', e);
                    }
                }
            }

            // Afficher "Name (role)" comme B1 Backup
            const displayName = userName || 'Utilisateur';
            const displayText = userRole ? `${displayName} (${userRole})` : displayName;
            document.getElementById('user-name').textContent = displayText;
            fetchOverview();
            startAutoRefresh();
        }

        async function validateToken(token) {
            try {
                const response = await fetch('/api/auth/validate', {
                    headers: { 'X-API-Token': token }
                });
                if (response.ok) {
                    return await response.json();
                }
                return { valid: false, message: 'Token invalide' };
            } catch (e) {
                return { valid: false, message: 'Erreur de connexion' };
            }
        }

        async function login(event) {
            event.preventDefault();
            const tokenInput = document.getElementById('token');
            const errorDiv = document.getElementById('login-error');
            const loginBtn = document.getElementById('login-btn');

            const token = tokenInput.value.trim();
            if (!token) {
                errorDiv.textContent = 'Veuillez entrer un token';
                errorDiv.classList.add('show');
                return;
            }

            loginBtn.disabled = true;
            loginBtn.textContent = 'Connexion...';
            errorDiv.classList.remove('show');

            const result = await validateToken(token);
            if (result.valid) {
                // v13.0: Stocker aussi le rôle
                setToken(token, result.name || 'Utilisateur', result.role || '');
                showDashboard();
            } else {
                errorDiv.textContent = result.message || 'Token invalide';
                errorDiv.classList.add('show');
            }

            loginBtn.disabled = false;
            loginBtn.textContent = 'Se connecter';
        }

        function logout() {
            console.log('[SSO] Logout appelé');
            try {
                clearToken();
                console.log('[SSO] Cookies après clear:', document.cookie);
                stopAutoRefresh();
                showLogin();
            } catch (e) {
                console.error('[SSO] Erreur logout:', e);
                alert('Erreur lors de la déconnexion: ' + e.message);
            }
        }

        // Initialize auth
        document.getElementById('login-form').addEventListener('submit', login);

        if (isAuthenticated()) {
            showDashboard();
        } else {
            showLogin();
        }

        function startAutoRefresh() {
            if (autoRefreshInterval) clearInterval(autoRefreshInterval);
            autoRefreshInterval = setInterval(fetchOverview, 5000);
        }
        function stopAutoRefresh() {
            if (autoRefreshInterval) clearInterval(autoRefreshInterval);
        }
        // ==========================================
        // TABS MANAGEMENT
        // ==========================================
        document.querySelectorAll('.tab').forEach(tab => {
            tab.addEventListener('click', () => {
                // Update tab styles
                document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
                tab.classList.add('active');

                // Show corresponding content
                document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
                document.getElementById('tab-' + tab.dataset.tab).classList.add('active');

                // Fetch containers if switching to that tab
                if (tab.dataset.tab === 'containers') {
                    fetchContainers();
                }
            });
        });

        // ==========================================
        // DYNAMIC URLS (subdomain vs IP)
        // ==========================================
        function getModuleUrl(module) {
            const host = window.location.hostname;
            const protocol = window.location.protocol;

            // Mapping module ID → subdomain (URLs réelles)
            const subdomains = {
                'upload-web': 'upload',
                'backup': 'backup',
                'prep': 'prep',
                'notes': 'notes',  // Dashboard (notes.xxx) - PWA est sur note.xxx
                'edit': 'edit'
            };

            // Si accès via domaine → utiliser sous-domaine
            if (host.includes('example.com')) {
                const subdomain = subdomains[module.id] || module.id;
                return `${protocol}//${subdomain}.example.com`;
            }

            // Sinon (IP) → utiliser IP:port
            return `http://${host}:${module.port}`;
        }

        // ==========================================
        // BRIQUES & OVERVIEW
        // ==========================================
        async function fetchOverview() {
            try {
                const response = await fetchWithAuth('/api/overview');
                const data = await response.json();
                updateUI(data);
            } catch (error) {
                console.error('Erreur:', error);
                document.getElementById('global-status').className = 'status-badge status-error';
                document.getElementById('global-status').textContent = 'Erreur connexion';
            }
        }

        function updateUI(data) {
            // Global status - masqué si tout est OK
            const statusEl = document.getElementById('global-status');
            const onlineCount = data.briques_summary.online || 0;
            const totalCount = data.briques.length;

            if (data.alerts.some(a => a.level === 'critical' || a.level === 'error')) {
                statusEl.style.display = 'block';
                statusEl.className = 'status-badge status-error';
                statusEl.textContent = `⚠️ ${data.alerts.length} alerte(s)`;
            } else if (onlineCount === totalCount && data.alerts.length === 0) {
                // Tout OK → masquer le badge (discret)
                statusEl.style.display = 'none';
            } else {
                statusEl.style.display = 'block';
                statusEl.className = 'status-badge status-warning';
                statusEl.textContent = `${onlineCount}/${totalCount} modules en ligne`;
            }

            // Metrics - CPU, GPU, Disk, Temp, Network
            const mainDisk = data.system.disks.length > 0 ? data.system.disks[0] : null;
            const network = data.system.network || { rx_formatted: '0 B/s', tx_formatted: '0 B/s' };
            const gpu = data.system.gpu || { percent: 0 };
            const temps = data.system.temperatures || { cpu: 0 };

            const metricsHtml = `
                <div class="metric-card">
                    <h3>CPU</h3>
                    <div class="metric-value">${data.system.cpu.percent}%</div>
                    <div class="metric-bar">
                        <div class="metric-bar-fill ${getBarClass(data.system.cpu.percent)}"
                             style="width: ${data.system.cpu.percent}%"></div>
                    </div>
                </div>
                <div class="metric-card">
                    <h3>GPU (QSV)</h3>
                    <div class="metric-value">${gpu.percent}%</div>
                    <div class="metric-bar">
                        <div class="metric-bar-fill ${getBarClass(gpu.percent)}"
                             style="width: ${gpu.percent}%"></div>
                    </div>
                </div>
                ${mainDisk ? `
                    <div class="metric-card">
                        <h3>STOCKAGE DATA</h3>
                        <div class="metric-value">${mainDisk.percent}%</div>
                        <div class="metric-bar">
                            <div class="metric-bar-fill ${getBarClass(mainDisk.percent)}"
                                 style="width: ${mainDisk.percent}%"></div>
                        </div>
                    </div>
                ` : ''}
                <div class="metric-card">
                    <h3>🌡️ TEMP CPU</h3>
                    <div class="metric-value">${temps.cpu}°C</div>
                </div>
                <div class="metric-card">
                    <h3>↓ DOWN</h3>
                    <div class="metric-value">${network.rx_formatted}</div>
                </div>
                <div class="metric-card">
                    <h3>↑ UP</h3>
                    <div class="metric-value">${network.tx_formatted}</div>
                </div>
            `;
            document.getElementById('metrics').innerHTML = metricsHtml;

            // Alerts
            const alertsHtml = data.alerts.map(alert => `
                <div class="alert alert-${alert.level}">
                    ${alert.level === 'critical' ? '🔴' : alert.level === 'error' ? '🟠' : '🟡'}
                    ${alert.message}
                </div>
            `).join('');
            document.getElementById('alerts').innerHTML = alertsHtml;

            // Modules - utilise getModuleUrl() pour URLs dynamiques
            const modulesHtml = data.briques.map(mod => {
                const moduleUrl = getModuleUrl(mod);
                return `
                <div class="module-card ${mod.status}">
                    <div class="module-header">
                        <span class="module-icon">${mod.icon}</span>
                        <span class="module-status ${mod.status}"></span>
                    </div>
                    <div class="module-name">${mod.name}</div>
                    <div class="module-desc">${mod.description}</div>
                    <div class="module-stats">
                        <div class="module-stat">
                            <div class="module-stat-value">${mod.status === 'online' ? '✓' : '✗'}</div>
                            <div class="module-stat-label">Statut</div>
                        </div>
                        <div class="module-stat">
                            <div class="module-stat-value">${mod.port}</div>
                            <div class="module-stat-label">Port</div>
                        </div>
                    </div>
                    <a href="${moduleUrl}" target="_blank"
                       class="module-btn ${mod.status !== 'online' ? 'disabled' : ''}">
                        ${mod.ui_type === 'web' ? 'Ouvrir Agent Web' : 'Ouvrir Dashboard'} →
                    </a>
                </div>
            `;
            }).join('');
            document.getElementById('modules').innerHTML = modulesHtml;
        }

        function getBarClass(percent) {
            if (percent >= 90) return 'fill-critical';
            if (percent >= 70) return 'fill-warning';
            return 'fill-ok';
        }

        // ==========================================
        // CONTAINERS MANAGEMENT
        // ==========================================
        async function fetchContainers() {
            try {
                const response = await fetchWithAuth('/api/containers');
                const data = await response.json();
                updateContainersUI(data);
            } catch (error) {
                console.error('Erreur containers:', error);
                document.getElementById('containers').innerHTML = `
                    <div style="text-align: center; color: #ff5252; padding: 40px;">
                        Erreur: Docker non disponible ou non connecte
                    </div>
                `;
            }
        }

        function updateContainersUI(data) {
            if (!data.containers || data.containers.length === 0) {
                document.getElementById('containers').innerHTML = `
                    <div style="text-align: center; color: #888; padding: 40px;">
                        Aucun container O-GMIT trouve
                    </div>
                `;
                return;
            }

            const containersHtml = data.containers.map(container => {
                const isHub = container.name === 'ogmit-hub';
                const stats = container.stats || {};

                return `
                    <div class="container-card ${container.status}">
                        <div class="container-header">
                            <span class="container-name">${container.name}</span>
                            <span class="container-status ${container.status}">${container.status}</span>
                        </div>
                        ${container.status === 'running' && stats.cpu_percent !== undefined ? `
                            <div class="container-stats">
                                <div class="container-stat">
                                    <span>CPU:</span>
                                    <span>${stats.cpu_percent}%</span>
                                </div>
                                <div class="container-stat">
                                    <span>RAM:</span>
                                    <span>${stats.mem_usage_mb} MB (${stats.mem_percent}%)</span>
                                </div>
                            </div>
                        ` : ''}
                        <div class="container-actions">
                            <button class="container-btn logs"
                                    onclick="showLogs('${container.name}')">
                                Logs
                            </button>
                            <button class="container-btn restart"
                                    onclick="containerAction('${container.name}', 'restart')"
                                    ${container.status !== 'running' ? 'disabled' : ''}>
                                Restart
                            </button>
                            ${container.status === 'running' ? `
                                <button class="container-btn stop"
                                        onclick="containerAction('${container.name}', 'stop')"
                                        ${isHub ? 'disabled title="Impossible depuis le Hub"' : ''}>
                                    Stop
                                </button>
                            ` : `
                                <button class="container-btn start"
                                        onclick="containerAction('${container.name}', 'start')">
                                    Start
                                </button>
                            `}
                        </div>
                    </div>
                `;
            }).join('');

            document.getElementById('containers').innerHTML = containersHtml;
        }

        async function showLogs(name) {
            try {
                const response = await fetchWithAuth(`/api/containers/${name}/logs?tail=50`);
                const data = await response.json();

                if (response.ok) {
                    const statusInfo = data.status.running
                        ? `✅ Running`
                        : `❌ Stopped (exit code: ${data.status.exit_code})`;

                    let msg = `📋 Logs de ${name}\\n`;
                    msg += `Status: ${statusInfo}\\n`;
                    msg += `─────────────────────────\\n`;
                    msg += data.logs || '(aucun log disponible)';
                    alert(msg);
                } else {
                    alert('Erreur: ' + (data.detail || 'Impossible de récupérer les logs'));
                }
            } catch (error) {
                alert('Erreur: ' + error.message);
            }
        }

        async function containerAction(name, action) {
            if (!confirm(`Confirmer ${action} pour ${name} ?`)) return;

            try {
                const response = await fetchWithAuth(`/api/containers/${name}/${action}`, {
                    method: 'POST'
                });
                const result = await response.json();

                if (response.ok) {
                    alert('✅ ' + result.message);
                    // Refresh after action
                    setTimeout(() => {
                        fetchContainers();
                        fetchOverview();
                    }, 1000);
                } else {
                    // Erreur avec détails
                    const detail = result.detail;
                    if (typeof detail === 'object') {
                        let errorMsg = `❌ ${detail.message || 'Erreur'}`;
                        if (detail.exit_code) errorMsg += `\\n\\nCode de sortie: ${detail.exit_code}`;
                        if (detail.error) errorMsg += `\\nErreur: ${detail.error}`;
                        if (detail.logs) errorMsg += `\\n\\n--- Logs ---\\n${detail.logs}`;
                        alert(errorMsg);
                    } else {
                        alert('❌ Erreur: ' + (detail || 'Action échouée'));
                    }
                }
            } catch (error) {
                alert('❌ Erreur: ' + error.message);
            }
        }

        // ==========================================
        // CONTAINERS AUTO-REFRESH
        // ==========================================
        // Refresh containers if tab is active (every 15s)
        setInterval(() => {
            if (isAuthenticated() && document.querySelector('.tab[data-tab="containers"]').classList.contains('active')) {
                fetchContainers();
            }
        }, 15000);
    </script>
</body>
</html>
""".replace("__VERSION__", VERSION)

    # Retourner avec headers anti-cache pour forcer le rechargement
    return Response(
        content=html_content,
        media_type="text/html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )


if __name__ == "__main__":
    import uvicorn
    # v12.6: Port depuis network_config (cohérence avec network.yaml)
    uvicorn.run(app, host="0.0.0.0", port=get_port("hub"))
