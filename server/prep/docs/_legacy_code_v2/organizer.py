"""
O-GMIT Brique 2 - Organisation des Rushes
==========================================
Structure: YYYY-MM-DD/Cadreur/Camera/
Liens symboliques vers rushes originaux.
"""

import os
import shutil
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List
import json

from filter_rules import (
    identify_source,
    scan_and_filter,
    safe_rename,
    FileCategory,
    FILTER_RULES,
)


def get_media_date(file_path: str) -> str:
    """
    Extrait la date d'un fichier média (modification time ou metadata).

    Returns:
        Date au format YYYY-MM-DD
    """
    path = Path(file_path)

    # Utiliser la date de modification du fichier
    mtime = path.stat().st_mtime
    return datetime.fromtimestamp(mtime).strftime("%Y-%m-%d")


def create_organized_structure(
    source_path: str,
    destination_base: str,
    cadreur: str,
    camera: str,
    use_symlinks: bool = True,
    date_override: Optional[str] = None,
) -> Dict:
    """
    Crée une structure organisée des rushes.

    Structure cible:
        YYYY-MM-DD/
        └── Cadreur/
            └── Camera/
                ├── Masters/
                │   └── (fichiers ou liens)
                └── Symbiotes/
                    └── (métadonnées)

    Args:
        source_path: Chemin source (carte/volume)
        destination_base: Racine de destination
        cadreur: Nom du cadreur
        camera: Identifiant caméra
        use_symlinks: Utiliser des liens symboliques (True) ou copier (False)
        date_override: Forcer une date spécifique (sinon détection auto)

    Returns:
        Rapport de l'organisation
    """
    # Scanner et filtrer la source
    scan_result = scan_and_filter(source_path, include_proxies=False)
    source_type = scan_result["source_type"]
    rules = FILTER_RULES.get(source_type, FILTER_RULES["UNKNOWN"])

    report = {
        "source_path": source_path,
        "source_type": source_type,
        "cadreur": cadreur,
        "camera": camera,
        "use_symlinks": use_symlinks,
        "organized_files": [],
        "errors": [],
        "stats": {
            "masters_organized": 0,
            "symbiotes_organized": 0,
            "total_size_bytes": 0,
        }
    }

    # Déterminer la date
    if date_override:
        date_str = date_override
    elif scan_result["files"]["masters"]:
        # Prendre la date du premier master
        first_master = scan_result["files"]["masters"][0]
        full_path = Path(source_path) / first_master["path"]
        date_str = get_media_date(str(full_path))
    else:
        date_str = datetime.now().strftime("%Y-%m-%d")

    # Créer la structure de destination
    dest_root = Path(destination_base) / date_str / cadreur / camera
    masters_dir = dest_root / "Masters"
    symbiotes_dir = dest_root / "Symbiotes"

    masters_dir.mkdir(parents=True, exist_ok=True)
    symbiotes_dir.mkdir(parents=True, exist_ok=True)

    report["destination_path"] = str(dest_root)

    # Organiser les masters
    for master in scan_result["files"]["masters"]:
        src_path = Path(source_path) / master["path"]
        original_name = master["name"]

        # Renommer si autorisé
        if rules.rename_allowed:
            new_name = safe_rename(
                original_name,
                source_type,
                date_str.replace("-", ""),
                camera
            )
        else:
            new_name = original_name

        dest_path = masters_dir / new_name

        try:
            if use_symlinks:
                # Créer un lien symbolique
                if dest_path.exists():
                    dest_path.unlink()
                dest_path.symlink_to(src_path.resolve())
            else:
                # Copier le fichier
                if not dest_path.exists():
                    shutil.copy2(src_path, dest_path)

            report["organized_files"].append({
                "type": "master",
                "source": str(src_path),
                "destination": str(dest_path),
                "size_bytes": master["size_bytes"],
                "symlink": use_symlinks,
            })
            report["stats"]["masters_organized"] += 1
            report["stats"]["total_size_bytes"] += master["size_bytes"]

        except Exception as e:
            report["errors"].append({
                "file": str(src_path),
                "error": str(e),
            })

    # Organiser les symbiotes
    for symbiote in scan_result["files"]["symbiotes"]:
        src_path = Path(source_path) / symbiote["path"]
        original_name = symbiote["name"]

        # Les symbiotes gardent le même nom de base que leur master associé
        dest_path = symbiotes_dir / original_name

        try:
            if use_symlinks:
                if dest_path.exists():
                    dest_path.unlink()
                dest_path.symlink_to(src_path.resolve())
            else:
                if not dest_path.exists():
                    shutil.copy2(src_path, dest_path)

            report["organized_files"].append({
                "type": "symbiote",
                "source": str(src_path),
                "destination": str(dest_path),
                "size_bytes": symbiote["size_bytes"],
                "symlink": use_symlinks,
            })
            report["stats"]["symbiotes_organized"] += 1

        except Exception as e:
            report["errors"].append({
                "file": str(src_path),
                "error": str(e),
            })

    return report


def organize_multiple_cards(
    cards: List[Dict],
    destination_base: str,
    use_symlinks: bool = True,
) -> List[Dict]:
    """
    Organise plusieurs cartes/volumes en une seule opération.

    Args:
        cards: Liste de dicts avec {source_path, cadreur, camera, date (optional)}
        destination_base: Racine de destination
        use_symlinks: Utiliser des liens symboliques

    Returns:
        Liste des rapports d'organisation
    """
    reports = []

    for card in cards:
        report = create_organized_structure(
            source_path=card["source_path"],
            destination_base=destination_base,
            cadreur=card["cadreur"],
            camera=card["camera"],
            use_symlinks=use_symlinks,
            date_override=card.get("date"),
        )
        reports.append(report)

    return reports


def generate_manifest(destination_path: str) -> Dict:
    """
    Génère un manifeste de tous les fichiers organisés.

    Args:
        destination_path: Racine du projet organisé

    Returns:
        Manifeste JSON
    """
    manifest = {
        "generated_at": datetime.now().isoformat(),
        "root_path": destination_path,
        "days": {},
    }

    root = Path(destination_path)

    for day_dir in sorted(root.iterdir()):
        if not day_dir.is_dir():
            continue

        day_name = day_dir.name
        manifest["days"][day_name] = {
            "cadreurs": {},
        }

        for cadreur_dir in sorted(day_dir.iterdir()):
            if not cadreur_dir.is_dir():
                continue

            cadreur_name = cadreur_dir.name
            manifest["days"][day_name]["cadreurs"][cadreur_name] = {
                "cameras": {},
            }

            for camera_dir in sorted(cadreur_dir.iterdir()):
                if not camera_dir.is_dir():
                    continue

                camera_name = camera_dir.name
                masters_dir = camera_dir / "Masters"
                symbiotes_dir = camera_dir / "Symbiotes"

                masters = []
                symbiotes = []
                total_size = 0

                if masters_dir.exists():
                    for f in masters_dir.iterdir():
                        if f.is_file() or f.is_symlink():
                            size = f.stat().st_size if f.exists() else 0
                            masters.append({
                                "name": f.name,
                                "size_bytes": size,
                                "is_symlink": f.is_symlink(),
                            })
                            total_size += size

                if symbiotes_dir.exists():
                    for f in symbiotes_dir.iterdir():
                        if f.is_file() or f.is_symlink():
                            symbiotes.append({
                                "name": f.name,
                                "is_symlink": f.is_symlink(),
                            })

                manifest["days"][day_name]["cadreurs"][cadreur_name]["cameras"][camera_name] = {
                    "masters_count": len(masters),
                    "symbiotes_count": len(symbiotes),
                    "total_size_bytes": total_size,
                    "masters": masters,
                    "symbiotes": symbiotes,
                }

    return manifest
