"""
Utilitaires de formatage pour le Dashboard O-GMIT
"""
import re
import math
from datetime import datetime, date


def parse_speed_to_mb(speed_str):
    """Convertit une chaîne de vitesse en Mo/s (float)."""
    if not speed_str or speed_str == "N/A":
        return 0.0
    try:
        s = speed_str.upper().replace("/S", "").strip()
        if "KB" in s:
            return float(re.findall(r"[\d\.]+", s)[0]) / 1024
        if "MB" in s:
            return float(re.findall(r"[\d\.]+", s)[0])
        if "GB" in s:
            return float(re.findall(r"[\d\.]+", s)[0]) * 1024
        return 0.0
    except:
        return 0.0


def format_speed_fr(speed_str):
    """Convertit les unités anglaises en français (MB/s -> Mo/s)."""
    if not speed_str or speed_str == "N/A":
        return "N/A"
    return speed_str.replace("MB/s", " Mo/s").replace("GB/s", " Go/s").replace("KB/s", " Ko/s")


def format_eta(eta_str):
    """
    Formate un ETA rsync en format compact et verbose.

    Returns:
        tuple: (compact, verbose)
        - compact: "[~2 h]" ou "[~15 m]"
        - verbose: "2 h 15 min 30 s"
    """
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

    # Comptage des tâches en cours
    running_statuses = {'RUNNING', 'PAUSED', 'PAUSING', 'RESUMING', 'VERIFYING_SERVER', 'PENDING', 'DISCONNECTED', 'CANCELLING'}
    running_count = len([j for j in jobs if j.get('status') in running_statuses])
    success_count = len([j for j in jobs if j.get('status') == 'VERIFIED_OK'])
    error_statuses = {'FAILED', 'CORRUPTED', 'FAILED_EJECT', 'CANCELLED', 'TRANSFER_ERROR'}
    error_count = len([j for j in jobs if j.get('status') in error_statuses])

    parts = []

    # En cours (en premier pour visibilité)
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


def humanize_timestamp(ts):
    """Convertit un timestamp float en chaîne lisible."""
    if isinstance(ts, (int, float)) and ts > 0:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    return ts
