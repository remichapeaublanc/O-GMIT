"""
Configuration du Dashboard O-GMIT v10.17
Variables d'environnement et constantes
"""
import os

# --- Configuration API ---
API_URL = os.environ.get("API_URL", "http://localhost:9000")
API_TOKEN = os.environ.get("API_TOKEN", "")

# --- Configuration NAS ---
NAS_DATA_PATH = os.environ.get("NAS_DATA_PATH", "/data")

# --- Configuration Logging ---
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

# --- Endpoints ---
STATE_ENDPOINT = f"{API_URL}/api/state"
HEARTBEAT_ENDPOINT = f"{API_URL}/api/heartbeat"
CONFIG_ENDPOINT = f"{API_URL}/api/config"

# --- Cache TTL ---
CONFIG_CACHE_TTL = 300  # 5 minutes
SYSTEM_STATS_CACHE_TTL = 5  # 5 secondes
