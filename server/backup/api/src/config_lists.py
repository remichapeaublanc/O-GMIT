"""
Module de gestion des listes dynamiques (cadreurs, cameras)
O-GMIT v10.1 - Configuration centralisee

Ce module gere:
- Listes officielles editables manuellement (operators.json, cameras.json)
- Entrees custom ajoutees a la volee (custom_entries.json)
- Validation des dates de tournage
"""

import os
import json
import logging
import threading
import time
from datetime import date, timedelta
from typing import Dict, Any, List, Optional
import yaml

logger = logging.getLogger(__name__)

# Chemins des fichiers de configuration
CONFIG_DIR = os.environ.get("CONFIG_FILE_PATH", "/app/config").replace("/settings.yaml", "")
if CONFIG_DIR.endswith("settings.yaml"):
    CONFIG_DIR = os.path.dirname(CONFIG_DIR)

OPERATORS_FILE = os.path.join(CONFIG_DIR, "operators.json")
CAMERAS_FILE = os.path.join(CONFIG_DIR, "cameras.json")
CUSTOM_ENTRIES_FILE = os.path.join(CONFIG_DIR, "custom_entries.json")
SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.yaml")
CLIENT_CONFIG_FILE = os.path.join(CONFIG_DIR, "client_config.json")
GUEST_EMAILS_FILE = os.path.join(CONFIG_DIR, "guest_emails.json")

# Lock pour les ecritures concurrentes
_config_lock = threading.RLock()


def _load_json_file(filepath: str, default: dict) -> dict:
    """Charge un fichier JSON, retourne default si erreur."""
    if not os.path.exists(filepath):
        logger.warning(f"Fichier config absent: {filepath}, utilisation des valeurs par defaut")
        return default
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Erreur lecture {filepath}: {e}")
        return default


def _save_json_file(filepath: str, data: dict) -> bool:
    """Sauvegarde un fichier JSON."""
    try:
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        logger.error(f"Erreur ecriture {filepath}: {e}")
        return False


def _load_settings() -> dict:
    """Charge le fichier settings.yaml."""
    if not os.path.exists(SETTINGS_FILE):
        return {}
    try:
        with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception as e:
        logger.error(f"Erreur lecture settings.yaml: {e}")
        return {}


# ============================================================
# FONCTIONS PUBLIQUES - LECTURE DES LISTES
# ============================================================

def get_operators() -> List[str]:
    """
    Retourne la liste des cadreurs officiels.
    """
    data = _load_json_file(OPERATORS_FILE, {"operators": []})
    return data.get("operators", [])


def get_cameras() -> List[str]:
    """
    Retourne la liste des cameras officielles.
    """
    data = _load_json_file(CAMERAS_FILE, {"cameras": []})
    return data.get("cameras", [])


def get_custom_entries() -> Dict[str, List[str]]:
    """
    Retourne les entrees custom (ajoutees a la volee).
    Format: {"custom_operators": [...], "custom_cameras": [...]}
    """
    data = _load_json_file(CUSTOM_ENTRIES_FILE, {
        "custom_operators": [],
        "custom_cameras": []
    })
    return {
        "custom_operators": data.get("custom_operators", []),
        "custom_cameras": data.get("custom_cameras", [])
    }


def get_all_lists() -> Dict[str, Any]:
    """
    Retourne toutes les listes combinees.

    Format retourne:
    {
        "operators": ["REMI", "SANDRO", ...],          # Officiels uniquement
        "cameras": ["FX3", "FX6", ...],               # Officiels uniquement
        "custom_operators": ["NOUVEAU_CADREUR", ...], # Ajoutes a la volee
        "custom_cameras": ["NOUVELLE_CAM", ...],      # Ajoutes a la volee
        "all_operators": [...],                        # Officiels + Custom
        "all_cameras": [...]                           # Officiels + Custom
    }
    """
    operators = get_operators()
    cameras = get_cameras()
    custom = get_custom_entries()

    # Fusionner sans doublons, en gardant l'ordre (officiels d'abord)
    all_operators = operators.copy()
    for op in custom.get("custom_operators", []):
        if op.upper() not in [o.upper() for o in all_operators]:
            all_operators.append(op)

    all_cameras = cameras.copy()
    for cam in custom.get("custom_cameras", []):
        if cam.upper() not in [c.upper() for c in all_cameras]:
            all_cameras.append(cam)

    return {
        "operators": operators,
        "cameras": cameras,
        "custom_operators": custom.get("custom_operators", []),
        "custom_cameras": custom.get("custom_cameras", []),
        "all_operators": all_operators,
        "all_cameras": all_cameras
    }


# ============================================================
# FONCTIONS PUBLIQUES - AJOUT D'ENTREES
# ============================================================

def _find_unique_name_with_suffix(base_name: str, existing_list: List[str]) -> str:
    """
    Trouve un nom unique en ajoutant un suffixe _01, _02, etc. si necessaire.
    Gere les homonymes (ex: deux personnes nommees "HERVE" -> HERVE, HERVE_02).

    Args:
        base_name: Nom de base (ex: "HERVE")
        existing_list: Liste des noms existants

    Returns:
        Nom unique (ex: "HERVE" ou "HERVE_02")
    """
    existing_upper = [n.upper() for n in existing_list]

    # Si le nom n'existe pas, on le retourne tel quel
    if base_name.upper() not in existing_upper:
        return base_name

    # Sinon, on cherche le prochain suffixe disponible
    # On commence a _02 car le premier homonyme garde son nom original
    index = 2
    while True:
        candidate = f"{base_name}_{index:02d}"
        if candidate.upper() not in existing_upper:
            return candidate
        index += 1
        if index > 99:  # Securite anti-boucle infinie
            return f"{base_name}_{int(time.time())}"


def add_custom_operator(name: str, allow_homonym: bool = True) -> Dict[str, Any]:
    """
    Ajoute un cadreur custom (a la volee, depuis PWA).
    Ne modifie pas la liste officielle.

    Si le nom existe deja (officiel ou custom) et allow_homonym=True,
    un suffixe _02, _03 etc. sera ajoute pour gerer les homonymes.

    Args:
        name: Nom du cadreur
        allow_homonym: Si True, ajoute un suffixe pour les homonymes

    Returns:
        {"success": True/False, "message": "...", "added": True/False, "final_name": "..."}
    """
    if not name or not name.strip():
        return {"success": False, "message": "Nom vide", "added": False, "final_name": ""}

    name = name.strip().upper()

    # Verifier s'il existe deja dans les officiels
    officials = get_operators()

    with _config_lock:
        custom = _load_json_file(CUSTOM_ENTRIES_FILE, {
            "custom_operators": [],
            "custom_cameras": []
        })
        custom_ops = custom.get("custom_operators", [])

        # Construire la liste complete pour verifier les doublons
        all_existing = officials + custom_ops

        # Verifier si le nom exact existe deja
        if name in [o.upper() for o in all_existing]:
            if not allow_homonym:
                # Pas d'homonyme autorise, on refuse
                if name in [o.upper() for o in officials]:
                    return {"success": True, "message": "Cadreur deja dans la liste officielle", "added": False, "final_name": name}
                else:
                    return {"success": True, "message": "Cadreur deja dans la liste custom", "added": False, "final_name": name}
            else:
                # Homonyme autorise, on trouve un nom unique avec suffixe
                name = _find_unique_name_with_suffix(name, all_existing)

        # Ajouter
        if "custom_operators" not in custom:
            custom["custom_operators"] = []
        custom["custom_operators"].append(name)

        if _save_json_file(CUSTOM_ENTRIES_FILE, custom):
            logger.info(f"Nouveau cadreur custom ajoute: {name}")
            return {"success": True, "message": f"Cadreur '{name}' ajoute", "added": True, "final_name": name}
        else:
            return {"success": False, "message": "Erreur sauvegarde", "added": False, "final_name": ""}


def add_custom_camera(name: str, allow_homonym: bool = False) -> Dict[str, Any]:
    """
    Ajoute une camera custom (a la volee, depuis PWA).
    Ne modifie pas la liste officielle.

    Note: Pour les cameras, allow_homonym=False par defaut car il n'y a pas
    vraiment de raison d'avoir deux cameras avec le meme nom.

    Args:
        name: Nom de la camera
        allow_homonym: Si True, ajoute un suffixe pour les homonymes

    Returns:
        {"success": True/False, "message": "...", "added": True/False, "final_name": "..."}
    """
    if not name or not name.strip():
        return {"success": False, "message": "Nom vide", "added": False, "final_name": ""}

    name = name.strip().upper()

    # Verifier s'il existe deja dans les officiels
    officials = get_cameras()

    with _config_lock:
        custom = _load_json_file(CUSTOM_ENTRIES_FILE, {
            "custom_operators": [],
            "custom_cameras": []
        })
        custom_cams = custom.get("custom_cameras", [])

        # Construire la liste complete pour verifier les doublons
        all_existing = officials + custom_cams

        # Verifier si le nom exact existe deja
        if name in [c.upper() for c in all_existing]:
            if not allow_homonym:
                if name in [c.upper() for c in officials]:
                    return {"success": True, "message": "Camera deja dans la liste officielle", "added": False, "final_name": name}
                else:
                    return {"success": True, "message": "Camera deja dans la liste custom", "added": False, "final_name": name}
            else:
                name = _find_unique_name_with_suffix(name, all_existing)

        # Ajouter
        if "custom_cameras" not in custom:
            custom["custom_cameras"] = []
        custom["custom_cameras"].append(name)

        if _save_json_file(CUSTOM_ENTRIES_FILE, custom):
            logger.info(f"Nouvelle camera custom ajoutee: {name}")
            return {"success": True, "message": f"Camera '{name}' ajoutee", "added": True, "final_name": name}
        else:
            return {"success": False, "message": "Erreur sauvegarde", "added": False, "final_name": ""}


def add_official_operator(name: str) -> Dict[str, Any]:
    """
    Ajoute un cadreur a la liste officielle.
    A utiliser depuis l'agent macOS ou l'admin.

    Returns:
        {"success": True/False, "message": "...", "added": True/False}
    """
    if not name or not name.strip():
        return {"success": False, "message": "Nom vide", "added": False}

    name = name.strip().upper()

    with _config_lock:
        data = _load_json_file(OPERATORS_FILE, {"operators": []})

        # Verifier s'il existe deja
        if name in [o.upper() for o in data.get("operators", [])]:
            return {"success": True, "message": "Cadreur deja dans la liste", "added": False}

        # Ajouter
        if "operators" not in data:
            data["operators"] = []
        data["operators"].append(name)

        if _save_json_file(OPERATORS_FILE, data):
            logger.info(f"Nouveau cadreur officiel ajoute: {name}")

            # Retirer des customs s'il y etait
            _remove_from_custom_list("custom_operators", name)

            return {"success": True, "message": f"Cadreur '{name}' ajoute a la liste officielle", "added": True}
        else:
            return {"success": False, "message": "Erreur sauvegarde", "added": False}


def add_official_camera(name: str) -> Dict[str, Any]:
    """
    Ajoute une camera a la liste officielle.
    A utiliser depuis l'agent macOS ou l'admin.

    Returns:
        {"success": True/False, "message": "...", "added": True/False}
    """
    if not name or not name.strip():
        return {"success": False, "message": "Nom vide", "added": False}

    name = name.strip().upper()

    with _config_lock:
        data = _load_json_file(CAMERAS_FILE, {"cameras": []})

        # Verifier s'il existe deja
        if name in [c.upper() for c in data.get("cameras", [])]:
            return {"success": True, "message": "Camera deja dans la liste", "added": False}

        # Ajouter
        if "cameras" not in data:
            data["cameras"] = []
        data["cameras"].append(name)

        if _save_json_file(CAMERAS_FILE, data):
            logger.info(f"Nouvelle camera officielle ajoutee: {name}")

            # Retirer des customs si elle y etait
            _remove_from_custom_list("custom_cameras", name)

            return {"success": True, "message": f"Camera '{name}' ajoutee a la liste officielle", "added": True}
        else:
            return {"success": False, "message": "Erreur sauvegarde", "added": False}


def _remove_from_custom_list(list_key: str, name: str):
    """Retire une entree des customs si elle y est (apres ajout officiel)."""
    custom = _load_json_file(CUSTOM_ENTRIES_FILE, {
        "custom_operators": [],
        "custom_cameras": []
    })

    name_upper = name.upper()
    original_list = custom.get(list_key, [])
    new_list = [item for item in original_list if item.upper() != name_upper]

    if len(new_list) != len(original_list):
        custom[list_key] = new_list
        _save_json_file(CUSTOM_ENTRIES_FILE, custom)
        logger.info(f"Entree '{name}' retiree de {list_key} (maintenant dans liste officielle)")


# ============================================================
# VALIDATION DATE DE TOURNAGE
# ============================================================

def get_max_days_past() -> int:
    """
    Retourne le nombre maximum de jours dans le passe autorises
    pour la date de tournage (depuis settings.yaml).

    Default: 14 jours
    """
    settings = _load_settings()
    date_config = settings.get("date_validation", {})
    return date_config.get("max_shoot_date_days_past", 14)


def validate_shoot_date(date_str: str) -> Dict[str, Any]:
    """
    Valide une date de tournage.

    Args:
        date_str: Date au format YYYY-MM-DD

    Returns:
        {
            "valid": True/False,
            "error": "message d'erreur si invalid",
            "date": "YYYY-MM-DD"
        }
    """
    try:
        # Parser la date
        parts = date_str.split("-")
        if len(parts) != 3:
            return {"valid": False, "error": "Format invalide (attendu: YYYY-MM-DD)", "date": date_str}

        year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
        shoot_date = date(year, month, day)
        today = date.today()

        # Verification: pas dans le futur
        if shoot_date > today:
            return {
                "valid": False,
                "error": "La date de tournage ne peut pas etre dans le futur",
                "date": date_str
            }

        # Verification: pas trop dans le passe
        max_days = get_max_days_past()
        oldest_allowed = today - timedelta(days=max_days)

        if shoot_date < oldest_allowed:
            return {
                "valid": False,
                "error": f"La date de tournage ne peut pas etre plus de {max_days} jours dans le passe",
                "date": date_str
            }

        return {"valid": True, "error": None, "date": date_str}

    except ValueError as e:
        return {"valid": False, "error": f"Date invalide: {e}", "date": date_str}
    except Exception as e:
        return {"valid": False, "error": f"Erreur validation: {e}", "date": date_str}


def get_date_config() -> Dict[str, Any]:
    """
    Retourne la configuration des dates de tournage.

    Returns:
        {
            "max_days_past": 14,
            "today": "2025-11-25",
            "min_date": "2025-11-11"  # today - max_days_past
        }
    """
    max_days = get_max_days_past()
    today = date.today()
    min_date = today - timedelta(days=max_days)

    return {
        "max_days_past": max_days,
        "today": today.strftime("%Y-%m-%d"),
        "min_date": min_date.strftime("%Y-%m-%d")
    }


# ============================================================
# CONFIGURATION CLIENT (PWA, UI)
# ============================================================

def get_urls_config() -> Dict[str, str]:
    """
    Retourne les URLs configurées dans settings.yaml.
    Source de vérité unique pour toutes les URLs externes.

    Returns:
        {
            "api": "https://api-ingest.example.com",
            "pwa": "https://ingest.example.com",
            "dashboard": "https://dashboard.example.com"
        }
    """
    settings = _load_settings()
    urls = settings.get("urls", {})

    # Fallbacks localhost si non configuré (échec explicite)
    return {
        "api": urls.get("api", "http://localhost:9001"),
        "pwa": urls.get("pwa", "http://localhost:8010"),
        "dashboard": urls.get("dashboard", "http://localhost:8501")
    }


def get_client_config() -> Dict[str, Any]:
    """
    Retourne la configuration pour les clients (PWA, Streamlit UI).

    Cette config contient:
    - urls: URLs des services (depuis settings.yaml - source de verite)
    - project_name: Nom du projet par defaut (retro-compatibilite)
    - projects: Liste des projets disponibles (v10.17)
    - server_urls: Liste des URLs serveur possibles (deprecated, utiliser urls.api)
    - pwa_settings: Parametres specifiques PWA
    - streamlit_settings: Parametres specifiques Streamlit

    Returns:
        Dict avec la configuration client
    """
    # Charger les URLs depuis settings.yaml (source de verite)
    urls = get_urls_config()

    default_config = {
        "project_name": "DEMO-PROJECT",
        "projects": [],  # v10.17: Liste des projets (si vide, utilise project_name)
        # Note: server_urls est deprecated, utiliser urls de settings.yaml
        "pwa_settings": {
            "allow_project_edit": False,
            "allow_server_edit": False,
            "auto_detect_server": True
        },
        "dashboard_settings": {
            "allow_project_edit": True,
            "project_field_style": "disabled"
        }
    }

    data = _load_json_file(CLIENT_CONFIG_FILE, default_config)

    # S'assurer que tous les champs requis existent
    for key, value in default_config.items():
        if key not in data:
            data[key] = value

    # v10.17: Construire la liste des projets si non definie
    # Si projects est vide, utiliser project_name comme seul projet
    if not data.get("projects"):
        data["projects"] = [data.get("project_name", "DEMO-PROJECT")]

    # v11.4.0: Ajouter les URLs depuis settings.yaml (source de verite unique)
    data["urls"] = urls

    return data


# ============================================================
# v13.6.0: COLLECTE EMAILS INVITES
# ============================================================

import re
from datetime import datetime

# Regex simple pour validation email
EMAIL_REGEX = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')


def add_guest_email(email: str, cadreur_nom: str = None, camera: str = None) -> Dict[str, Any]:
    """
    Enregistre l'email d'un invite apres un transfert reussi.
    Evite les doublons (case-insensitive).

    Args:
        email: Adresse email de l'invite
        cadreur_nom: Nom du cadreur (format NOM-NUMERO)
        camera: Nom de la camera utilisee

    Returns:
        {
            "success": True/False,
            "message": "...",
            "added": True/False,
            "email": "email normalise"
        }
    """
    if not email or not email.strip():
        return {"success": False, "message": "Email vide", "added": False, "email": ""}

    email = email.strip().lower()

    # Validation format email
    if not EMAIL_REGEX.match(email):
        return {"success": False, "message": "Format email invalide", "added": False, "email": email}

    with _config_lock:
        data = _load_json_file(GUEST_EMAILS_FILE, {"emails": []})
        emails_list = data.get("emails", [])

        # Verifier doublon (case-insensitive)
        existing_emails = [e.get("email", "").lower() for e in emails_list if isinstance(e, dict)]
        if email in existing_emails:
            return {"success": True, "message": "Email deja enregistre", "added": False, "email": email}

        # Ajouter avec timestamp et infos cadreur
        new_entry = {
            "email": email,
            "registered_at": datetime.now().isoformat(),
            "cadreur": cadreur_nom or "",
            "camera": camera or ""
        }
        emails_list.append(new_entry)
        data["emails"] = emails_list

        if _save_json_file(GUEST_EMAILS_FILE, data):
            logger.info(f"Nouvel email invite enregistre: {email} (cadreur: {cadreur_nom})")
            return {"success": True, "message": "Email enregistre", "added": True, "email": email}
        else:
            return {"success": False, "message": "Erreur sauvegarde", "added": False, "email": email}


def get_guest_emails() -> List[Dict[str, Any]]:
    """
    Retourne la liste des emails invites enregistres.

    Returns:
        Liste des emails avec timestamp
    """
    data = _load_json_file(GUEST_EMAILS_FILE, {"emails": []})
    return data.get("emails", [])
