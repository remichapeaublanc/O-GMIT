"""
O-GMIT Brique 2 - Règles de Filtrage Multi-Fabricants
======================================================
Source: SPECS_FILTRAGE_EXHAUSTIF_MULTICAM.md

Basé sur le rapport de recherche exhaustif couvrant ~20 fabricants.
"""

import os
import glob
import re
from pathlib import Path
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass
from enum import Enum


class FileCategory(Enum):
    """Catégories de fichiers selon taxonomie O-GMIT"""
    MASTER = "master"       # Essence vidéo/audio principale - COPIER
    SYMBIOTE = "symbiote"   # Métadonnées critiques - COPIER
    PROXY = "proxy"         # Version basse résolution - CONDITIONNEL
    PARASITE = "parasite"   # Fichiers système - IGNORER


@dataclass
class FilterRules:
    """Règles de filtrage pour un fabricant"""
    master_ext: List[str]
    symbiote_ext: Optional[List[str]] = None
    proxy_ext: Optional[List[str]] = None
    ignore_ext: Optional[List[str]] = None
    preserve_structure: bool = True
    rename_allowed: bool = False
    chaptering_regex: Optional[str] = None
    atomic_folders: Optional[List[str]] = None  # Dossiers à copier entièrement


# Configuration complète par fabricant
FILTER_RULES: Dict[str, FilterRules] = {
    # ============================================================
    # CINÉMA NUMÉRIQUE
    # ============================================================
    "RED": FilterRules(
        master_ext=[".r3d"],
        symbiote_ext=[".rmd"],
        proxy_ext=[".mov"],
        ignore_ext=[".rtn"],
        preserve_structure=True,
        rename_allowed=False,
    ),
    "ARRI": FilterRules(
        master_ext=[".mxf", ".mov", ".ari", ".arx"],
        symbiote_ext=[".ale", ".xml"],
        ignore_ext=[".frameline"],
        preserve_structure=False,
        rename_allowed=False,
    ),
    "SONY_PRO": FilterRules(
        master_ext=[".mxf"],
        symbiote_ext=[".xml", ".bim"],
        proxy_ext=[".sub"],
        ignore_ext=[".s01", ".k01"],
        preserve_structure=True,
        rename_allowed=False,
    ),
    "CANON_CINEMA": FilterRules(
        master_ext=[".crm", ".mxf"],
        symbiote_ext=[".xml", ".cif", ".cpf", ".mip", ".sif"],
        preserve_structure=True,
        rename_allowed=False,
    ),
    "BLACKMAGIC": FilterRules(
        master_ext=[".braw", ".dng"],
        symbiote_ext=[".sidecar"],
        preserve_structure=False,
        rename_allowed=False,
        atomic_folders=["*_dng"],  # CinemaDNG : copier dossier entier
    ),

    # ============================================================
    # HYBRIDES (Mirrorless Prosumer)
    # ============================================================
    "SONY_ALPHA": FilterRules(
        master_ext=[".mp4"],
        symbiote_ext=[".xml"],
        preserve_structure=True,
        rename_allowed=True,
    ),
    "PANASONIC": FilterRules(
        master_ext=[".mov", ".mp4"],
        ignore_ext=[".tmb", ".pbf"],
        preserve_structure=False,
        rename_allowed=True,
    ),
    "NIKON": FilterRules(
        master_ext=[".nev", ".mp4", ".mov"],
        preserve_structure=False,
        rename_allowed=True,
    ),
    "FUJIFILM": FilterRules(
        master_ext=[".mov", ".mp4"],
        preserve_structure=False,
        rename_allowed=True,  # IMPORTANT: compteur réinitialisé fréquemment
    ),
    "CANON_EOS": FilterRules(
        master_ext=[".mp4", ".mov"],
        preserve_structure=False,
        rename_allowed=True,
    ),

    # ============================================================
    # ACTION CAMS ET DRONES
    # ============================================================
    "GOPRO": FilterRules(
        master_ext=[".mp4"],
        proxy_ext=[".lrv"],
        ignore_ext=[".thm"],
        preserve_structure=False,
        rename_allowed=True,
        chaptering_regex=r"G[HXL](\d{2})(\d{4})\.MP4",  # GH01XXXX, GH02XXXX
    ),
    "DJI": FilterRules(
        master_ext=[".mp4", ".mov"],
        symbiote_ext=[".srt"],  # CRITIQUE: télémétrie GPS
        proxy_ext=[".lrf"],
        preserve_structure=False,
        rename_allowed=True,
    ),
    "INSTA360": FilterRules(
        master_ext=[".insv", ".insp", ".mp4"],
        proxy_ext=["preview_*.mp4"],
        preserve_structure=False,
        rename_allowed=True,
        atomic_folders=["Pro2_*"],  # 6 objectifs = volume atomique
    ),

    # ============================================================
    # SMARTPHONES
    # ============================================================
    "APPLE_IOS": FilterRules(
        master_ext=[".mov", ".mp4"],
        symbiote_ext=[".aae"],  # Éditions non destructives
        preserve_structure=False,
        rename_allowed=True,
    ),
    "ANDROID": FilterRules(
        master_ext=[".mp4", ".mov"],
        preserve_structure=False,
        rename_allowed=True,
    ),

    # ============================================================
    # ENREGISTREURS EXTERNES
    # ============================================================
    "ATOMOS": FilterRules(
        master_ext=[".mov"],
        symbiote_ext=[".xml"],
        preserve_structure=False,
        rename_allowed=False,
    ),
    "SOUND_DEVICES": FilterRules(
        master_ext=[".wav"],
        symbiote_ext=[".pdf", ".csv"],  # Sound Report
        preserve_structure=False,
        rename_allowed=False,
    ),

    # ============================================================
    # FALLBACK
    # ============================================================
    "UNKNOWN": FilterRules(
        master_ext=[".mp4", ".mov", ".mxf", ".avi", ".mkv", ".wav", ".mp3"],
        symbiote_ext=[".xml", ".json", ".txt"],
        preserve_structure=False,
        rename_allowed=True,
    ),
}


# Fichiers parasites universels (macOS/Windows)
UNIVERSAL_PARASITES = [
    # macOS
    ".DS_Store",
    "._*",
    ".Spotlight-V100",
    ".Trashes",
    ".fseventsd",
    ".TemporaryItems",
    # Windows
    "Thumbs.db",
    "Desktop.ini",
    "$RECYCLE.BIN",
    "System Volume Information",
    # Temporaires
    "*.tmp",
    "*.bak",
    "~*",
]


def identify_source(root_path: str) -> str:
    """
    Identifie le fabricant par empreinte de structure de dossiers.

    Args:
        root_path: Chemin racine du volume/carte à analyser

    Returns:
        Identifiant du fabricant (ex: "RED", "ARRI", "GOPRO")
    """
    root = Path(root_path)

    # RED: présence de dossiers .RDM
    if list(root.glob("**/*.RDM")):
        return "RED"

    # ARRI: présence de .ale
    if list(root.glob("**/*.ale")):
        return "ARRI"

    # Sony Pro: structure XDROOT
    if (root / "XDROOT").exists():
        return "SONY_PRO"

    # Sony Alpha: M4ROOT dans PRIVATE
    if (root / "PRIVATE" / "M4ROOT").exists():
        return "SONY_ALPHA"

    # Canon Cinema: CONTENTS avec CLIPS
    if (root / "CONTENTS" / "CLIPS001").exists():
        return "CANON_CINEMA"

    # Blackmagic: fichiers .braw
    if list(root.glob("**/*.braw")):
        return "BLACKMAGIC"

    # GoPro: DCIM/100GOPRO
    if (root / "DCIM" / "100GOPRO").exists():
        return "GOPRO"

    # DJI: DCIM/100MEDIA avec .SRT
    if list(root.glob("DCIM/100MEDIA/*.SRT")):
        return "DJI"

    # Insta360: fichiers .insv
    if list(root.glob("**/*.insv")):
        return "INSTA360"

    # Panasonic: PANA_GRP
    if (root / "PRIVATE" / "PANA_GRP").exists():
        return "PANASONIC"

    # Fujifilm: dossiers *_FUJI
    if list(root.glob("DCIM/*_FUJI")):
        return "FUJIFILM"

    # Nikon: fichiers .NEV
    if list(root.glob("**/*.NEV")):
        return "NIKON"

    # Atomos
    if (root / "ATOMOS").exists():
        return "ATOMOS"

    # iOS: 100APPLE
    if (root / "DCIM" / "100APPLE").exists():
        return "APPLE_IOS"

    # Android générique
    if (root / "DCIM" / "Camera").exists():
        return "ANDROID"

    # Canon EOS hybride
    if list(root.glob("DCIM/*CANON")):
        return "CANON_EOS"

    return "UNKNOWN"


def classify_file(file_path: str, source_type: str) -> FileCategory:
    """
    Classifie un fichier selon les règles du fabricant.

    Args:
        file_path: Chemin du fichier
        source_type: Type de source identifié

    Returns:
        Catégorie du fichier (MASTER, SYMBIOTE, PROXY, PARASITE)
    """
    path = Path(file_path)
    ext = path.suffix.lower()
    name = path.name

    # Vérifier d'abord les parasites universels
    for pattern in UNIVERSAL_PARASITES:
        if pattern.startswith("*"):
            if name.endswith(pattern[1:]):
                return FileCategory.PARASITE
        elif pattern.endswith("*"):
            if name.startswith(pattern[:-1]):
                return FileCategory.PARASITE
        elif name == pattern or path.match(pattern):
            return FileCategory.PARASITE

    # Obtenir les règles du fabricant
    rules = FILTER_RULES.get(source_type, FILTER_RULES["UNKNOWN"])

    # Classifier selon les règles
    if ext in [e.lower() for e in rules.master_ext]:
        return FileCategory.MASTER

    if rules.symbiote_ext and ext in [e.lower() for e in rules.symbiote_ext]:
        return FileCategory.SYMBIOTE

    if rules.proxy_ext and ext in [e.lower() for e in (rules.proxy_ext or [])]:
        return FileCategory.PROXY

    if rules.ignore_ext and ext in [e.lower() for e in (rules.ignore_ext or [])]:
        return FileCategory.PARASITE

    # Par défaut, si extension vidéo connue
    video_extensions = [".mp4", ".mov", ".mxf", ".avi", ".mkv", ".r3d", ".braw"]
    audio_extensions = [".wav", ".mp3", ".aac", ".aiff"]

    if ext in video_extensions or ext in audio_extensions:
        return FileCategory.MASTER

    return FileCategory.PARASITE


def group_gopro_chapters(files: List[str]) -> Dict[str, List[str]]:
    """
    Groupe les chapitres GoPro ensemble.

    GH010001.MP4, GH020001.MP4, GH030001.MP4 → clip 0001 (3 chapitres)

    Args:
        files: Liste des fichiers

    Returns:
        Dict clip_id → liste des fichiers de ce clip
    """
    pattern = re.compile(r"G[HXL](\d{2})(\d{4})\.MP4", re.IGNORECASE)
    groups = {}

    for f in files:
        name = Path(f).name
        match = pattern.match(name)
        if match:
            chapter_num = match.group(1)
            clip_id = match.group(2)

            if clip_id not in groups:
                groups[clip_id] = []
            groups[clip_id].append((int(chapter_num), f))

    # Trier par numéro de chapitre
    for clip_id in groups:
        groups[clip_id].sort(key=lambda x: x[0])
        groups[clip_id] = [f for _, f in groups[clip_id]]

    return groups


def safe_rename(original_name: str, source_type: str, date_str: str, camera_id: str) -> str:
    """
    Renomme les fichiers sources consommateur pour éviter collisions.

    Args:
        original_name: Nom original du fichier
        source_type: Type de source
        date_str: Date au format YYYYMMDD
        camera_id: Identifiant de la caméra/appareil

    Returns:
        Nouveau nom (ou original si renommage interdit)
    """
    rules = FILTER_RULES.get(source_type, FILTER_RULES["UNKNOWN"])

    if not rules.rename_allowed:
        # RED, ARRI, Sony Pro: ne jamais renommer
        return original_name

    # Format: YYYYMMDD_CamID_OriginalName
    base, ext = os.path.splitext(original_name)
    return f"{date_str}_{camera_id}_{base}{ext}"


def scan_and_filter(root_path: str, include_proxies: bool = False) -> Dict:
    """
    Scan complet d'un volume et classification de tous les fichiers.

    Args:
        root_path: Chemin racine
        include_proxies: Inclure les proxies dans le résultat

    Returns:
        Dictionnaire avec les fichiers classifiés
    """
    source_type = identify_source(root_path)
    rules = FILTER_RULES.get(source_type, FILTER_RULES["UNKNOWN"])

    result = {
        "source_type": source_type,
        "rules": {
            "preserve_structure": rules.preserve_structure,
            "rename_allowed": rules.rename_allowed,
        },
        "files": {
            "masters": [],
            "symbiotes": [],
            "proxies": [],
            "parasites": [],
        },
        "stats": {
            "total_scanned": 0,
            "masters_count": 0,
            "masters_size_bytes": 0,
            "symbiotes_count": 0,
            "proxies_count": 0,
            "parasites_count": 0,
        }
    }

    root = Path(root_path)

    for file_path in root.rglob("*"):
        if file_path.is_file():
            # v12.6: Ignorer les fichiers vides (harmonisation avec B1 Agent)
            # Les fichiers de 0 octets sont des marqueurs système (ex: SONYCARD.IND)
            try:
                file_size = file_path.stat().st_size
                if file_size == 0:
                    continue
            except OSError:
                continue

            result["stats"]["total_scanned"] += 1

            category = classify_file(str(file_path), source_type)
            rel_path = str(file_path.relative_to(root))

            file_info = {
                "path": rel_path,
                "name": file_path.name,
                "size_bytes": file_size,
                "category": category.value,
            }

            if category == FileCategory.MASTER:
                result["files"]["masters"].append(file_info)
                result["stats"]["masters_count"] += 1
                result["stats"]["masters_size_bytes"] += file_size
            elif category == FileCategory.SYMBIOTE:
                result["files"]["symbiotes"].append(file_info)
                result["stats"]["symbiotes_count"] += 1
            elif category == FileCategory.PROXY:
                if include_proxies:
                    result["files"]["proxies"].append(file_info)
                result["stats"]["proxies_count"] += 1
            else:
                result["files"]["parasites"].append(file_info)
                result["stats"]["parasites_count"] += 1

    # Gestion spéciale GoPro
    if source_type == "GOPRO":
        master_files = [f["path"] for f in result["files"]["masters"]]
        result["gopro_chapters"] = group_gopro_chapters(master_files)

    return result
