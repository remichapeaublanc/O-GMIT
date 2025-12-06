import os
import psutil
import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

# Mettez ici les noms de volumes que vous voulez TOUJOURS ignorer
IGNORE_VOLUMES = {"Macintosh HD", "Time Machine", "O-GMIT_tests", "docker"}


def get_available_drives() -> List[Dict[str, Any]]:
    """Scanne /Volumes et renvoie une liste de disques valides."""
    drives = []
    try:
        partitions = psutil.disk_partitions(all=False)
        for p in partitions:
            # Ne garder que ce qui est dans /Volumes
            if p.mountpoint.startswith("/Volumes"):
                drive_name = os.path.basename(p.mountpoint)

                # Filtrer les noms à ignorer
                if drive_name in IGNORE_VOLUMES or drive_name.startswith("."):
                    continue

                # Obtenir la taille
                try:
                    usage = psutil.disk_usage(p.mountpoint)

                    # --- MODIFICATION v7.5.1 : Base 10 (Format macOS Finder) ---
                    # macOS utilise 1000^3 (GB) et non 1024^3 (GiB) pour l'affichage
                    divisor = 1000 ** 3

                    drives.append({
                        "name": drive_name,
                        "mountpoint": p.mountpoint,
                        "size_gb": round(usage.total / divisor, 2),
                        "used_gb": round(usage.used / divisor, 2)
                    })
                except Exception:
                    # Le disque est peut-être en cours d'éjection, on l'ignore
                    pass

    except Exception as e:
        logger.error(f"Erreur lors du scan des disques : {e}", exc_info=True)

    logger.debug("Disques détectés : %s", drives)
    return drives