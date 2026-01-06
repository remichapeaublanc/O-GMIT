"""
O-GMIT v12.0.0 - Module de Configuration Réseau Centralisée (Hub)

Copie du module network_config pour le Hub (Control Center).
Charge la configuration depuis /shared/config/network.yaml

Usage:
    from network_config import get_nas_ip, get_port, get_local_url
"""

import os
import yaml
import logging
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)

# Chemin vers le fichier de configuration
# Le Hub est dans /app/hub, le config est dans /app/shared/config
CONFIG_DIR = os.environ.get("CONFIG_DIR", "/app/shared/config")
NETWORK_CONFIG_FILE = os.path.join(CONFIG_DIR, "network.yaml")

# Cache de la configuration
_config_cache: Optional[Dict[str, Any]] = None


def _load_config() -> Dict[str, Any]:
    """Charge la configuration depuis le fichier YAML."""
    global _config_cache

    if _config_cache is not None:
        return _config_cache

    try:
        with open(NETWORK_CONFIG_FILE, 'r') as f:
            _config_cache = yaml.safe_load(f)
            logger.info(f"Configuration réseau chargée depuis {NETWORK_CONFIG_FILE}")
            return _config_cache
    except FileNotFoundError:
        logger.warning(f"Fichier {NETWORK_CONFIG_FILE} non trouvé, utilisation des valeurs par défaut")
        _config_cache = _get_default_config()
        return _config_cache
    except Exception as e:
        logger.error(f"Erreur lecture config: {e}, utilisation des valeurs par défaut")
        _config_cache = _get_default_config()
        return _config_cache


def _get_default_config() -> Dict[str, Any]:
    """Configuration par défaut si le fichier n'existe pas."""
    return {
        "network": {
            "nas_ip": "10.10.1.1",
            "nas_ip_fallback": "192.168.0.1",
            "nas_hostname": "unraid-ogmit.local",
            "all_interfaces": ["10.10.1.1", "10.10.2.1", "192.168.0.1", "192.168.1.100"]
        },
        "ports": {
            "hub": 8090,
            "backup": {"api": 9001, "dash": 8501, "pwa": 8010},
            "prep": {"api": 9002, "dash": 8502},
            "notes": {"api": 9003, "pwa": 8030, "dash": 8503},
            "edit": {"api": 9004, "dash": 8504}
        },
        "containers": {
            "hub": "ogmit-hub",
            "backup": {
                "api": "ogmit-backup-api",
                "dash": "ogmit-backup-dash",
                "pwa": "ogmit-backup-pwa"
            }
        }
    }


def reload_config():
    """Force le rechargement de la configuration."""
    global _config_cache
    _config_cache = None
    return _load_config()


# ============================================================
# FONCTIONS D'ACCÈS
# ============================================================

def get_nas_ip() -> str:
    """Retourne l'IP du NAS."""
    config = _load_config()
    return config.get("network", {}).get("nas_ip", "10.10.1.1")


def get_all_interfaces() -> List[str]:
    """Retourne toutes les interfaces réseau Unraid."""
    config = _load_config()
    return config.get("network", {}).get("all_interfaces", ["10.10.1.1", "192.168.0.1"])


def get_cors_origins() -> List[str]:
    """
    Construit la liste des origines CORS depuis network.yaml.
    Inclut toutes les interfaces Unraid + localhost + Docker.
    """
    config = _load_config()
    origins = []

    # Récupérer toutes les IPs et le port du Hub
    all_ips = get_all_interfaces()
    hub_port = get_port("hub")

    # Développement local
    origins.extend([
        f"http://localhost:{hub_port}",
        f"http://127.0.0.1:{hub_port}",
    ])

    # Toutes les interfaces Unraid
    for ip in all_ips:
        origins.append(f"http://{ip}:{hub_port}")

    # Docker interne
    origins.extend([
        "http://ogmit-hub",
        "http://ogmit-hub:80",
        "http://b0-hub-api",
        "http://b0-hub-api:80",
    ])

    return origins


def get_nas_hostname() -> str:
    """Retourne le hostname du NAS."""
    config = _load_config()
    return config.get("network", {}).get("nas_hostname", "nas-wwp")


def get_port(brique: str, composant: str = None) -> int:
    """
    Retourne le port pour une brique/composant.

    Args:
        brique: "hub", "backup", "prep", "notes", "edit"
        composant: "api", "dash", "pwa" (optionnel pour hub)

    Returns:
        Le numéro de port
    """
    config = _load_config()
    ports = config.get("ports", {})

    if brique == "hub":
        return ports.get("hub", 8000)

    brique_ports = ports.get(brique, {})
    if isinstance(brique_ports, dict) and composant:
        return brique_ports.get(composant, 9000)

    return 9000  # fallback


def get_local_url(brique: str, composant: str = None, include_api_prefix: bool = False) -> str:
    """
    Retourne l'URL locale (IP:port) pour une brique.

    Args:
        brique: "hub", "backup", "prep", "notes", "edit"
        composant: "api", "dash", "pwa"
        include_api_prefix: Si True, ajoute /api à la fin pour les APIs

    Returns:
        URL au format http://IP:port[/api]
    """
    ip = get_nas_ip()
    port = get_port(brique, composant)
    url = f"http://{ip}:{port}"

    if include_api_prefix and composant == "api":
        url += "/api"

    return url


def get_container_name(brique: str, composant: str = None) -> str:
    """Retourne le nom du container Docker."""
    config = _load_config()
    containers = config.get("containers", {})

    if brique == "hub":
        return containers.get("hub", "ogmit-hub")

    brique_containers = containers.get(brique, {})
    if isinstance(brique_containers, dict) and composant:
        return brique_containers.get(composant, f"ogmit-{brique}-{composant}")

    return f"ogmit-{brique}"


def get_all_briques_config() -> Dict[str, Dict[str, Any]]:
    """
    Retourne la configuration complète de toutes les briques.
    Utilisé par le Hub pour afficher toutes les briques.
    """
    config = _load_config()
    nas_ip = get_nas_ip()

    briques = {
        "backup": {
            "name": "Backup",
            "description": "Ingest sécurisé des cartes mémoire",
            "api_url": f"http://{get_container_name('backup', 'api')}:{get_port('backup', 'api')}",
            "dashboard_url": f"http://{nas_ip}:{get_port('backup', 'dash')}",
            "pwa_url": f"http://{nas_ip}:{get_port('backup', 'pwa')}",
            "icon": "💾",
            "port": get_port("backup", "dash")
        },
        "prep": {
            "name": "Preparation",
            "description": "Filtrage, organisation et génération de proxies",
            "api_url": f"http://ogmit-prep:{get_port('prep', 'api')}",
            "dashboard_url": f"http://{nas_ip}:{get_port('prep', 'dash')}",
            "icon": "🎬",
            "port": get_port("prep", "dash")
        },
        "notes": {
            "name": "Notes",
            "description": "Notes terrain et uploads invités (PWA Offline)",
            "api_url": f"http://ogmit-notes:{get_port('notes', 'api')}",
            "dashboard_url": f"http://{nas_ip}:{get_port('notes', 'pwa')}",  # Notes n'a pas de dash, utilise la PWA
            "pwa_url": f"http://{nas_ip}:{get_port('notes', 'pwa')}",
            "icon": "📝",
            "port": get_port("notes", "pwa")
        },
        "edit": {
            "name": "Edit",
            "description": "Génération XML FCP7 pour Premiere Pro",
            "api_url": f"http://ogmit-edit:{get_port('edit', 'api')}",
            "dashboard_url": f"http://{nas_ip}:{get_port('edit', 'dash')}",
            "icon": "📦",
            "port": get_port("edit", "dash")
        }
    }

    return briques
