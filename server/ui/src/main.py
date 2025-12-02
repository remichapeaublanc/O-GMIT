import os
import streamlit as st
import requests
import time
import math
import re  # Necessaire pour le parsing vitesse
from datetime import datetime, date, timedelta
from typing import Dict, Any, List

# --- Configuration ---
NAS_DATA_PATH = os.environ.get("NAS_DATA_PATH", "/data")  # Montage NAS dans le conteneur


# ============================================================
# STATISTIQUES SYSTÈME (v10.17)
# ============================================================

# Cache pour éviter trop de requêtes API
_system_stats_cache = {
    "data": None,
    "timestamp": 0
}


def fetch_system_stats(force_refresh: bool = False) -> dict:
    """
    Récupère les statistiques système via l'API.
    Cache de 5 secondes pour éviter trop de requêtes.

    Returns:
        dict avec: storage, network, system
    """
    global _system_stats_cache

    cache_ttl = 5  # secondes
    current_time = time.time()

    # Utiliser le cache si valide
    if not force_refresh and _system_stats_cache["data"]:
        if current_time - _system_stats_cache["timestamp"] < cache_ttl:
            return _system_stats_cache["data"]

    try:
        resp = requests.get(
            f"{API_URL}/api/system/stats",
            headers=get_auth_headers(),
            timeout=3
        )
        if resp.status_code == 200:
            data = resp.json()
            _system_stats_cache["data"] = data
            _system_stats_cache["timestamp"] = current_time
            return data
    except Exception as e:
        import logging
        logging.getLogger(__name__).debug(f"Erreur fetch_system_stats: {e}")

    # Fallback: retourner le cache même expiré, ou erreur
    if _system_stats_cache["data"]:
        return _system_stats_cache["data"]

    return {"error": "Impossible de récupérer les stats système"}


def format_bytes_speed(bytes_per_sec: int) -> str:
    """Formate un débit en bytes/sec en format lisible."""
    if bytes_per_sec < 1024:
        return f"{bytes_per_sec} o/s"
    elif bytes_per_sec < 1024 * 1024:
        return f"{bytes_per_sec / 1024:.1f} Ko/s"
    elif bytes_per_sec < 1024 * 1024 * 1024:
        return f"{bytes_per_sec / (1024 * 1024):.1f} Mo/s"
    else:
        return f"{bytes_per_sec / (1024 * 1024 * 1024):.2f} Go/s"


def clean_agent_name(raw_name: str) -> str:
    """
    Nettoie le nom de l'agent pour affichage.
    Retire les suffixes de sécurité comme " (192.168.x.x)", "[abc123]" ou "-abc123".

    Exemples:
        "MacBook Pro de Rémi (192.168.1.45)" -> "MacBook Pro de Rémi"
        "iMac-Studio [a1b2c3]" -> "iMac-Studio"
        "MacBook-Pro-Demo" -> "MacBook-Pro-Demo"
        "Mac-Mini" -> "Mac-Mini"
    """
    if not raw_name:
        return "Inconnu"
    # Retirer les suffixes IP entre parenthèses: " (192.168.x.x)"
    cleaned = re.sub(r'\s*\(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\)\s*$', '', raw_name)
    # Retirer les suffixes hash entre crochets: " [abc123]"
    cleaned = re.sub(r'\s*\[[a-fA-F0-9]+\]\s*$', '', cleaned)
    # Retirer les suffixes hash avec tiret: "-abc123" (4-6 caractères hexa en fin de nom)
    cleaned = re.sub(r'-[a-fA-F0-9]{4,6}$', '', cleaned)
    return cleaned.strip() or "Inconnu"
log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
API_URL = os.environ.get("API_URL", "http://localhost:9000")
API_TOKEN = os.environ.get("API_TOKEN", "")  # Token API pour auth (v9.0 Beta)
STATE_ENDPOINT = f"{API_URL}/api/state"
CREATE_JOB_ENDPOINT = f"{API_URL}/api/jobs/create"
CONFIG_LISTS_ENDPOINT = f"{API_URL}/api/config/lists"
CLIENT_CONFIG_ENDPOINT = f"{API_URL}/api/config/client"
TIMEOUTS_ENDPOINT = f"{API_URL}/api/config/timeouts"

# v10.18: Timeouts configurables - valeurs par défaut (seront mises à jour depuis l'API)
AGENT_TIMEOUT_SECONDS = 20  # Agent macOS - sera mis à jour depuis l'API
PWA_CLIENT_TIMEOUT_SECONDS = 300  # Clients PWA dans sidebar - 5 min par défaut
COOKIE_NAME = "ogmit_auth_token"  # UI-M04: Nom du cookie pour authentification

# Headers HTTP avec authentification (utilise session ou env)
def get_auth_headers():
    """Retourne les headers avec token API (session ou env)."""
    # Priorité 1: Token en session (entré par l'utilisateur)
    if "auth_token" in st.session_state and st.session_state.auth_token:
        return {"X-API-Token": st.session_state.auth_token}
    # Priorité 2: Token en variable d'environnement (pour usage local/admin)
    if API_TOKEN:
        return {"X-API-Token": API_TOKEN}
    return {}


# --- v10.18: CHARGEMENT DES TIMEOUTS DEPUIS L'API ---
def fetch_timeouts():
    """Charge les timeouts configurables depuis l'API et met à jour les globales."""
    global AGENT_TIMEOUT_SECONDS, PWA_CLIENT_TIMEOUT_SECONDS

    cache_key = "timeouts_cache"
    cache_time_key = "timeouts_time"

    # Cache valide 5 minutes (les timeouts changent rarement)
    if cache_key in st.session_state:
        cache_age = time.time() - st.session_state.get(cache_time_key, 0)
        if cache_age < 300:
            data = st.session_state[cache_key]
            AGENT_TIMEOUT_SECONDS = data.get("timeouts", {}).get("agent_macos", {}).get("disconnection", 20)
            return data

    try:
        resp = requests.get(TIMEOUTS_ENDPOINT, timeout=2)
        if resp.status_code == 200:
            data = resp.json()
            st.session_state[cache_key] = data
            st.session_state[cache_time_key] = time.time()
            # Mettre à jour les globales
            AGENT_TIMEOUT_SECONDS = data.get("timeouts", {}).get("agent_macos", {}).get("disconnection", 20)
            return data
    except Exception:
        pass

    return None


# --- CHARGEMENT DES LISTES DYNAMIQUES (v10.1) ---
# Utilise session_state pour éviter les rechargements agressifs
def fetch_config_lists(force_refresh=False):
    """Charge les listes de cadreurs et cameras depuis l'API."""
    cache_key = "config_lists_cache"
    cache_time_key = "config_lists_time"

    # UI-M03: Verifier si on a un cache valide (2 minutes au lieu de 5)
    if not force_refresh and cache_key in st.session_state:
        cache_age = time.time() - st.session_state.get(cache_time_key, 0)
        if cache_age < 120:  # 2 minutes (reduit de 5 min)
            return st.session_state[cache_key]

    # Charger depuis l'API
    try:
        resp = requests.get(CONFIG_LISTS_ENDPOINT, headers=get_auth_headers(), timeout=2)
        if resp.status_code == 200:
            data = resp.json()
            st.session_state[cache_key] = data
            st.session_state[cache_time_key] = time.time()
            return data
    except Exception as e:
        # UI-M04: Logger l'erreur au lieu de l'ignorer silencieusement
        import logging
        logging.getLogger(__name__).debug(f"Erreur fetch_config_lists: {e}")

    # Fallback si erreur (et garder l'ancien cache s'il existe)
    if cache_key in st.session_state:
        return st.session_state[cache_key]

    return {
        "operators": ["REMI", "SANDRO", "JAVIER"],
        "cameras": ["FX3", "FX6", "Ronin4D"],
        "all_operators": ["REMI", "SANDRO", "JAVIER"],
        "all_cameras": ["FX3", "FX6", "Ronin4D"],
        "date_config": {"max_days_past": 14}
    }


def refresh_config_lists():
    """Force le rechargement des listes ET de l'état complet depuis l'API."""
    fetch_config_lists(force_refresh=True)
    # v10.10 - Rafraîchir aussi l'état complet (jobs, drives, heartbeats)
    api_data = fetch_state()
    if api_data:
        st.session_state.job_state = api_data.get("jobs", [])
        st.session_state.drives = api_data.get("drives", {})
        st.session_state.heartbeats = api_data.get("heartbeats", {})
        st.session_state.pwa_clients = api_data.get("pwa_clients", {})
    st.toast("Interface rafraîchie !", icon="🔄")
    st.rerun()  # v10.17: Forcer le rafraîchissement de l'interface


def logout_user():
    """Déconnecte l'utilisateur en effaçant le token de session."""
    st.session_state.auth_verified = False
    st.session_state.auth_token = ""
    st.rerun()


def fetch_client_config():
    """Charge la config client (projet par defaut, permissions) depuis l'API."""
    cache_key = "client_config_cache"
    cache_time_key = "client_config_time"

    # Vérifier si on a un cache valide (10 minutes)
    if cache_key in st.session_state:
        cache_age = time.time() - st.session_state.get(cache_time_key, 0)
        if cache_age < 600:  # 10 minutes
            return st.session_state[cache_key]

    # Charger depuis l'API
    try:
        resp = requests.get(CLIENT_CONFIG_ENDPOINT, headers=get_auth_headers(), timeout=2)
        if resp.status_code == 200:
            data = resp.json()
            st.session_state[cache_key] = data
            st.session_state[cache_time_key] = time.time()
            return data
    except:
        pass

    # Fallback
    return {
        "project_name": "DEMO-PROJECT",
        "streamlit_settings": {
            "allow_project_edit": True,
            "project_field_style": "disabled"
        }
    }


st.set_page_config(page_title="O-GMIT Orchestrator", layout="wide", page_icon="🚀")

# v10.18: Charger les timeouts configurables depuis l'API
fetch_timeouts()

# Style CSS
st.markdown("""
<style>
    .stExpander > details > summary > span { font-weight: bold; font-size: 1.05em; }
    .block-container { padding-top: 2rem; }
    div[data-testid="stHorizontalBlock"] button {
        height: 2.5rem; padding-top: 0rem; padding-bottom: 0rem;
    }
    /* v10.12.3: Bouton primary en vert pastel (moins agressif) */
    .stButton > button[kind="primary"],
    button[data-testid="baseButton-primary"] {
        background-color: #4ade80 !important;
        border-color: #4ade80 !important;
        color: #1a1a2e !important;
    }
    .stButton > button[kind="primary"]:hover,
    button[data-testid="baseButton-primary"]:hover {
        background-color: #22c55e !important;
        border-color: #22c55e !important;
    }
</style>
""", unsafe_allow_html=True)


# ============================================================
# AUTHENTIFICATION PAR TOKEN (v10.3 Sécurité + Cookie)
# ============================================================

def verify_dashboard_token(token: str) -> bool:
    """Vérifie si le token est valide en appelant l'API."""
    if not token:
        return False
    try:
        resp = requests.get(
            f"{API_URL}/api/state",
            headers={"X-API-Token": token},
            timeout=3
        )
        return resp.status_code == 200
    except:
        return False


def get_session_token() -> str:
    """Retourne le token stocké en session, ou le token env si configuré."""
    # Priorité 1: Token en session (entré par l'utilisateur)
    if "auth_token" in st.session_state and st.session_state.auth_token:
        return st.session_state.auth_token
    # Priorité 2: Token en variable d'environnement (pour usage local/admin)
    if API_TOKEN:
        return API_TOKEN
    return ""


def inject_cookie_reader():
    """
    Injecte du JavaScript pour lire le cookie et le passer en query param.
    Workaround car Streamlit ne peut pas lire les cookies côté serveur.
    """
    js_code = f"""
    <script>
        (function() {{
            // Vérifier si on a déjà le token en query param
            const urlParams = new URLSearchParams(window.location.search);
            if (urlParams.has('_token')) {{
                return; // Déjà présent, ne rien faire
            }}

            // Lire le cookie
            const cookies = document.cookie.split(';');
            let token = null;
            for (let cookie of cookies) {{
                const [name, value] = cookie.trim().split('=');
                if (name === '{COOKIE_NAME}') {{
                    token = decodeURIComponent(value);
                    break;
                }}
            }}

            // Si cookie trouvé, rediriger avec le token en query param
            if (token && token.length > 0) {{
                const url = new URL(window.location.href);
                url.searchParams.set('_token', token);
                window.location.replace(url.toString());
            }}
        }})();
    </script>
    """
    st.components.v1.html(js_code, height=0)


def clear_token_from_url():
    """Nettoie le token de l'URL après lecture (sécurité)."""
    js_code = """
    <script>
        (function() {
            const url = new URL(window.location.href);
            if (url.searchParams.has('_token')) {
                url.searchParams.delete('_token');
                window.history.replaceState({}, document.title, url.toString());
            }
        })();
    </script>
    """
    st.components.v1.html(js_code, height=0)


def show_login_page():
    """Affiche la page de connexion."""
    st.title("🔐 O-GMIT Dashboard")
    st.markdown("---")

    st.markdown("""
    ### Accès sécurisé
    Entrez votre token API pour accéder au dashboard.
    """)

    with st.form("login_form"):
        token_input = st.text_input(
            "Token API",
            type="password",
            placeholder="beta_votrenom_xxxxxxxxxxxx",
            help="Token fourni par l'administrateur"
        )
        submit = st.form_submit_button("🔓 Se connecter", use_container_width=True)

        if submit:
            if verify_dashboard_token(token_input):
                st.session_state.auth_token = token_input
                st.session_state.auth_verified = True
                st.rerun()
            else:
                st.error("❌ Token invalide ou serveur inaccessible")

    st.markdown("---")
    st.caption("O-GMIT Orchestrator v10.17.12 • Accès réservé aux utilisateurs autorisés")


# Vérification de l'authentification
if "auth_verified" not in st.session_state:
    st.session_state.auth_verified = False

# Priorité 1: Si token en env (usage local), auto-valider
if API_TOKEN and not st.session_state.auth_verified:
    if verify_dashboard_token(API_TOKEN):
        st.session_state.auth_verified = True
        st.session_state.auth_token = API_TOKEN

# Priorité 2: Si token en query param URL (pour développement)
# Usage: http://192.168.1.200:8501/?token=beta_xxx_yyy
if not st.session_state.auth_verified:
    url_token = st.query_params.get("token")
    if url_token:
        if verify_dashboard_token(url_token):
            st.session_state.auth_verified = True
            st.session_state.auth_token = url_token

# Si pas authentifié, afficher la page de login
if not st.session_state.auth_verified:
    show_login_page()
    st.stop()


# ============================================================
# DASHBOARD PRINCIPAL (après authentification)
# ============================================================

# --- 1. INITIALISATION DU SSOT ---
if 'job_state' not in st.session_state:
    st.session_state.job_state = []
if 'drives' not in st.session_state:
    st.session_state.drives = {}
if 'heartbeats' not in st.session_state:
    st.session_state.heartbeats = {}
if 'pwa_clients' not in st.session_state:
    st.session_state.pwa_clients = {}  # v10.2 - Clients PWA actifs
# v10.13.1: hidden_jobs supprimé - on utilise visible: false côté serveur uniquement
if 'pending_archive_job_id' not in st.session_state:
    st.session_state.pending_archive_job_id = None
if 'pending_archive_action' not in st.session_state:
    st.session_state.pending_archive_action = None  # "archive" ou "delete"
if 'pending_delete_job_id' not in st.session_state:
    st.session_state.pending_delete_job_id = None  # v10.19: Suppression définitive job bloqué
if 'pending_edit_metadata_job_id' not in st.session_state:
    st.session_state.pending_edit_metadata_job_id = None  # v10.17 - F01: Modification métadonnées
if 'last_known_drives' not in st.session_state:
    st.session_state.last_known_drives = set()
# UI-M02: Tracking des actions en attente pour eviter race condition avec refresh
if 'pending_actions' not in st.session_state:
    st.session_state.pending_actions = {}  # {job_id: {"action": "PAUSE", "timestamp": time.time()}}


# --- UTILITAIRES ---

def parse_speed_to_mb(speed_str):
    if not speed_str or speed_str == "N/A": return 0.0
    try:
        s = speed_str.upper().replace("/S", "").strip()
        if "KB" in s: return float(re.findall(r"[\d\.]+", s)[0]) / 1024
        if "MB" in s: return float(re.findall(r"[\d\.]+", s)[0])
        if "GB" in s: return float(re.findall(r"[\d\.]+", s)[0]) * 1024
        return 0.0
    except:
        return 0.0


def format_speed_fr(speed_str):
    if not speed_str or speed_str == "N/A": return "N/A"
    return speed_str.replace("MB/s", " Mo/s").replace("GB/s", " Go/s").replace("KB/s", " Ko/s")


def format_eta(eta_str):
    if not eta_str or eta_str == "N/A" or eta_str == "Calcul...":
        return "", eta_str

    try:
        parts = list(map(int, eta_str.split(':')))
        total_seconds = 0

        # Calcul distinct selon le format reçu de Rsync
        if len(parts) == 3:  # Format H:M:S
            total_seconds = parts[0] * 3600 + parts[1] * 60 + parts[2]
        elif len(parts) == 2:  # Format M:S
            total_seconds = parts[0] * 60 + parts[1]

        # Calcul pour le format Compact (Arrondi supérieur en minutes)
        total_minutes = math.ceil(total_seconds / 60)
        hours = math.floor(total_minutes / 60)

        if hours > 0:
            compact = f"[~{hours} h]"
        else:
            compact = f"[~{total_minutes} m]"

        # Format Verbose
        if len(parts) == 3:
            verbose = f"{parts[0]} h {parts[1]} min {parts[2]} s"
        else:
            verbose = f"{parts[0]} min {parts[1]} s"

        return compact, verbose

    except:
        return "", eta_str


def format_section_stats(jobs, section_name="Aujourd'hui"):
    """
    Génère un résumé intelligent textuel pour une section.
    N'affiche que les compteurs > 0.

    Ex: "1 en cours, 5 réussies, 1 en erreur, dont 3 archivées" pour Aujourd'hui
        "10 réussies, 2 en erreur, dont 4 d'aujourd'hui" pour Historique
    """
    if not jobs:
        return "0"

    # v10.12.3: Comptage des tâches en cours (RUNNING, PAUSED, VERIFYING, etc.)
    # v10.13.1: Ajout CANCELLING dans les statuts en cours
    running_statuses = {'RUNNING', 'PAUSED', 'PAUSING', 'RESUMING', 'VERIFYING_SERVER', 'PENDING', 'DISCONNECTED', 'CANCELLING'}
    running_count = len([j for j in jobs if j.get('status') in running_statuses])
    success_count = len([j for j in jobs if j.get('status') == 'VERIFIED_OK'])
    # v10.13.1: Ajout TRANSFER_ERROR dans les statuts d'erreur
    error_statuses = {'FAILED', 'CORRUPTED', 'FAILED_EJECT', 'CANCELLED', 'TRANSFER_ERROR'}
    error_count = len([j for j in jobs if j.get('status') in error_statuses])

    parts = []

    # v10.12.3: En cours (en premier pour visibilité)
    if running_count > 0:
        parts.append(f"{running_count} en cours")

    # Succès
    if success_count > 0:
        parts.append(f"{success_count} réussie" + ("s" if success_count > 1 else ""))

    # Erreurs
    if error_count > 0:
        parts.append(f"{error_count} en erreur")

    # Pour "Aujourd'hui" : nombre d'archivées
    if section_name == "Aujourd'hui":
        archived_count = len([j for j in jobs if j.get('archived', False)])
        if archived_count > 0:
            parts.append(f"dont {archived_count} archivée" + ("s" if archived_count > 1 else ""))

    # Pour "Historique" : nombre d'aujourd'hui
    elif section_name == "Historique":
        today_str = date.today().strftime("%Y-%m-%d")
        today_count = len([j for j in jobs if
            str(j.get('created_at', '')).startswith(today_str) or
            (isinstance(j.get('created_at'), (int, float)) and
             datetime.fromtimestamp(j['created_at']).strftime("%Y-%m-%d") == today_str)])
        if today_count > 0:
            parts.append(f"dont {today_count} d'aujourd'hui")

    return ", ".join(parts) if parts else f"{len(jobs)}"


# --- FONCTIONS HUMANISATION DEBUG ---
def humanize_timestamp(ts):
    """Convertit un timestamp float en chaîne lisible."""
    if isinstance(ts, (int, float)) and ts > 0:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    return ts


def prepare_human_debug_view(state_heartbeats, state_drives, state_jobs):
    """Crée une copie des données formatée pour la lecture humaine."""
    debug_view = {}

    # 1. Heartbeats (Triés par date décroissante)
    if state_heartbeats:
        sorted_hb = sorted(state_heartbeats.items(), key=lambda item: item[1], reverse=True)
        debug_view["heartbeats"] = {k: humanize_timestamp(v) for k, v in sorted_hb}

    # 2. Drives
    if state_drives:
        debug_view["drives"] = state_drives

    # 3. Jobs (Triés par date décroissante : le plus récent en haut)
    if state_jobs:
        jobs_human = []
        # CORRECTIF v10.8 : On trie explicitement au lieu d'inverser aveuglément
        # On s'assure d'avoir les plus récents (timestamp le plus grand) en premier
        sorted_jobs = sorted(state_jobs, key=lambda x: x.get('created_at', 0), reverse=True)

        for job in sorted_jobs:
            job_copy = job.copy()
            for field in ['created_at', 'updated_at']:
                if field in job_copy:
                    job_copy[field] = humanize_timestamp(job_copy[field])
            jobs_human.append(job_copy)
        debug_view["jobs"] = jobs_human

    return debug_view


# --- DETECTION DISQUES ---
def check_for_new_drives(api_drives):
    if not api_drives: return

    current_set = set()
    drive_names = {}

    for agent_id, drives_list in api_drives.items():
        for d in drives_list:
            unique_id = f"{agent_id}|{d['mountpoint']}"
            current_set.add(unique_id)
            drive_names[unique_id] = d['name']

    previous_set = st.session_state.last_known_drives
    new_drives = current_set - previous_set

    for unique_id in new_drives:
        if previous_set:
            name = drive_names.get(unique_id, "Inconnu")
            agent = unique_id.split('|')[0]
            st.toast(f"💾 Nouvelle carte détectée : **{name}** sur {agent}", icon="🔔")

    st.session_state.last_known_drives = current_set


# --- FONCTIONS API ---

# UI-M05: Compteur de tentatives echouees pour afficher un warning
if 'api_failure_count' not in st.session_state:
    st.session_state.api_failure_count = 0
if 'api_last_success' not in st.session_state:
    st.session_state.api_last_success = None


def fetch_state():
    """
    UI-M05: Fetch avec retry automatique et tracking des echecs.
    """
    import time as time_module

    max_retries = 2
    retry_delay = 0.5  # secondes

    for attempt in range(max_retries + 1):
        try:
            resp = requests.get(STATE_ENDPOINT, headers=get_auth_headers(), timeout=2)
            if resp.status_code == 200:
                # Succes: reset le compteur d'echecs
                st.session_state.api_failure_count = 0
                st.session_state.api_last_success = time_module.time()
                return resp.json()
        except requests.exceptions.Timeout:
            if attempt < max_retries:
                time_module.sleep(retry_delay)
                continue
        except requests.exceptions.ConnectionError:
            if attempt < max_retries:
                time_module.sleep(retry_delay)
                continue
        except Exception:
            pass

    # Echec apres tous les retries
    st.session_state.api_failure_count += 1
    return None


def send_action(job_id, status):
    try:
        requests.post(f"{API_URL}/api/jobs/update/{job_id}", json={"status": status}, headers=get_auth_headers(), timeout=1)
    except:
        pass


def send_archive(job_id):
    try:
        requests.post(f"{API_URL}/api/admin/archive/{job_id}", headers=get_auth_headers(), timeout=1)
    except:
        pass


def send_create(payload):
    try:
        requests.post(CREATE_JOB_ENDPOINT, json=payload, headers=get_auth_headers(), timeout=1)
    except:
        pass


def fetch_available_cards():
    """
    v10.17.2: Récupère les cartes disponibles avec leur statut de scan.
    Permet de savoir si une carte est en RESUME_AVAILABLE avant de lancer un job.
    """
    try:
        resp = requests.get(f"{API_URL}/api/cards/available", headers=get_auth_headers(), timeout=2)
        if resp.status_code == 200:
            return resp.json().get("cards", [])
    except:
        pass
    return []


def find_failed_job_for_drive(jobs, agent_id, mountpoint):
    """
    v10.17.2: Cherche un job FAILED/CANCELLED pour un drive spécifique.
    Utilisé pour proposer la reprise quand l'utilisateur clique "Lancer la sauvegarde".
    """
    # v10.18.2: Ajout de REPAIR_AVAILABLE pour les jobs CORRUPTED avec carte réinsérée
    RESUMABLE_STATUSES = {"FAILED", "TRANSFER_ERROR", "CORRUPTED", "CANCELLED", "RESUME_AVAILABLE", "REPAIR_AVAILABLE"}
    for job in reversed(jobs):
        if (job.get("agent_id") == agent_id and
            job.get("drive_mountpoint") == mountpoint and
            job.get("status") in RESUMABLE_STATUSES and
            not job.get("archived", False)):
            return job
    return None


def send_resume_job(job_id):
    """
    v10.17.2: Envoie la commande RESUME pour reprendre un job FAILED.
    """
    try:
        requests.post(f"{API_URL}/api/jobs/update/{job_id}",
                      json={"status": "RESUME", "error_message": ""},
                      headers=get_auth_headers(), timeout=1)
    except:
        pass


def send_force_new_job(job_id):
    """
    v10.17.2: Envoie la commande FORCE_NEW pour recommencer un job.
    """
    try:
        requests.post(f"{API_URL}/api/jobs/update/{job_id}",
                      json={"status": "FORCE_NEW", "error_message": ""},
                      headers=get_auth_headers(), timeout=1)
    except:
        pass


def send_reverify_job(job_id):
    """
    v10.18.2: Envoie la commande REVERIFY pour re-vérifier un job CORRUPTED.
    L'agent recalculera le manifest et le renverra au serveur pour vérification.
    """
    try:
        requests.post(f"{API_URL}/api/jobs/update/{job_id}",
                      json={"status": "REVERIFY", "error_message": ""},
                      headers=get_auth_headers(), timeout=1)
    except:
        pass


def find_duplicate_card_for_drive(available_cards, agent_id, mountpoint):
    """
    v10.17.4: Cherche si une carte est un DUPLICATE.
    Retourne les infos de la carte (avec original_job) si DUPLICATE, None sinon.
    """
    for card in available_cards:
        if (card.get("agent_id") == agent_id and
            card.get("mountpoint") == mountpoint and
            card.get("status") == "DUPLICATE"):
            return card
    return None


def find_delta_card_for_drive(available_cards, agent_id, mountpoint):
    """
    v10.17.4: Cherche si une carte est en DELTA_AVAILABLE.
    Retourne les infos de la carte si DELTA_AVAILABLE, None sinon.
    """
    for card in available_cards:
        if (card.get("agent_id") == agent_id and
            card.get("mountpoint") == mountpoint and
            card.get("status") == "DELTA_AVAILABLE"):
            return card
    return None


def send_clean():
    try:
        requests.post(f"{API_URL}/api/admin/clean?force_all=true", headers=get_auth_headers(), timeout=1)
    except:
        pass


def send_backup():
    try:
        requests.post(f"{API_URL}/api/admin/backup", headers=get_auth_headers(), timeout=1)
    except:
        pass


def send_clean_agents():
    try:
        requests.post(f"{API_URL}/api/admin/clean_agents", headers=get_auth_headers(), timeout=1)
    except:
        pass


def send_unarchive():
    try:
        requests.post(f"{API_URL}/api/admin/unarchive", headers=get_auth_headers(), timeout=1)
    except:
        pass


def send_delete_job(job_id: str) -> bool:
    """
    v10.19: Supprime définitivement un job du fichier JSON.
    À utiliser uniquement pour les jobs bloqués.
    """
    try:
        resp = requests.delete(
            f"{API_URL}/api/admin/job/{job_id}",
            headers=get_auth_headers(),
            timeout=5
        )
        return resp.status_code == 200
    except:
        return False


def fetch_blocked_devices():
    """v10.14: Récupère la liste des devices bloqués depuis l'API."""
    try:
        resp = requests.get(
            f"{API_URL}/api/admin/blocked-devices",
            headers=get_auth_headers(),
            timeout=3
        )
        if resp.status_code == 200:
            return resp.json().get("blocked", [])
    except:
        pass
    return []


def clear_all_blocked_devices():
    """v10.14: Supprime tous les blocages (reset d'urgence)."""
    try:
        resp = requests.post(
            f"{API_URL}/api/admin/clear-all-blocks",
            headers=get_auth_headers(),
            timeout=3
        )
        return resp.status_code == 200
    except:
        return False


def add_official_entry(entry_type: str, name: str) -> bool:
    """
    Ajoute un cadreur ou une camera à la liste OFFICIELLE.
    Utilisé par l'interface Streamlit (agent local macOS).

    Args:
        entry_type: "operators" ou "cameras"
        name: Nom à ajouter

    Returns:
        True si ajouté avec succès
    """
    try:
        resp = requests.post(
            f"{API_URL}/api/config/{entry_type}",
            json={"name": name, "official": True},  # official=True pour liste officielle
            headers=get_auth_headers(),
            timeout=2
        )
        return resp.status_code == 200
    except:
        return False


# --- LOGIQUE DE SYNCHRONISATION ---
def sync_state_with_api(api_data):
    if not api_data: return
    import time as time_module

    jobs = api_data.get("jobs", [])

    # UI-M02: Preserver l'etat des actions en attente pendant le refresh
    # et nettoyer les actions expir\u00e9es (plus de 10 secondes)
    current_time = time_module.time()
    expired_actions = []

    for job_id, action_info in st.session_state.pending_actions.items():
        if current_time - action_info.get("timestamp", 0) > 10:
            expired_actions.append(job_id)
        else:
            # Conserver l'etat "PENDING..." pour les actions recentes
            for job in jobs:
                if job['id'] == job_id:
                    # Verifier si le serveur a deja applique l'action
                    server_status = job.get('status', '')
                    expected_result = _get_expected_status_after_action(action_info.get("action"))
                    if server_status in expected_result:
                        # Action confirmee par le serveur, on peut nettoyer
                        expired_actions.append(job_id)
                    else:
                        # Action pas encore confirmee, garder le status "PENDING..."
                        job['status'] = action_info.get("display_status", "PENDING...")
                    break

    # Nettoyer les actions expirees ou confirmees
    for job_id in expired_actions:
        st.session_state.pending_actions.pop(job_id, None)

    st.session_state.job_state = jobs
    st.session_state.drives = api_data.get("drives", {})
    st.session_state.heartbeats = api_data.get("heartbeats", {})
    st.session_state.pwa_clients = api_data.get("pwa_clients", {})  # v10.2
    check_for_new_drives(st.session_state.drives)


def _get_expected_status_after_action(action):
    """UI-M02: Retourne les statuts attendus apres une action."""
    if action == "PAUSE":
        return {"PAUSED", "PAUSING"}
    elif action == "RESUME":
        return {"RUNNING", "TRANSFERRING", "RESUMING"}
    elif action == "CANCEL":
        return {"CANCELLED", "CANCELLING"}
    elif action == "RETRY":
        return {"RUNNING", "PENDING", "TRANSFERRING"}
    return set()


# --- CALLBACKS ---
# v10.13.1: Statuts d'erreur centralisés (utilisé partout)
ERROR_STATUSES = {"FAILED", "CORRUPTED", "FAILED_EJECT", "CANCELLED", "TRANSFER_ERROR"}


@st.dialog("Confirmation requise")
def confirm_archive_dialog():
    """
    v10.13.1: Dialog de confirmation unifié pour archiver OU supprimer une tâche en erreur.
    Le type d'action (archivage vs suppression) est déterminé par pending_archive_action.
    """
    job_id = st.session_state.get("pending_archive_job_id")
    action_type = st.session_state.get("pending_archive_action", "archive")  # "archive" ou "delete"

    if not job_id:
        st.error("Erreur: Aucun job sélectionné.")
        return

    # Trouver le job pour afficher des infos
    job = None
    for j in st.session_state.job_state:
        if j['id'] == job_id:
            job = j
            break

    if action_type == "delete":
        st.warning("🗑️ **Supprimer définitivement cette tâche en erreur ?**")
        st.caption("La tâche disparaîtra de l'interface mais restera dans les logs.")
        confirm_text = "Supprimer"
        confirm_icon = "🗑️"
        toast_msg = "Tâche supprimée de l'interface."
    else:
        st.warning("📦 **Archiver cette tâche en erreur ?**")
        st.caption("Avez-vous corrigé ou réparé le problème ?")
        st.caption("La tâche sera déplacée vers l'Historique.")
        confirm_text = "Archiver"
        confirm_icon = "📦"
        toast_msg = "Tâche archivée."

    if job:
        st.info(f"**{job.get('project_name')}** — {job.get('cadreur')} — Statut: `{job.get('status')}`")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("❌ Annuler", use_container_width=True):
            st.session_state.pending_archive_job_id = None
            st.session_state.pending_archive_action = None
            st.rerun()
    with col2:
        if st.button(f"✅ {confirm_text}", use_container_width=True, type="primary"):
            send_archive(job_id)
            st.session_state.pending_archive_job_id = None
            st.session_state.pending_archive_action = None
            st.toast(toast_msg, icon=confirm_icon)
            st.rerun()


@st.dialog("Supprimer définitivement")
def confirm_delete_job_dialog():
    """
    v10.19: Dialog de confirmation pour suppression définitive d'un job bloqué.
    Cette action est irréversible - le job est retiré du fichier JSON.
    """
    job_id = st.session_state.get("pending_delete_job_id")

    if not job_id:
        st.error("Erreur: Aucun job sélectionné.")
        return

    # Trouver le job pour afficher des infos
    job = None
    for j in st.session_state.job_state:
        if j['id'] == job_id:
            job = j
            break

    st.warning("🗑️ **Supprimer DÉFINITIVEMENT cette tâche bloquée ?**")
    st.caption("⚠️ Cette action est **irréversible**.")
    st.caption("Le job sera retiré du fichier JSON. Les fichiers sur le NAS ne seront PAS affectés.")

    if job:
        st.info(f"**{job.get('project_name', 'N/A')}** — {job.get('cadreur', 'N/A')} — Statut: `{job.get('status')}`")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("❌ Annuler", use_container_width=True, key="cancel_delete"):
            st.session_state.pending_delete_job_id = None
            st.rerun()
    with col2:
        if st.button("🗑️ Supprimer", use_container_width=True, type="primary", key="confirm_delete"):
            if send_delete_job(job_id):
                st.session_state.pending_delete_job_id = None
                st.toast("Tâche supprimée définitivement.", icon="🗑️")
                st.rerun()
            else:
                st.error("Erreur lors de la suppression.")


@st.dialog("Masquer toutes les erreurs")
def confirm_mass_delete_errors_dialog():
    """v10.13.1: Dialog de confirmation pour masquer toutes les erreurs d'un coup (admin)."""
    error_jobs = [j for j in st.session_state.job_state
                  if j.get('status') in ERROR_STATUSES and j.get('visible', True)]

    if not error_jobs:
        st.success("Aucune tâche en erreur à masquer.")
        return

    st.warning(f"🗑️ **Masquer {len(error_jobs)} tâche(s) en erreur ?**")
    st.caption("Toutes les tâches en erreur seront supprimées de l'interface.")
    st.caption("Elles resteront dans les logs JSON.")

    # Liste des jobs concernés
    for job in error_jobs[:5]:  # Afficher max 5
        st.write(f"• {job.get('project_name')} — {job.get('cadreur')} — `{job.get('status')}`")
    if len(error_jobs) > 5:
        st.caption(f"... et {len(error_jobs) - 5} autre(s)")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("❌ Annuler", use_container_width=True):
            st.rerun()
    with col2:
        if st.button("🗑️ Tout masquer", use_container_width=True, type="primary"):
            for job in error_jobs:
                send_archive(job['id'])
            st.toast(f"{len(error_jobs)} erreur(s) masquée(s).", icon="🗑️")
            st.rerun()


@st.dialog("Bloquer ce device ?")
def confirm_block_device_dialog():
    """v10.14: Dialog de confirmation pour bloquer un device (fingerprint + IP)."""
    job_id = st.session_state.get("pending_block_job_id")

    if not job_id:
        st.error("Erreur: Aucun job sélectionné.")
        return

    # Trouver le job pour afficher les infos device
    job = None
    for j in st.session_state.job_state:
        if j['id'] == job_id:
            job = j
            break

    if not job:
        st.error("Erreur: Job introuvable.")
        return

    device_id = job.get('device_id', 'N/A')
    local_ip = job.get('local_ip', 'N/A')
    token_name = job.get('agent_id', 'Inconnu')

    st.warning("🚫 **Bloquer ce device ?**")
    st.markdown(f"""
    - **Utilisateur:** `{token_name}`
    - **Device:** `{device_id}`
    """)
    st.caption("⚠️ Ce device ne pourra plus créer de transfert tant qu'il n'est pas débloqué.")
    st.caption("Le blocage s'applique par fingerprint.")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("❌ Annuler", use_container_width=True):
            st.session_state.pending_block_job_id = None
            st.rerun()
    with col2:
        if st.button("🚫 Bloquer", use_container_width=True, type="primary"):
            # Appeler l'API de blocage
            success = send_block_device(device_id, local_ip, token_name, job_id)
            st.session_state.pending_block_job_id = None
            if success:
                st.toast(f"Device {device_id} bloqué.", icon="🚫")
            else:
                st.toast("Erreur lors du blocage.", icon="❌")
            st.rerun()


def send_block_device(device_id, local_ip, token_name, job_id):
    """v10.14: Envoie la requête de blocage à l'API."""
    try:
        # v10.14.1: Utiliser API_URL (constante globale) au lieu de session_state
        resp = requests.post(
            f"{API_URL}/api/admin/block-device",
            json={
                "device_id": device_id,
                "local_ip": local_ip,
                "token_name": token_name,
                "job_id": job_id
            },
            headers=get_auth_headers(),  # v10.14.1: Utiliser get_auth_headers() pour cohérence
            timeout=5
        )
        if resp.status_code != 200:
            st.error(f"Erreur API ({resp.status_code}): {resp.text}")
        return resp.status_code == 200
    except Exception as e:
        st.error(f"Erreur: {e}")
        return False


def send_unblock_device(device_id=None, local_ip=None):
    """v10.14: Envoie la requête de déblocage à l'API."""
    try:
        # v10.14.1: Utiliser API_URL (constante globale) au lieu de session_state
        resp = requests.post(
            f"{API_URL}/api/admin/unblock-device",
            json={"device_id": device_id, "local_ip": local_ip},
            headers=get_auth_headers(),  # v10.14.1: Utiliser get_auth_headers() pour cohérence
            timeout=5
        )
        if resp.status_code != 200:
            st.error(f"Erreur API ({resp.status_code}): {resp.text}")
        return resp.status_code == 200
    except Exception as e:
        st.error(f"Erreur: {e}")
        return False


# ============================================================
# FONCTIONS API MODIFICATION MÉTADONNÉES (v10.17 - F01)
# ============================================================

def preview_metadata_update(job_id: str, cadreur: str = None, camera: str = None, shoot_date: str = None):
    """v10.17: Prévisualise une mise à jour de métadonnées sans l'exécuter."""
    try:
        payload = {}
        if cadreur is not None:
            payload["cadreur"] = cadreur
        if camera is not None:
            payload["camera"] = camera
        if shoot_date is not None:
            payload["shoot_date"] = shoot_date

        resp = requests.post(
            f"{API_URL}/api/jobs/{job_id}/metadata/preview",
            json=payload,
            headers=get_auth_headers(),
            timeout=5
        )
        if resp.status_code == 200:
            data = resp.json()
            # L'API retourne déjà "valid", sinon fallback sur "has_changes"
            if "valid" not in data:
                data["valid"] = data.get("has_changes", True)
            return data
        elif resp.status_code == 403:
            return {"valid": False, "error": "Permission refusée", "error_code": "FORBIDDEN"}
        elif resp.status_code == 400:
            # Erreur de validation - récupérer le message
            try:
                detail = resp.json().get("detail", "Erreur de validation")
            except:
                detail = resp.text or "Erreur de validation"
            return {"valid": False, "error": detail, "error_code": "VALIDATION_ERROR"}
        else:
            return {"valid": False, "error": f"Erreur API: {resp.status_code}", "error_code": "API_ERROR"}
    except Exception as e:
        return {"valid": False, "error": str(e), "error_code": "NETWORK_ERROR"}


def execute_metadata_update(job_id: str, cadreur: str = None, camera: str = None, shoot_date: str = None):
    """v10.17: Exécute la mise à jour des métadonnées et le déplacement des fichiers."""
    try:
        payload = {}
        if cadreur is not None:
            payload["cadreur"] = cadreur
        if camera is not None:
            payload["camera"] = camera
        if shoot_date is not None:
            payload["shoot_date"] = shoot_date

        resp = requests.patch(
            f"{API_URL}/api/jobs/{job_id}/metadata",
            json=payload,
            headers=get_auth_headers(),
            timeout=30  # Timeout plus long car déplacement de fichiers
        )
        if resp.status_code == 200:
            return resp.json()
        else:
            error_detail = resp.json().get("detail", "Erreur inconnue") if resp.text else "Erreur inconnue"
            return {"success": False, "error": error_detail}
    except Exception as e:
        return {"success": False, "error": str(e)}


def fetch_activity_log(limit: int = 50, days: int = 7):
    """v10.17: Récupère le log d'activité formaté (legacy)."""
    try:
        resp = requests.get(
            f"{API_URL}/api/activity-log/formatted",
            params={"limit": limit, "days": days},
            headers=get_auth_headers(),
            timeout=5
        )
        if resp.status_code == 200:
            return resp.json()
    except:
        pass
    return {"entries": [], "total": 0}


def fetch_unified_logs(
    limit: int = 100,
    level: str = None,
    source: str = None,
    category: str = None,
    search: str = None,
    since_hours: int = None
):
    """v10.18: Récupère les logs centralisés avec filtres avancés."""
    try:
        params = {"limit": limit}
        if level:
            params["level"] = level
        if source:
            params["source"] = source
        if category:
            params["category"] = category
        if search:
            params["search"] = search
        if since_hours:
            params["since_hours"] = since_hours

        resp = requests.get(
            f"{API_URL}/api/logs",
            params=params,
            headers=get_auth_headers(),
            timeout=5
        )
        if resp.status_code == 200:
            return resp.json()
    except:
        pass
    return {"entries": [], "total": 0, "filtered": 0, "levels_count": {}, "sources_count": {}}


# ============================================================
# DIALOG MODIFICATION MÉTADONNÉES (v10.17 - F01)
# ============================================================

@st.dialog("Modifier les métadonnées", width="large")
def edit_metadata_dialog():
    """
    v10.17: Dialog de modification des métadonnées d'une tâche réussie.
    Permet de changer cadreur, caméra, date et déplace les fichiers physiquement.
    """
    job_id = st.session_state.get("pending_edit_metadata_job_id")

    if not job_id:
        st.error("Erreur: Aucune tâche sélectionnée.")
        return

    # Trouver le job
    job = None
    for j in st.session_state.job_state:
        if j['id'] == job_id:
            job = j
            break

    if not job:
        st.error("Erreur: Tâche introuvable.")
        return

    # Vérifier le statut
    status = job.get('status', '')
    if status not in ['COMPLETED', 'VERIFIED_OK', 'EJECTED']:
        st.error(f"⚠️ Cette tâche ne peut pas être modifiée (statut: {status})")
        st.caption("Seules les tâches réussies peuvent être modifiées.")
        if st.button("Fermer"):
            st.session_state.pending_edit_metadata_job_id = None
            st.rerun()
        return

    # Charger les listes de cadreurs/caméras
    config_lists = fetch_config_lists()
    all_operators = config_lists.get("all_operators", [])
    all_cameras = config_lists.get("all_cameras", [])
    custom_operators = config_lists.get("custom_operators", [])
    custom_cameras = config_lists.get("custom_cameras", [])
    official_operators = config_lists.get("operators", [])
    official_cameras = config_lists.get("cameras", [])
    max_days_past = config_lists.get("date_config", {}).get("max_days_past", 14)

    # Valeurs actuelles
    current_cadreur = job.get('cadreur', '')
    current_camera = job.get('camera', '')
    current_date = job.get('shoot_date', '')
    current_path = job.get('final_path') or job.get('destination_path', '')

    st.markdown("**📁 Chemin actuel:**")
    st.code(current_path, language=None)

    # Construire les options pour les selectbox
    # Format: Officiels en haut, puis séparateur, puis customs, puis "Autre..."
    def build_options_list(officials, customs, current_value):
        options = list(officials)
        if customs:
            # Ajouter un séparateur visuel
            options.append("--- Ajoutés récemment ---")
            options.extend(customs)
        options.append("➕ Autre (saisie libre)")
        # S'assurer que la valeur actuelle est dans la liste
        if current_value and current_value not in options:
            options.insert(0, current_value)
        return options

    cadreur_options = build_options_list(official_operators, custom_operators, current_cadreur)
    camera_options = build_options_list(official_cameras, custom_cameras, current_camera)

    # Trouver l'index de la valeur actuelle
    try:
        cadreur_index = cadreur_options.index(current_cadreur)
    except ValueError:
        cadreur_index = 0

    try:
        camera_index = camera_options.index(current_camera)
    except ValueError:
        camera_index = 0

    col1, col2 = st.columns(2)

    with col1:
        st.markdown(f"**👤 Cadreur** — Actuel: `{current_cadreur}`")
        new_cadreur_select = st.selectbox(
            "Nouveau cadreur",
            options=cadreur_options,
            index=cadreur_index,
            key="edit_cadreur_select",
            label_visibility="collapsed"
        )

        # Champ de saisie libre si "Autre" sélectionné
        if new_cadreur_select == "➕ Autre (saisie libre)":
            new_cadreur_custom = st.text_input(
                "Nom du cadreur",
                placeholder="NOUVEAU_CADREUR",
                key="edit_cadreur_custom"
            ).upper().strip()
            new_cadreur = new_cadreur_custom
        elif new_cadreur_select.startswith("---"):
            new_cadreur = current_cadreur  # Pas de changement si séparateur
        else:
            new_cadreur = new_cadreur_select

    with col2:
        st.markdown(f"**📷 Caméra** — Actuelle: `{current_camera}`")
        new_camera_select = st.selectbox(
            "Nouvelle caméra",
            options=camera_options,
            index=camera_index,
            key="edit_camera_select",
            label_visibility="collapsed"
        )

        # Champ de saisie libre si "Autre" sélectionné
        if new_camera_select == "➕ Autre (saisie libre)":
            new_camera_custom = st.text_input(
                "Nom de la caméra",
                placeholder="NOUVELLE_CAM",
                key="edit_camera_custom"
            ).upper().strip()
            new_camera = new_camera_custom
        elif new_camera_select.startswith("---"):
            new_camera = current_camera  # Pas de changement si séparateur
        else:
            new_camera = new_camera_select

    # Date de tournage
    st.markdown(f"**📅 Date de tournage** — Actuelle: `{current_date}`")

    today = date.today()
    min_date = today - timedelta(days=max_days_past)

    try:
        current_date_obj = datetime.strptime(current_date, "%Y-%m-%d").date()
    except:
        current_date_obj = today

    new_date_obj = st.date_input(
        "Nouvelle date",
        value=current_date_obj,
        min_value=min_date,
        max_value=today,
        key="edit_date_input",
        label_visibility="collapsed"
    )
    new_date = new_date_obj.strftime("%Y-%m-%d")

    # Prévisualisation
    # Ne considérer comme changement que si la nouvelle valeur est non-vide et différente
    cadreur_changed = new_cadreur and new_cadreur != current_cadreur
    camera_changed = new_camera and new_camera != current_camera
    date_changed = new_date and new_date != current_date

    has_changes = cadreur_changed or camera_changed or date_changed

    # Message d'attente si "Autre" sélectionné mais champ vide
    waiting_for_input = False
    if new_cadreur_select == "➕ Autre (saisie libre)" and not new_cadreur:
        waiting_for_input = True
    if new_camera_select == "➕ Autre (saisie libre)" and not new_camera:
        waiting_for_input = True

    if waiting_for_input:
        st.info("ℹ️ Saisissez le nom dans le champ texte ci-dessus.")
    elif has_changes:
        # Appeler l'API de prévisualisation
        preview = preview_metadata_update(
            job_id=job_id,
            cadreur=new_cadreur if cadreur_changed else None,
            camera=new_camera if camera_changed else None,
            shoot_date=new_date if date_changed else None
        )

        if preview.get("valid"):
            st.markdown("**📁 Aperçu du nouveau chemin:**")
            st.code(preview.get("new_path", ""), language=None)

            # Résumé des changements
            changes = preview.get("changes", {})
            changes_text = []
            for field, change in changes.items():
                field_name = {"cadreur": "Cadreur", "camera": "Caméra", "shoot_date": "Date"}.get(field, field)
                changes_text.append(f"• **{field_name}:** `{change['from']}` → `{change['to']}`")

            st.markdown("**Modifications:**")
            for ct in changes_text:
                st.markdown(ct)

            files_count = preview.get("files_count", 0)
            size_human = preview.get("total_size_human", "?")
            st.warning(f"⚠️ Cette action va déplacer **{files_count} fichiers** ({size_human})")

        else:
            error_msg = preview.get('error') or preview.get('detail') or preview.get('message') or str(preview)
            st.error(f"❌ {error_msg}")
            has_changes = False  # Désactiver le bouton

    else:
        st.info("ℹ️ Modifiez au moins un champ pour voir la prévisualisation.")

    # Boutons d'action
    col_cancel, col_confirm = st.columns(2)

    with col_cancel:
        if st.button("❌ Annuler", use_container_width=True):
            st.session_state.pending_edit_metadata_job_id = None
            st.rerun()

    with col_confirm:
        if st.button(
            "✅ Appliquer les modifications",
            use_container_width=True,
            type="primary",
            disabled=not has_changes or waiting_for_input
        ):
            # Exécuter la mise à jour
            result = execute_metadata_update(
                job_id=job_id,
                cadreur=new_cadreur if cadreur_changed else None,
                camera=new_camera if camera_changed else None,
                shoot_date=new_date if date_changed else None
            )

            # L'API retourne {"status": "success"} et non {"success": True}
            if result.get("status") == "success":
                st.session_state.pending_edit_metadata_job_id = None
                st.toast(
                    f"✅ Métadonnées mises à jour ! {result.get('files_moved', 0)} fichiers déplacés.",
                    icon="✅"
                )
                st.rerun()
            else:
                st.error(f"❌ Erreur: {result.get('error', result.get('message', 'Erreur inconnue'))}")


def on_edit_metadata_click(job_id):
    """v10.17: Déclenche la dialog de modification des métadonnées."""
    st.session_state.pending_edit_metadata_job_id = job_id
    edit_metadata_dialog()


def on_block_device_click(job_id):
    """v10.14: Déclenche la dialog de confirmation de blocage."""
    st.session_state.pending_block_job_id = job_id
    confirm_block_device_dialog()


def on_archive_click(job_id):
    """
    v10.13.1: Gestion intelligente de l'archivage à double niveau :
    1. Si tâche PAS ENCORE archivée → archived: true (va dans Historique)
       - Icône 📦 (archiver)
       - Si erreur → demande confirmation
    2. Si tâche DÉJÀ archivée (dans Historique) → visible: false (masquée)
       - Icône 🗑️ (supprimer)
       - Si erreur → demande confirmation

    Pour les erreurs, demande TOUJOURS confirmation (archivage ET suppression).
    """
    # Trouver le job pour vérifier son status et état
    job = None
    for j in st.session_state.job_state:
        if j['id'] == job_id:
            job = j
            break

    if not job:
        st.toast("Erreur: Job introuvable.", icon="❌")
        return

    is_already_archived = job.get('archived', False)
    status = job.get('status', '')
    is_error = status in ERROR_STATUSES

    if is_already_archived:
        # NIVEAU 2 : Déjà dans Historique → Supprimer de l'interface
        if is_error:
            # Erreur dans historique → Confirmation requise
            st.session_state.pending_archive_job_id = job_id
            st.session_state.pending_archive_action = "delete"
            confirm_archive_dialog()
        else:
            # Succès dans historique → Suppression directe
            send_archive(job_id)
            st.toast("Tâche supprimée de l'interface.", icon="🗑️")
    else:
        # NIVEAU 1 : Dans Aujourd'hui → Archiver vers Historique
        if is_error:
            # Erreur → Confirmation requise
            st.session_state.pending_archive_job_id = job_id
            st.session_state.pending_archive_action = "archive"
            confirm_archive_dialog()
        else:
            # Succès → Archivage direct
            send_archive(job_id)
            st.toast("Tâche archivée.", icon="📦")


def on_action_click(job_id, action):
    # UI-M02: Enregistrer l'action en attente avec timestamp
    import time as time_module
    st.session_state.pending_actions[job_id] = {
        "action": action,
        "timestamp": time_module.time(),
        "display_status": "PENDING..."
    }
    for j in st.session_state.job_state:
        if j['id'] == job_id: j['status'] = "PENDING..."
    send_action(job_id, action)
    st.toast(f"Ordre envoyé : {action}", icon="📡")


def on_delete_job_click(job_id):
    """
    v10.19: Demande confirmation avant suppression définitive d'un job bloqué.
    """
    st.session_state.pending_delete_job_id = job_id
    confirm_delete_job_dialog()


def confirm_delete_job():
    """
    v10.19: Exécute la suppression définitive après confirmation.
    """
    job_id = st.session_state.get("pending_delete_job_id")
    if job_id:
        if send_delete_job(job_id):
            st.toast("Tâche supprimée définitivement.", icon="🗑️")
            # Retirer le job de la liste locale immédiatement
            st.session_state.job_state = [j for j in st.session_state.job_state if j['id'] != job_id]
        else:
            st.toast("Erreur lors de la suppression.", icon="❌")
        st.session_state.pending_delete_job_id = None


def cancel_delete_job():
    """
    v10.19: Annule la suppression.
    """
    st.session_state.pending_delete_job_id = None


def on_clean_click():
    send_clean()
    st.toast("Succès masqués.", icon="✨")


def on_backup_click():
    send_backup()
    st.toast("Snapshot JSON effectué !", icon="💾")


def on_clean_agents_click():
    send_clean_agents()
    st.toast("Agents inactifs nettoyés !", icon="🧹")


def on_unarchive_click():
    send_unarchive()
    st.toast("Tâches masquées rendues visibles !", icon="🔄")


# --- COMPOSANT LIGNE ---
def render_job_card(job, in_history=False):
    """
    v10.13.1: Rendu d'une carte de job avec :
    - Couleurs différenciées par agent (web = pâle, macOS = moins pâle)
    - Icônes différenciées (📦 archiver vs 🗑️ supprimer)
    """
    job_id = job['id']
    # v10.13.1: Plus de hidden_jobs, on utilise uniquement visible: false côté serveur

    # v10.18.2: Construire la liste des mountpoints disponibles pour REVERIFY
    available_mountpoints = set()
    for agent_id, drives_list in st.session_state.get('drives', {}).items():
        for d in drives_list:
            available_mountpoints.add(d.get('mountpoint', ''))

    status = job.get('status', 'UNKNOWN')
    eta_compact, eta_verbose = format_eta(job.get('eta', ''))
    is_archived = job.get('archived', False)

    # Déterminer si c'est un agent web ou macOS
    source = job.get('source', '')
    is_web_agent = source == "Agent Web"

    try:
        t_val = job.get('created_at', '')
        if isinstance(t_val, (int, float)):
            t_str = datetime.fromtimestamp(t_val).strftime("%d/%m %H:%M")
        else:
            t_str = datetime.fromisoformat(t_val).strftime("%d/%m %H:%M")
    except:
        t_str = "??"

    icon = "⏳"
    if status == "RUNNING":
        icon = "🔄"
    elif status == "VERIFIED_OK":
        icon = "✅"
    elif status == "DUPLICATE_DETECTED":
        icon = "⚠️"
    elif status == "RESUME_AVAILABLE":
        icon = "🔄"  # Icône de reprise disponible
    elif status == "REPAIR_AVAILABLE":
        icon = "🔧"  # v10.18.2: Icône de réparation disponible
    elif status in ERROR_STATUSES:
        icon = "❌"
    elif status in ["EJECTED", "EJECT_REQUESTED"]:
        icon = "⏏️"

    # v10.13.1: Couleurs différenciées par agent et statut
    # Web = couleurs pâles, macOS = couleurs plus saturées
    title_color = None
    if status == "VERIFIED_OK":
        title_color = "#c6f6d5" if is_web_agent else "#68d391"  # Vert pâle / vert
    elif status in ERROR_STATUSES:
        title_color = "#fed7d7" if is_web_agent else "#fc8181"  # Rouge pâle / rouge
    elif status == "RESUME_AVAILABLE":
        # v10.18: RESUME_AVAILABLE garde la couleur jaune/orange (carte disponible pour reprise)
        title_color = "#fef3c7" if is_web_agent else "#fbbf24"  # Jaune pâle / jaune
    elif status == "REPAIR_AVAILABLE":
        # v10.18.2: REPAIR_AVAILABLE couleur orange/rouge (corruption détectée)
        title_color = "#fed7aa" if is_web_agent else "#f97316"  # Orange pâle / orange

    # Ajouter indicateur web/mac (icon status en premier, puis badge agent)
    agent_badge = "🌐" if is_web_agent else "🖥️"
    # v10.18.1: Format: {icon_status}  {badge_agent}  Agent — Token — Cadreur — Camera — Date
    agent_name = clean_agent_name(job.get('agent_id', 'Inconnu'))
    token_name = job.get('token_name', '')  # Nom de l'utilisateur du token
    if token_name:
        title = f"{icon}  {agent_badge}  {agent_name} — {token_name} — {job.get('cadreur')} — {job.get('camera')}"
    else:
        title = f"{icon}  {agent_badge}  {agent_name} — {job.get('cadreur')} — {job.get('camera')}"
    title += f" — *{t_str}*"

    # v10.18: Mini-barre de progression dans le titre pour tâches en cours
    progress = job.get('progress', 0)
    if status == "RUNNING" and progress > 0:
        # Barre ASCII compacte: ████░░░░ 45%
        filled = int(progress / 10)  # 0-10 blocs
        bar = "█" * filled + "░" * (10 - filled)
        title += f" `{bar}` {progress}%"
        if eta_compact:
            title += f" {eta_compact}"
    elif eta_compact and status == "RUNNING":
        title += f" {eta_compact}"

    # v10.18: Badge carte détectée pour RESUME_AVAILABLE
    if status == "RESUME_AVAILABLE":
        title += " 🔄 *Carte détectée*"

    # v10.18.2: Badge réparation disponible pour REPAIR_AVAILABLE
    elif status == "REPAIR_AVAILABLE":
        title += " 🔧 *Carte détectée - Réparation*"

    # Appliquer la couleur de fond via CSS inline si définie
    if title_color:
        # Utiliser un conteneur avec style
        st.markdown(f"""
        <style>
        div[data-testid="stExpander"]:has(p:contains("{job.get('project_name')}")) {{
            background-color: {title_color}20;
            border-radius: 8px;
        }}
        </style>
        """, unsafe_allow_html=True)

    # Dans l'historique: toujours replié. Sinon: ouvert sauf succès
    should_expand = False if in_history else (status not in ["VERIFIED_OK", "EJECTED"])
    with st.expander(title, expanded=should_expand):
        c1, c2 = st.columns([1, 2])

        with c1:
            # v10.14: Afficher Agent + Device sur la même ligne si device_id existe
            device_id = job.get('device_id')
            local_ip = job.get('local_ip')
            agent_name = job.get('agent_id', 'Inconnu')

            if device_id:
                # v10.14.1: Afficher Agent + Navigateur avec fingerprint
                st.markdown(f"**Agent:** `{agent_name}` — **Navigateur:** `{device_id}`")
            else:
                st.write(f"**Agent:** `{agent_name}`")

            st.write(f"**Source:** `{job.get('drive_mountpoint')}`")

            if status == "RUNNING":
                st.write(f"**Vitesse:** `{format_speed_fr(job.get('speed'))}`")

            elif status == "VERIFIED_OK":
                # CALCUL DUREE TOTALE
                duration_str = ""
                try:
                    t_start = job.get('created_at')
                    t_end = job.get('updated_at')
                    if t_start and t_end and isinstance(t_start, (int, float)) and isinstance(t_end, (int, float)):
                        duration = t_end - t_start
                        m, s = divmod(int(duration), 60)
                        h, m = divmod(m, 60)
                        if h > 0:
                            duration_str = f" en {h} h {m} min"
                        else:
                            duration_str = f" en {m} min {s} s"
                except:
                    pass

                st.write(f"**Intégrité :** ✅ 100% Copié et Vérifié{duration_str}")

        with c2:
            sc1, sc2 = st.columns([3, 2])

            # v10.18: Affichage COHÉRENT du statut pour TOUS les états
            # Format: "Statut: XXX" + éventuellement message complémentaire sur la même ligne
            err_msg = job.get('error_message', '')

            if status == "VERIFIED_OK":
                if err_msg:
                    sc1.markdown(f"**Statut:** `{status}` — <span style='font-size: 0.85em; color: #888;'>📝 {err_msg}</span>", unsafe_allow_html=True)
                else:
                    sc1.write(f"**Statut:** `{status}`")
            elif status == "RESUME_AVAILABLE":
                # Carte réinsérée - afficher le statut (reprise via zone d'import)
                sc1.write(f"**Statut:** `{status}` — 🔄 Carte détectée")
            elif status == "REPAIR_AVAILABLE":
                # v10.18.2: Job CORRUPTED avec carte réinsérée
                sc1.write(f"**Statut:** `{status}` — 🔧 Carte détectée - Réparation")
            elif status == "CANCELLED":
                cancelled_by = job.get('cancelled_by', 'utilisateur')
                sc1.write(f"**Statut:** `{status}` — Annulé par {cancelled_by}")
            elif status in ERROR_STATUSES:
                sc1.write(f"**Statut:** `{status}`")
            else:
                sc1.write(f"**Statut:** `{status}`")

            with sc2:
                # v10.14: Variable pour savoir si on peut bloquer ce device
                can_block = is_web_agent and job.get('device_id')

                if status == "RUNNING":
                    if can_block:
                        b1, b2, b3 = st.columns(3)
                        b1.button("⏸️ Pause", key=f"p_{job_id}", on_click=on_action_click, args=(job_id, "PAUSING"))
                        b2.button("🛑 Stop", key=f"s_{job_id}", on_click=on_action_click, args=(job_id, "CANCELLING"))
                        b3.button("🚫", key=f"block_{job_id}", on_click=on_block_device_click, args=(job_id,),
                                  help="Bloquer ce device")
                    else:
                        b1, b2 = st.columns(2)
                        b1.button("⏸️ Pause", key=f"p_{job_id}", on_click=on_action_click, args=(job_id, "PAUSING"))
                        b2.button("🛑 Stop", key=f"s_{job_id}", on_click=on_action_click, args=(job_id, "CANCELLING"))
                elif status == "PAUSED":
                    if can_block:
                        b1, b2, b3 = st.columns(3)
                        b1.button("▶️ Reprendre", key=f"r_{job_id}", on_click=on_action_click, args=(job_id, "RESUMING"))
                        b2.button("🛑 Stop", key=f"s2_{job_id}", on_click=on_action_click, args=(job_id, "CANCELLING"))
                        b3.button("🚫", key=f"block2_{job_id}", on_click=on_block_device_click, args=(job_id,),
                                  help="Bloquer ce device")
                    else:
                        b1, b2 = st.columns(2)
                        b1.button("▶️ Reprendre", key=f"r_{job_id}", on_click=on_action_click, args=(job_id, "RESUMING"))
                        b2.button("🛑 Stop", key=f"s2_{job_id}", on_click=on_action_click, args=(job_id, "CANCELLING"))
                elif status == "DISCONNECTED":
                    # v10.18: Agent déconnecté (macOS ou Web) - boutons Annuler et Archiver
                    # Le message informatif est affiché dans la zone orange en bas (pas ici)
                    if can_block:
                        b1, b2, b3 = st.columns(3)
                        b1.button("🛑 Annuler", key=f"dc_{job_id}", on_click=on_action_click, args=(job_id, "CANCELLING"))
                        b2.button("📦 Archiver", key=f"arch_{job_id}", on_click=on_archive_click, args=(job_id,))
                        b3.button("🚫", key=f"block_dc_{job_id}", on_click=on_block_device_click, args=(job_id,),
                                  help="Bloquer ce device")
                    else:
                        b1, b2 = st.columns(2)
                        b1.button("🛑 Annuler", key=f"dc_{job_id}", on_click=on_action_click, args=(job_id, "CANCELLING"))
                        b2.button("📦 Archiver", key=f"arch_{job_id}", on_click=on_archive_click, args=(job_id,))
                elif status == "DUPLICATE_DETECTED":
                    # v10.19: Ajout bouton suppression pour jobs bloqués
                    b1, b2, b3, b4 = st.columns([1, 1, 1, 0.5])
                    b1.button("🔴 Annuler", key=f"dc_{job_id}", on_click=on_action_click, args=(job_id, "CANCELLING"))
                    b2.button("🟠 Nouveau", key=f"dn_{job_id}", on_click=on_action_click, args=(job_id, "FORCE_NEW"))
                    b3.button("🟢 Réparer", key=f"dr_{job_id}", on_click=on_action_click, args=(job_id, "RESUME"))
                    b4.button("🗑️", key=f"del_dup_{job_id}", on_click=on_delete_job_click, args=(job_id,),
                              help="Supprimer définitivement")
                elif status == "DELTA_DETECTED":
                    # v10.17.1: Boutons pour DELTA (nouveaux fichiers détectés sur une carte partiellement transférée)
                    # v10.19: Ajout bouton suppression pour jobs bloqués
                    st.caption("🆕 Nouveaux fichiers détectés sur cette carte")
                    b1, b2, b3, b4 = st.columns([1, 1, 1, 0.5])
                    b1.button("🔴 Annuler", key=f"delta_c_{job_id}", on_click=on_action_click, args=(job_id, "CANCELLING"))
                    b2.button("🟠 Tout copier", key=f"delta_n_{job_id}", on_click=on_action_click, args=(job_id, "FORCE_NEW"))
                    b3.button("🟢 Delta", key=f"delta_d_{job_id}", on_click=on_action_click, args=(job_id, "DELTA"))
                    b4.button("🗑️", key=f"del_delta_{job_id}", on_click=on_delete_job_click, args=(job_id,),
                              help="Supprimer définitivement")
                elif status in ["PRESCAN_NEW", "PENDING"]:
                    # v10.19: Jobs en attente qui n'ont pas démarré - peut-être bloqués
                    # Bouton suppression pour débloquer si l'agent ne répond pas
                    _, bin_col = st.columns([3, 1])
                    bin_col.button("🗑️", key=f"del_pending_{job_id}", on_click=on_delete_job_click, args=(job_id,),
                                   help="Supprimer définitivement")
                elif status == "RESUME_AVAILABLE":
                    # v10.18: Option B - Reprise UNIQUEMENT via zone d'import (pas de bouton ici)
                    # Ceci évite la confusion du double chemin de reprise
                    # L'utilisateur doit utiliser la zone d'import pour reprendre (même job_id réutilisé)
                    _, bin_col = st.columns([3, 1])
                    bin_col.button("📦", key=f"arch_{job_id}", on_click=on_archive_click, args=(job_id,),
                                   help="Archiver cette tâche")
                elif status in ["VERIFIED_OK", "EJECTED"] or status in ERROR_STATUSES:
                    # v10.13.1: Icône différente selon état (archiver vs supprimer)
                    # 📦 = archiver (déplacer vers historique)
                    # 🗑️ = supprimer (masquer de l'interface)
                    btn_icon = "🗑️" if is_archived else "📦"
                    btn_tooltip = "Supprimer" if is_archived else "Archiver"

                    # v10.17: Bouton modifier pour les tâches réussies
                    can_edit = status in ["VERIFIED_OK", "EJECTED", "COMPLETED"]

                    # v10.18.2: Bouton re-vérifier pour CORRUPTED (si carte présente)
                    if status == "CORRUPTED" and job.get("drive_mountpoint") in available_mountpoints:
                        _, reverify_col, bin_col = st.columns([2, 1, 1])
                        reverify_col.button("🔄", key=f"reverify_{job_id}", on_click=on_action_click, args=(job_id, "REVERIFY"),
                                            help="Re-vérifier l'intégrité")
                        bin_col.button(btn_icon, key=f"del_{job_id}", on_click=on_archive_click, args=(job_id,),
                                       help=btn_tooltip)
                    elif can_block and status in ERROR_STATUSES:
                        # v10.14: Bouton bloquer pour erreurs d'agents web
                        _, block_col, bin_col = st.columns([2, 1, 1])
                        block_col.button("🚫", key=f"block3_{job_id}", on_click=on_block_device_click, args=(job_id,),
                                         help="Bloquer ce device")
                        bin_col.button(btn_icon, key=f"del_{job_id}", on_click=on_archive_click, args=(job_id,),
                                       help=btn_tooltip)
                    elif can_edit:
                        # v10.17: Boutons Modifier + Archiver pour tâches réussies
                        _, edit_col, bin_col = st.columns([2, 1, 1])
                        edit_col.button("✏️", key=f"edit_{job_id}", on_click=on_edit_metadata_click, args=(job_id,),
                                        help="Modifier cadreur/caméra/date")
                        bin_col.button(btn_icon, key=f"del_{job_id}", on_click=on_archive_click, args=(job_id,),
                                       help=btn_tooltip)
                    else:
                        _, bin_col = st.columns([3, 1])
                        bin_col.button(btn_icon, key=f"del_{job_id}", on_click=on_archive_click, args=(job_id,),
                                       help=btn_tooltip)

            if status in ["RUNNING", "PAUSED", "VERIFYING_SERVER", "DISCONNECTED"]:
                prog = job.get('progress', 0)
                if status == "VERIFYING_SERVER":
                    txt = f"🔎 Vérification... {job.get('verification_progress', 0)}%"
                elif status == "DISCONNECTED":
                    # v10.18: Afficher juste le pourcentage dans la barre
                    txt = f"📴 {prog}%"
                else:
                    txt = f"🚀 {prog}%"
                    if eta_verbose: txt += f" — 🏁 {eta_verbose}"

                st.progress(prog / 100, text=txt)

                # v10.18: Zone orange pour DISCONNECTED avec message adapté au type d'agent
                if status == "DISCONNECTED":
                    is_pwa = job.get("_pwa_upload", False)
                    agent_type = "l'agent web" if is_pwa else "l'agent macOS"
                    st.warning(f"📴 Relancez {agent_type} pour reprendre")

            elif status == "VERIFIED_OK":
                msg = f"📂 `{job.get('final_path')}`"
                st.success(msg)

            elif status == "DUPLICATE_DETECTED":
                st.warning("⚠️ **Cette carte a déjà été copiée !** Choisissez une action ci-dessus.")

            elif status in ["FAILED", "CORRUPTED"]:
                st.error(job.get('error_message') or "Erreur inconnue")

            elif status == "CANCELLED":
                # v10.17.23: Afficher error_message si présent (ex: timeout auto-annulation)
                err_msg = job.get('error_message')
                if err_msg:
                    st.warning(err_msg)
                elif job.get('cancelled_by') == 'admin':
                    st.warning("Tâche annulée par l'administrateur")
                else:
                    st.warning("Tâche annulée par l'utilisateur")

            elif status == "TRANSFER_ERROR":
                st.error(job.get('error_message') or "Erreur de transfert")

            elif status == "RESUME_AVAILABLE":
                # v10.18: Zone orange pour transfert interrompu
                # Reprise via zone d'import uniquement (Option B UX)
                progress_pct = job.get('progress', 0)
                st.warning(f"⏸️ Transfert interrompu à {progress_pct}% — Utilisez la zone d'import pour reprendre")

            elif status == "REPAIR_AVAILABLE":
                # v10.18.2: Zone orange pour corruption détectée avec carte présente
                st.warning("🔧 Corruption possible détectée — Utilisez la zone d'import pour réparer")


# --- 4. FRAGMENTS ---

@st.fragment(run_every=2.5)
def sidebar_fragment():
    current_time = time.time()

    # CORRECTIF v10.8 : Filtrage des agents actifs (Heatbeat < 30s)
    # On crée une liste de tuples (agent_id, timestamp) pour pouvoir trier
    active_agents_data = []
    if 'heartbeats' in st.session_state:
        for aid, ts in st.session_state.heartbeats.items():
            if (current_time - ts) < AGENT_TIMEOUT_SECONDS:
                active_agents_data.append((aid, ts))

    # Tri par heartbeat le plus récent
    active_agents_data.sort(key=lambda x: x[1], reverse=True)

    # v10.9 - Comptage des clients PWA actifs
    # v10.18: Timeout configurable via PWA_CLIENT_TIMEOUT_SECONDS (5 min par défaut)
    active_pwa_clients = []
    if 'pwa_clients' in st.session_state:
        for client_id, client_info in st.session_state.pwa_clients.items():
            last_seen = client_info.get('last_seen', 0)
            if (current_time - last_seen) < PWA_CLIENT_TIMEOUT_SECONDS:
                active_pwa_clients.append((client_info.get('name', 'Anonyme'), last_seen))

    running_jobs = [j for j in st.session_state.job_state if j['status'] == 'RUNNING']
    running_jobs_count = len(running_jobs)

    total_speed_mb = sum(parse_speed_to_mb(j.get('speed')) for j in running_jobs)

    st.header("Statut Système")
    total_agents = len(active_agents_data) + len(active_pwa_clients)
    if total_agents == 0:
        st.error("🔴 **Aucun Agent**")
    else:
        st.success(f"🟢 **{total_agents} Agent(s)**")
        # Agents macOS
        for agent_id, _ in active_agents_data:
            st.caption(f"🖥️ {clean_agent_name(agent_id)}")
        # Clients PWA (v10.9)
        for client_name, _ in active_pwa_clients:
            st.caption(f"• 🌐 {client_name} (Web)")

    st.divider()
    if running_jobs_count > 0:
        st.subheader("Activité")
        st.metric("Transferts", running_jobs_count)
        st.metric("Débit Total", f"{total_speed_mb:.1f} Mo/s")
    else:
        st.info("Aucun transfert actif.")

    # --- Statistiques NAS (v10.17) ---
    st.divider()
    st.subheader("📊 Statistiques NAS")
    system_stats = fetch_system_stats()

    if "error" in system_stats:
        st.warning(f"⚠️ {system_stats['error']}")
    else:
        # --- Stockage ---
        storage = system_stats.get("storage", {})

        if "error" in storage:
            st.warning(f"⚠️ {storage['error']}")
        else:
            percent = storage.get("percent_used", 0)
            free_short = storage.get('human_free', '?').replace(' To', 'To').replace(' Go', 'Go')
            if percent >= 90:
                bar_color = "🔴"
            elif percent >= 75:
                bar_color = "🟠"
            else:
                bar_color = "🟢"

            st.write(f"{bar_color} {percent}% ({free_short} disponibles)")
            st.progress(percent / 100)


    st.divider()
    debug_mode = st.checkbox("🛠️ Mode Débogage", key="debug_mode_enabled")

    if debug_mode:
        # --- v10.17: Devices bloqués en premier (sans séparateur) ---
        st.markdown("**🚫 Devices Bloqués**")

        # Récupérer la liste des devices bloqués
        blocked_devices = fetch_blocked_devices()

        if blocked_devices:
            for device in blocked_devices:
                device_id = device.get('device_id', 'N/A')
                local_ip = device.get('local_ip', 'N/A')
                token_name = device.get('token_name', 'Inconnu')
                blocked_at = device.get('blocked_at', 0)

                # Formater la date
                try:
                    blocked_date = datetime.fromtimestamp(blocked_at).strftime("%d/%m %H:%M")
                except:
                    blocked_date = "?"

                col1, col2 = st.columns([4, 1])
                with col1:
                    st.write(f"🚫 **{token_name}** | `{device_id}` | {local_ip}")
                    st.caption(f"Bloqué le {blocked_date}")
                with col2:
                    if st.button("✅", key=f"unblock_{device_id}", help="Débloquer"):
                        if send_unblock_device(device_id=device_id):
                            st.toast(f"Device {device_id} débloqué.", icon="✅")
                            st.rerun()
                        else:
                            st.toast("Erreur lors du déblocage.", icon="❌")

            # Bouton reset total
            if st.button("🔓 Débloquer tous", help="Reset tous les blocages"):
                if clear_all_blocked_devices():
                    st.toast("Tous les devices ont été débloqués.", icon="🔓")
                    st.rerun()
                else:
                    st.toast("Erreur lors du déblocage.", icon="❌")
        else:
            st.caption("Aucun device bloqué.")

        # --- Heartbeats ---
        st.markdown("---")
        st.markdown("**🔗 Heartbeats**")
        st.caption(f"🕒 Server: {current_time}")

        # FILTRAGE : Afficher uniquement les agents avec timeout < 1h (3600s)
        # Les agents > 1h sont masqués mais restent dans le JSON (nettoyage manuel via bouton)
        HEARTBEAT_DISPLAY_TIMEOUT = 3600  # 1 heure

        if 'heartbeats' in st.session_state:
            sorted_hb = sorted(st.session_state.heartbeats.items(), key=lambda x: x[1], reverse=True)
            displayed_count = 0
            hidden_count = 0

            for aid, ts in sorted_hb:
                delta = current_time - ts

                # Filtrage: n'afficher que les agents < 1h de timeout
                if delta < HEARTBEAT_DISPLAY_TIMEOUT:
                    icon = "✅" if delta < AGENT_TIMEOUT_SECONDS else "❌"
                    st.write(f"{icon} **{clean_agent_name(aid)}** : {delta:.1f}s")
                    displayed_count += 1
                else:
                    hidden_count += 1

            # Info sur les agents masqués
            if hidden_count > 0:
                st.caption(f"🔕 {hidden_count} agents anciens masqués")

        # --- Clients PWA actifs (v10.2) ---
        pwa_clients = st.session_state.get('pwa_clients', {})
        if pwa_clients:
            st.markdown("---")
            st.markdown("**🌐 Clients PWA**")
            for client_id, client_info in pwa_clients.items():
                # Support nouveau format {last_seen, name} et ancien format (timestamp)
                if isinstance(client_info, dict):
                    last_ts = client_info.get("last_seen", 0)
                    client_name = client_info.get("name", client_id[:8])
                else:
                    last_ts = client_info
                    client_name = client_id[:8]
                delta = current_time - last_ts
                st.write(f"✅ **{client_name}** : {delta:.0f}s")

        # --- Maintenance ---
        st.markdown("---")
        st.markdown("**🛠️ Maintenance**")
        if st.button("💾 Snapshot JSON"): on_backup_click()
        if st.button("🧹 Nettoyer Agents Inactifs"): on_clean_agents_click()
        if st.button("✨ Masquer Succès"): on_clean_click()
        if st.button("🔄 Dé-archiver Tâches"): on_unarchive_click()


@st.fragment(run_every=2.5)
def dashboard_fragment():
    api_data = fetch_state()
    if api_data:
        sync_state_with_api(api_data)
    else:
        # UI-M05: Afficher un message adapté selon le nombre d'echecs
        failure_count = st.session_state.get('api_failure_count', 0)
        if failure_count >= 3:
            st.error("🔌 Connexion API perdue. Tentatives de reconnexion en cours...")
            st.caption(f"Échecs consécutifs: {failure_count}")
        else:
            st.warning("⏳ Connexion au serveur en cours...")
        # UI-M05: Ne pas return, continuer avec les dernières données connues
        # pour permettre à l'utilisateur de voir l'état précédent
        if not st.session_state.job_state:
            return  # Pas de données du tout, on ne peut rien afficher

    # Bandeau titre avec boutons (toujours visible)
    title_col, refresh_col, logout_col = st.columns([6, 0.5, 0.5])
    with title_col:
        st.subheader("📥 Nouvelle Importation")
    with refresh_col:
        if st.button("🔄", help="Rafraîchir l'interface (sans déconnexion)", key="refresh_lists_top"):
            refresh_config_lists()
    with logout_col:
        if st.button("🚪", help="Se déconnecter", key="logout_btn"):
            logout_user()

    # Formulaire Agent macOS (replié par défaut - usage PWA privilégié)
    with st.expander("🖥️ Agent macOS (classique)", expanded=False):
        drive_options_map = {}
        jobs = st.session_state.job_state
        # v10.18: Élargir les statuts "busy" pour éviter les collisions
        # Une carte ne doit pas apparaître disponible tant que la tâche n'est pas en état terminal
        # PENDING, RUNNING, PAUSED, CANCELLING, PAUSING, RESUMING, VERIFYING_SERVER = en cours
        # IMPORTANT: "PENDING..." (avec points) = état transitoire lors d'un clic sur action
        # IMPORTANT: Ignorer les jobs archivés (ils ne bloquent plus la carte)
        BUSY_STATUSES = {'PENDING', 'PENDING...', 'RUNNING', 'PAUSED', 'CANCELLING', 'PAUSING', 'RESUMING', 'VERIFYING_SERVER', 'DISCONNECTED'}
        busy_drives = {f"{j['agent_id']}|{j['drive_mountpoint']}" for j in jobs
                       if j['status'] in BUSY_STATUSES and not j.get('archived', False)}

        active_agents_list = [aid for aid, ts in st.session_state.get('heartbeats', {}).items()
                              if (time.time() - ts) < AGENT_TIMEOUT_SECONDS]

        for aid, dlist in st.session_state.get('drives', {}).items():
            if aid in active_agents_list:
                for d in dlist:
                    if f"{aid}|{d['mountpoint']}" not in busy_drives:
                        used = d.get('used_gb', 0);
                        total = d.get('size_gb', 0)
                        str_used = f"{used:.2f}".replace(".", ",") if used < 1 else f"{used:.0f}"
                        str_total = f"{total:.2f}".replace(".", ",") if total < 1 else f"{total:.0f}"

                        label = f"[{clean_agent_name(aid)}] 💾 {d['name']} ({str_used}/{str_total} Go)"
                        drive_options_map[label] = (aid, d['mountpoint'])

        # Charger les listes dynamiques (v10.1) et config client (v10.2)
        config_lists = fetch_config_lists()
        client_config = fetch_client_config()
        # STREAMLIT v10.2 : Afficher uniquement les listes OFFICIELLES (pas les customs)
        # Les customs sont réservés aux invités via PWA
        operators_list = config_lists.get("operators", ["REMI", "SANDRO", "JAVIER"])
        cameras_list = config_lists.get("cameras", ["FX3", "Ronin4D"])
        max_days_past = config_lists.get("date_config", {}).get("max_days_past", 14)

        # Config projet depuis admin
        default_project = client_config.get("project_name", "DEMO-PROJECT")
        streamlit_settings = client_config.get("streamlit_settings", {})
        allow_project_edit = streamlit_settings.get("allow_project_edit", True)

        # Liste des projets disponibles
        projects_list = config_lists.get("projects", [default_project])
        if not projects_list:
            projects_list = [default_project]

        # Ajouter option "Autre..." pour saisie libre (ajoutera en liste OFFICIELLE)
        operators_with_other = operators_list + ["➕ Autre..."]
        cameras_with_other = cameras_list + ["➕ Autre..."]

        # Calculer la date minimum autorisee
        today = date.today()
        min_date = today - timedelta(days=max_days_past)

        # Initialiser les valeurs session_state pour cadreur/camera
        if "selected_cadreur" not in st.session_state:
            st.session_state.selected_cadreur = operators_with_other[0] if operators_with_other else ""
        if "selected_camera" not in st.session_state:
            st.session_state.selected_camera = cameras_with_other[0] if cameras_with_other else ""

        # Layout en 2 colonnes
        c1, c2 = st.columns(2)

        # Colonne 1: Source, Date, Projet (si plusieurs projets)
        with c1:
            src_label = st.selectbox("💾 Sources disponibles", options=list(drive_options_map.keys()) if drive_options_map else [
                "⚠️ Aucune carte détectée..."], key="source_select")

            # Date de tournage (v10.1)
            shoot_date_input = st.date_input(
                "📅 Date de tournage",
                value=today,
                min_value=min_date,
                max_value=today,
                help=f"Date entre {min_date.strftime('%d/%m/%Y')} et aujourd'hui (max {max_days_past} jours)"
            )

            # Champ projet - affiché uniquement si plusieurs projets disponibles
            if len(projects_list) > 1:
                proj = st.selectbox(
                    "📁 Projet",
                    options=projects_list,
                    index=projects_list.index(default_project) if default_project in projects_list else 0,
                    disabled=not allow_project_edit,
                    help="🔒 Configuration admin" if not allow_project_edit else None
                )
            else:
                # Un seul projet - utiliser la valeur par défaut sans afficher le champ
                proj = projects_list[0] if projects_list else default_project

        # Colonne 2: Cadreur, Camera (HORS du form pour re-render dynamique)
        with c2:
            # Selectbox Cadreur avec callback
            cadr_select = st.selectbox(
                "👤 Cadreur",
                operators_with_other,
                key="selected_cadreur"
            )

            # Champ texte si "Autre..." sélectionné
            if st.session_state.selected_cadreur == "➕ Autre...":
                cadr_custom = st.text_input(
                    "Nom du cadreur",
                    key="custom_cadreur_input",
                    placeholder="NOUVEAU_CADREUR"
                ).upper().strip()
                cadr = cadr_custom
            else:
                cadr = st.session_state.selected_cadreur

            # Selectbox Camera avec callback
            cam_select = st.selectbox(
                "📷 Caméra",
                cameras_with_other,
                key="selected_camera"
            )

            # Champ texte si "Autre..." sélectionné
            if st.session_state.selected_camera == "➕ Autre...":
                cam_custom = st.text_input(
                    "Nom de la caméra",
                    key="custom_camera_input",
                    placeholder="NOUVELLE_CAM"
                ).upper().strip()
                cam = cam_custom
            else:
                cam = st.session_state.selected_camera

        # Bouton d'action pleine largeur
        if st.button("🚀 Lancer la sauvegarde", use_container_width=True, type="primary"):
            if src_label and "Attente" not in src_label and "détectée" not in src_label:
                if src_label in drive_options_map:
                    if not cadr:
                        st.error("⚠️ Veuillez entrer un nom de cadreur.")
                    elif not cam:
                        st.error("⚠️ Veuillez entrer un nom de caméra.")
                    else:
                        agent_id, mount_point = drive_options_map[src_label]

                        # v10.17.2: Vérifier s'il y a un job FAILED pour cette carte
                        failed_job = find_failed_job_for_drive(jobs, agent_id, mount_point)

                        # v10.17.4: Vérifier aussi si c'est un DUPLICATE ou DELTA
                        available_cards = fetch_available_cards()
                        duplicate_card = find_duplicate_card_for_drive(available_cards, agent_id, mount_point)
                        delta_card = find_delta_card_for_drive(available_cards, agent_id, mount_point)

                        if failed_job:
                            # Priorité 1: Job FAILED (reprise possible)
                            st.session_state.resume_dialog_job = failed_job
                            st.session_state.resume_dialog_params = {
                                "agent_id": agent_id,
                                "drive_mountpoint": mount_point,
                                "project_name": proj,
                                "cadreur": cadr,
                                "camera": cam,
                                "shoot_date": shoot_date_input.strftime("%Y-%m-%d")
                            }
                            st.rerun()
                        elif duplicate_card:
                            # Priorité 2: Carte DUPLICATE détectée
                            st.session_state.duplicate_dialog_card = duplicate_card
                            st.session_state.duplicate_dialog_params = {
                                "agent_id": agent_id,
                                "drive_mountpoint": mount_point,
                                "project_name": proj,
                                "cadreur": cadr,
                                "camera": cam,
                                "shoot_date": shoot_date_input.strftime("%Y-%m-%d")
                            }
                            st.rerun()
                        elif delta_card:
                            # Priorité 3: Carte DELTA (nouveaux fichiers)
                            st.session_state.delta_dialog_card = delta_card
                            st.session_state.delta_dialog_params = {
                                "agent_id": agent_id,
                                "drive_mountpoint": mount_point,
                                "project_name": proj,
                                "cadreur": cadr,
                                "camera": cam,
                                "shoot_date": shoot_date_input.strftime("%Y-%m-%d")
                            }
                            st.rerun()
                        else:
                            # Pas de job FAILED, DUPLICATE ni DELTA - créer normalement
                            # v10.17.10: prescan_validated=True car le pré-scan a validé NEW
                            # Ceci empêche le worker de refaire l'identification (bug double DELTA)
                            # Ajouter cadreur/caméra aux listes si nouveau
                            if st.session_state.selected_cadreur == "➕ Autre..." and cadr:
                                if add_official_entry("operators", cadr):
                                    st.toast(f"✅ Cadreur '{cadr}' ajouté à la liste officielle", icon="👤")
                                    if "config_lists_time" in st.session_state:
                                        st.session_state.config_lists_time = 0

                            if st.session_state.selected_camera == "➕ Autre..." and cam:
                                if add_official_entry("cameras", cam):
                                    st.toast(f"✅ Caméra '{cam}' ajoutée à la liste officielle", icon="📷")
                                    if "config_lists_time" in st.session_state:
                                        st.session_state.config_lists_time = 0

                            send_create({
                                "agent_id": agent_id,
                                "drive_mountpoint": mount_point,
                                "project_name": proj, "cadreur": cadr, "camera": cam,
                                "shoot_date": shoot_date_input.strftime("%Y-%m-%d"),
                                "prescan_validated": True  # v10.17.10: Skip re-identification
                            })
                            st.toast("💾 Ordre de copie envoyé !", icon="🚀")
                else:
                    st.error("❌ Erreur: Source invalide.")
            else:
                st.warning("⚠️ Veuillez sélectionner une source valide.")

        # v10.17.2: Dialogue de reprise si un job FAILED existe
        if "resume_dialog_job" in st.session_state and st.session_state.resume_dialog_job:
            failed_job = st.session_state.resume_dialog_job
            params = st.session_state.resume_dialog_params

            job_status = failed_job.get("status", "FAILED")
            job_progress = failed_job.get("progress", 0)
            job_path = failed_job.get("final_path", "")
            job_id = failed_job.get("id")

            # v10.18.2: Différencier le message selon le statut (CORRUPTED/REPAIR_AVAILABLE vs autres)
            if job_status in ["CORRUPTED", "REPAIR_AVAILABLE"]:
                # Cas spécifique: corruption détectée
                st.warning(f"""
                ⚠️ **Une erreur de corruption possible pour cette carte !**

                - **Statut** : en attente de réparation
                - **Chemin** : `{job_path}`

                Que voulez-vous faire ?
                """)

                col1, col2, col3 = st.columns(3)

                with col1:
                    if st.button("🔴 Annuler", use_container_width=True, key="corr_cancel"):
                        st.session_state.resume_dialog_job = None
                        st.session_state.resume_dialog_params = None
                        st.rerun()

                with col2:
                    if st.button("🟠 Nouvelle copie", use_container_width=True, key="corr_new"):
                        # Créer un nouveau job (l'ancien restera en erreur)
                        send_create(params)
                        st.toast("💾 Nouvelle copie lancée !", icon="🚀")
                        st.session_state.resume_dialog_job = None
                        st.session_state.resume_dialog_params = None
                        st.rerun()

                with col3:
                    if st.button("🟢 Réparer la copie", use_container_width=True, type="primary", key="corr_repair"):
                        # v10.18.2: Lancer la re-vérification/réparation
                        send_reverify_job(job_id)
                        st.toast("🔄 Re-vérification lancée !", icon="🔍")
                        st.session_state.resume_dialog_job = None
                        st.session_state.resume_dialog_params = None
                        st.rerun()
            else:
                # Cas standard: FAILED, TRANSFER_ERROR, CANCELLED, RESUME_AVAILABLE
                status_labels = {
                    "FAILED": "échoué",
                    "TRANSFER_ERROR": "interrompu (erreur réseau)",
                    "CANCELLED": "annulé",
                    "RESUME_AVAILABLE": "en attente de reprise"
                }
                status_label = status_labels.get(job_status, job_status)

                st.warning(f"""
                ⚠️ **Un transfert précédent existe pour cette carte !**

                - **Statut** : {status_label}
                - **Progression** : {job_progress}%
                - **Chemin** : `{job_path}`

                Que voulez-vous faire ?
                """)

                col1, col2, col3 = st.columns(3)

                with col1:
                    if st.button("🔴 Annuler", use_container_width=True):
                        st.session_state.resume_dialog_job = None
                        st.session_state.resume_dialog_params = None
                        st.rerun()

                with col2:
                    if st.button("🟠 Nouvelle copie", use_container_width=True):
                        # Créer un nouveau job (l'ancien restera en erreur)
                        send_create(params)
                        st.toast("💾 Nouvelle copie lancée !", icon="🚀")
                        st.session_state.resume_dialog_job = None
                        st.session_state.resume_dialog_params = None
                        st.rerun()

                with col3:
                    if st.button("🟢 Reprendre", use_container_width=True, type="primary"):
                        # Reprendre le job existant
                        send_resume_job(job_id)
                        st.toast("🔄 Reprise du transfert lancée !", icon="🚀")
                        st.session_state.resume_dialog_job = None
                        st.session_state.resume_dialog_params = None
                        st.rerun()

        # v10.17.4: Dialogue si carte DUPLICATE détectée
        if "duplicate_dialog_card" in st.session_state and st.session_state.duplicate_dialog_card:
            dup_card = st.session_state.duplicate_dialog_card
            params = st.session_state.duplicate_dialog_params

            original_job = dup_card.get("original_job", {})
            original_path = original_job.get("final_path", "Inconnu")
            original_status = original_job.get("status", "?")
            original_project = original_job.get("project_name", "")
            original_cadreur = original_job.get("cadreur", "")
            original_date = original_job.get("shoot_date", "")

            st.warning(f"""
            ⚠️ **Cette carte a déjà été transférée !**

            - **Projet** : {original_project}
            - **Cadreur** : {original_cadreur}
            - **Date** : {original_date}
            - **Statut** : {original_status}
            - **Chemin** : `{original_path}`

            Que voulez-vous faire ?
            """)

            col1, col2 = st.columns(2)

            with col1:
                if st.button("🔴 Annuler", use_container_width=True, key="dup_cancel"):
                    st.session_state.duplicate_dialog_card = None
                    st.session_state.duplicate_dialog_params = None
                    st.rerun()

            with col2:
                if st.button("🟠 Nouvelle copie", use_container_width=True, key="dup_new"):
                    # Créer un nouveau job malgré le doublon
                    # v10.19: prescan_validated=True pour skip la re-identification par l'agent
                    # L'utilisateur a déjà confirmé qu'il veut une nouvelle copie
                    params["prescan_validated"] = True
                    send_create(params)
                    st.toast("💾 Nouvelle copie lancée !", icon="🚀")
                    st.session_state.duplicate_dialog_card = None
                    st.session_state.duplicate_dialog_params = None
                    st.rerun()

        # v10.17.4: Dialogue si carte DELTA détectée (nouveaux fichiers)
        if "delta_dialog_card" in st.session_state and st.session_state.delta_dialog_card:
            delta_card = st.session_state.delta_dialog_card
            params = st.session_state.delta_dialog_params

            new_files_count = delta_card.get("new_files_count", 0)
            existing_files_count = delta_card.get("existing_files_count", 0)
            total_files = delta_card.get("total_files", 0)

            st.info(f"""
            🆕 **Nouveaux fichiers détectés sur cette carte !**

            - **Fichiers déjà sauvegardés** : {existing_files_count} ✓
            - **Nouveaux fichiers** : {new_files_count}
            - **Total sur la carte** : {total_files}

            Les fichiers déjà sauvegardés ne seront pas recopiés.
            Que voulez-vous faire ?
            """)

            col1, col2, col3 = st.columns(3)

            with col1:
                if st.button("🔴 Annuler", use_container_width=True, key="delta_cancel"):
                    st.session_state.delta_dialog_card = None
                    st.session_state.delta_dialog_params = None
                    st.rerun()

            with col2:
                if st.button("🟠 Tout copier", use_container_width=True, key="delta_all"):
                    # Créer un nouveau job complet (tous les fichiers)
                    # v10.19: prescan_validated=True pour skip la re-identification par l'agent
                    # L'utilisateur a déjà confirmé qu'il veut tout copier
                    params["prescan_validated"] = True
                    send_create(params)
                    st.toast("💾 Copie complète lancée !", icon="🚀")
                    st.session_state.delta_dialog_card = None
                    st.session_state.delta_dialog_params = None
                    st.rerun()

            with col3:
                if st.button("🟢 Nouveaux uniquement", use_container_width=True, type="primary", key="delta_new"):
                    # Créer un job en mode DELTA (nouveaux fichiers seulement)
                    params["delta_mode"] = True
                    send_create(params)
                    st.toast(f"💾 Copie de {new_files_count} nouveaux fichiers lancée !", icon="🚀")
                    st.session_state.delta_dialog_card = None
                    st.session_state.delta_dialog_params = None
                    st.rerun()

    st.divider()

    # FILTRAGE v9.7 : Exclure les jobs masqués définitivement (visible: false)
    jobs = [j for j in jobs if j.get('visible', True)]

    def get_ts(j):
        v = j.get('created_at', 0)
        return v if isinstance(v, (int, float)) else 0

    jobs.sort(key=get_ts, reverse=True)

    today_str = date.today().strftime("%Y-%m-%d")

    # NOUVEAU v9.7 : Séparation Aujourd'hui (non-archivé) et Historique (ancien OU archivé)
    todays_all = [j for j in jobs if str(j.get('created_at', '')).startswith(today_str) or (
            isinstance(j.get('created_at'), (int, float)) and datetime.fromtimestamp(j['created_at']).strftime(
        "%Y-%m-%d") == today_str)]

    # "Aujourd'hui" : Jobs d'aujourd'hui ET non archivés
    todays = [j for j in todays_all if not j.get('archived', False)]

    # "Historique" : Jobs anciens OU jobs archivés (triés par date décroissante)
    olds_by_date = [j for j in jobs if j not in todays_all]
    archived_today = [j for j in todays_all if j.get('archived', False)]
    historique = olds_by_date + archived_today
    # Re-trier l'historique par date décroissante (plus récent en premier)
    historique.sort(key=get_ts, reverse=True)

    stats_today = format_section_stats(todays_all, "Aujourd'hui")
    st.markdown(f"### 📅 Aujourd'hui <span style='font-size: 0.7em; color: #888;'>({stats_today})</span>", unsafe_allow_html=True)
    if not todays:
        st.caption("Aucune activité aujourd'hui.")
    else:
        for job in todays: render_job_card(job)

    if historique:
        stats_historique = format_section_stats(historique, "Historique")
        with st.expander(f"🗄️ Historique ({stats_historique})", expanded=False):
            for job in historique: render_job_card(job, in_history=True)

    if st.session_state.get("debug_mode_enabled"):
        st.divider()

        # v10.13.1: Boutons admin pour masquage en masse
        admin_col1, admin_col2, admin_col3 = st.columns(3)
        with admin_col1:
            if st.button("✨ Masquer succès", use_container_width=True, help="Masque toutes les tâches réussies"):
                on_clean_click()
        with admin_col2:
            # Compter les erreurs visibles
            error_count = len([j for j in jobs if j.get('status') in ERROR_STATUSES])
            btn_label = f"🗑️ Masquer erreurs ({error_count})" if error_count > 0 else "🗑️ Masquer erreurs"
            if st.button(btn_label, use_container_width=True, help="Masque toutes les tâches en erreur",
                         disabled=(error_count == 0)):
                confirm_mass_delete_errors_dialog()
        with admin_col3:
            if st.button("🔄 Dé-masquer tout", use_container_width=True, help="Rend visibles les tâches masquées (dev)"):
                on_unarchive_click()

        # v10.18: Centre de logs centralisés - DÉSACTIVÉ temporairement
        # Cause des ralentissements Streamlit. Le backend (API) continue de collecter
        # les logs dans unified_logs.json. À réactiver avec une UI plus légère.
        # ---------------------------------------------------------------------------
        # with st.expander("📋 Centre de logs", expanded=False):
        #     ... (code désactivé, voir git history)
        # ---------------------------------------------------------------------------

        with st.expander("🔍 Inspecteur JSON (Structuré)"):
            debug_view = prepare_human_debug_view(
                st.session_state.get('heartbeats'),
                st.session_state.get('drives'),
                st.session_state.get('job_state')
            )
            st.json(debug_view)


# --- MAIN EXECUTION ---
st.title("🚀 O-GMIT Orchestrator")

with st.sidebar:
    sidebar_fragment()

dashboard_fragment()