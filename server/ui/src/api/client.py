"""
Client API pour le Dashboard O-GMIT
Fonctions d'appels HTTP vers l'API backend
"""
import time
import logging
import requests
import streamlit as st

logger = logging.getLogger(__name__)


def get_auth_headers():
    """Retourne les headers avec token API (session ou env)."""
    # Priorité 1: Token en session (entré par l'utilisateur)
    if "auth_token" in st.session_state and st.session_state.auth_token:
        return {"X-API-Token": st.session_state.auth_token}
    # Priorité 2: Token en variable d'environnement (pour usage local/admin)
    import os
    api_token = os.environ.get("API_TOKEN", "")
    if api_token:
        return {"X-API-Token": api_token}
    return {}


def fetch_state(api_url: str):
    """
    Fetch avec retry automatique et tracking des échecs.

    Args:
        api_url: URL de base de l'API

    Returns:
        dict ou None en cas d'échec
    """
    max_retries = 2
    retry_delay = 0.5  # secondes
    state_endpoint = f"{api_url}/api/state"

    for attempt in range(max_retries + 1):
        try:
            resp = requests.get(state_endpoint, headers=get_auth_headers(), timeout=2)
            if resp.status_code == 200:
                # Succès: reset le compteur d'échecs
                st.session_state.api_failure_count = 0
                st.session_state.api_last_success = time.time()
                return resp.json()
        except requests.exceptions.Timeout:
            if attempt < max_retries:
                time.sleep(retry_delay)
                continue
        except requests.exceptions.ConnectionError:
            if attempt < max_retries:
                time.sleep(retry_delay)
                continue
        except Exception:
            pass

    # Échec après tous les retries
    st.session_state.api_failure_count = st.session_state.get("api_failure_count", 0) + 1
    return None


def send_action(api_url: str, job_id: str, status: str):
    """Envoie une action (pause, resume, cancel) sur un job."""
    try:
        requests.post(
            f"{api_url}/api/jobs/update/{job_id}",
            json={"status": status},
            headers=get_auth_headers(),
            timeout=1
        )
    except:
        pass


def send_archive(api_url: str, job_id: str):
    """Archive un job terminé."""
    try:
        requests.post(
            f"{api_url}/api/admin/archive/{job_id}",
            headers=get_auth_headers(),
            timeout=1
        )
    except:
        pass


def send_create(api_url: str, payload: dict):
    """Crée un nouveau job."""
    try:
        requests.post(
            f"{api_url}/api/jobs/create",
            json=payload,
            headers=get_auth_headers(),
            timeout=1
        )
    except:
        pass


def send_clean(api_url: str):
    """Nettoie les jobs terminés."""
    try:
        requests.post(
            f"{api_url}/api/admin/clean?force_all=true",
            headers=get_auth_headers(),
            timeout=1
        )
    except:
        pass


def send_backup(api_url: str):
    """Force une sauvegarde de l'état."""
    try:
        requests.post(
            f"{api_url}/api/admin/backup",
            headers=get_auth_headers(),
            timeout=1
        )
    except:
        pass


def send_clean_agents(api_url: str):
    """Nettoie les agents inactifs."""
    try:
        requests.post(
            f"{api_url}/api/admin/clean_agents",
            headers=get_auth_headers(),
            timeout=1
        )
    except:
        pass


def send_unarchive(api_url: str):
    """Désarchive tous les jobs."""
    try:
        requests.post(
            f"{api_url}/api/admin/unarchive",
            headers=get_auth_headers(),
            timeout=1
        )
    except:
        pass


def fetch_blocked_devices(api_url: str) -> list:
    """Récupère la liste des devices bloqués depuis l'API."""
    try:
        resp = requests.get(
            f"{api_url}/api/admin/blocked-devices",
            headers=get_auth_headers(),
            timeout=3
        )
        if resp.status_code == 200:
            return resp.json().get("blocked", [])
    except:
        pass
    return []


def clear_all_blocked_devices(api_url: str) -> bool:
    """Supprime tous les blocages (reset d'urgence)."""
    try:
        resp = requests.post(
            f"{api_url}/api/admin/clear-all-blocks",
            headers=get_auth_headers(),
            timeout=3
        )
        return resp.status_code == 200
    except:
        return False


def add_official_entry(api_url: str, entry_type: str, name: str) -> bool:
    """
    Ajoute un cadreur ou une caméra à la liste OFFICIELLE.

    Args:
        api_url: URL de base de l'API
        entry_type: "operators" ou "cameras"
        name: Nom à ajouter

    Returns:
        True si ajouté avec succès
    """
    try:
        resp = requests.post(
            f"{api_url}/api/config/{entry_type}",
            json={"name": name, "official": True},
            headers=get_auth_headers(),
            timeout=2
        )
        return resp.status_code == 200
    except:
        return False
