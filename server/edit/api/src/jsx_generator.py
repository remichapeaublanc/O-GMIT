"""
O-GMIT Brique 4 - Générateur JSX ExtendScript
==============================================
Génère des scripts ExtendScript pour Adobe Premiere Pro
à partir des données B1/B2/B3.

Fonctionnalités:
- Attachement automatique des proxies
- Mute des pistes audio LTC
- Configuration colorimétrique par bin
- Script maître combiné

Version: 1.0.0
Date: 2025-12-29
"""

import logging
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape

from db import get_db
from config import get_edit_config

logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURATION
# =============================================================================

# Chemin des templates JSX
TEMPLATES_DIR = Path(__file__).parent / "templates" / "jsx"

# Mapping profil colorimétrique -> preset Lumetri suggéré
COLOR_PROFILE_PRESETS = {
    "slog3": {
        "bin_name": "01_SONY_SLOG3",
        "preset_name": "SLog3_to_Rec709",
        "color_space": "S-Log3",
        "lut_file": "Sony_SLog3_SGamut3.Cine_to_Rec709.cube"
    },
    "dlog": {
        "bin_name": "02_DJI_DLOG",
        "preset_name": "DLog_to_Rec709",
        "color_space": "D-Log",
        "lut_file": "DJI_DLog_to_Rec709.cube"
    },
    "rec709": {
        "bin_name": "03_REC709",
        "preset_name": None,
        "color_space": "Rec.709",
        "lut_file": None
    },
    "hlg": {
        "bin_name": "04_HLG",
        "preset_name": "HLG_to_Rec709",
        "color_space": "HLG",
        "lut_file": None
    }
}


# =============================================================================
# DATACLASSES
# =============================================================================

@dataclass
class ProxyMapping:
    """Mapping original -> proxy."""
    original_path: str
    proxy_path: str
    clip_name: Optional[str] = None


@dataclass
class LtcClipInfo:
    """Information sur un clip avec audio LTC."""
    name: str
    ltc_channel: int = 1  # Canal audio contenant le LTC (0-indexed)
    file_path: Optional[str] = None


@dataclass
class ColorProfile:
    """Profil colorimétrique pour un bin."""
    bin_name: str
    preset_name: str
    color_space: str
    lut_file: Optional[str] = None


@dataclass
class JSXGenerationOptions:
    """Options pour la génération JSX."""
    include_proxies: bool = True
    include_ltc_mute: bool = True
    include_color_info: bool = True
    default_ltc_channel: int = 1


@dataclass
class JSXGenerationReport:
    """Rapport de génération JSX."""
    project_name: str
    output_path: str
    script_type: str  # master, proxies, ltc, luts
    proxy_count: int = 0
    ltc_clips_count: int = 0
    color_profiles_count: int = 0
    generation_time_ms: int = 0
    errors: List[str] = field(default_factory=list)


# =============================================================================
# GÉNÉRATEUR JSX
# =============================================================================

class JSXGenerator:
    """
    Générateur de scripts ExtendScript pour Premiere Pro.

    Usage:
        gen = JSXGenerator()
        gen.generate_master_script(
            project_name="LRT2026_J01",
            output_path="/path/to/output.jsx",
            proxy_mappings=[...],
            ltc_clips=[...],
            color_profiles=[...]
        )
    """

    def __init__(self, templates_dir: Optional[Path] = None):
        """
        Initialise le générateur JSX.

        Args:
            templates_dir: Chemin vers le dossier des templates Jinja2
        """
        self.templates_dir = templates_dir or TEMPLATES_DIR

        # Vérifier que le dossier templates existe
        if not self.templates_dir.exists():
            logger.warning(f"Templates directory not found: {self.templates_dir}")
            self.templates_dir.mkdir(parents=True, exist_ok=True)

        # Configurer Jinja2
        self.env = Environment(
            loader=FileSystemLoader(str(self.templates_dir)),
            autoescape=select_autoescape(['html', 'xml']),
            trim_blocks=True,
            lstrip_blocks=True
        )

    def _render_template(
        self,
        template_name: str,
        context: Dict[str, Any]
    ) -> str:
        """
        Rend un template avec le contexte donné.

        Args:
            template_name: Nom du fichier template
            context: Dictionnaire de contexte

        Returns:
            Contenu du script généré
        """
        try:
            template = self.env.get_template(template_name)
            return template.render(**context)
        except Exception as e:
            logger.error(f"Failed to render template {template_name}: {e}")
            raise

    def generate_attach_proxies(
        self,
        project_name: str,
        output_path: str,
        proxy_mappings: List[ProxyMapping]
    ) -> JSXGenerationReport:
        """
        Génère le script d'attachement des proxies.

        Args:
            project_name: Nom du projet
            output_path: Chemin du fichier JSX de sortie
            proxy_mappings: Liste des mappings original->proxy

        Returns:
            Rapport de génération
        """
        start_time = datetime.now()

        report = JSXGenerationReport(
            project_name=project_name,
            output_path=output_path,
            script_type="proxies",
            proxy_count=len(proxy_mappings)
        )

        try:
            context = {
                "project_name": project_name,
                "generation_date": datetime.now().isoformat(),
                "proxy_count": len(proxy_mappings),
                "proxy_mappings": [
                    {
                        "original_path": self._escape_js_string(m.original_path),
                        "proxy_path": self._escape_js_string(m.proxy_path)
                    }
                    for m in proxy_mappings
                ]
            }

            content = self._render_template("attach_proxies.jsx.j2", context)

            # Écrire le fichier
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(content)

            logger.info(f"Generated attach_proxies script: {output_path}")

        except Exception as e:
            report.errors.append(str(e))
            logger.error(f"Failed to generate attach_proxies: {e}")

        report.generation_time_ms = int(
            (datetime.now() - start_time).total_seconds() * 1000
        )
        return report

    def generate_mute_ltc(
        self,
        project_name: str,
        output_path: str,
        ltc_clips: List[LtcClipInfo],
        default_ltc_channel: int = 1
    ) -> JSXGenerationReport:
        """
        Génère le script de mute audio LTC.

        Args:
            project_name: Nom du projet
            output_path: Chemin du fichier JSX de sortie
            ltc_clips: Liste des clips avec LTC
            default_ltc_channel: Canal LTC par défaut

        Returns:
            Rapport de génération
        """
        start_time = datetime.now()

        report = JSXGenerationReport(
            project_name=project_name,
            output_path=output_path,
            script_type="ltc",
            ltc_clips_count=len(ltc_clips)
        )

        try:
            context = {
                "project_name": project_name,
                "generation_date": datetime.now().isoformat(),
                "ltc_clips_count": len(ltc_clips),
                "default_ltc_channel": default_ltc_channel,
                "ltc_clips": [
                    {
                        "name": self._escape_js_string(c.name),
                        "ltc_channel": c.ltc_channel
                    }
                    for c in ltc_clips
                ]
            }

            content = self._render_template("mute_ltc.jsx.j2", context)

            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(content)

            logger.info(f"Generated mute_ltc script: {output_path}")

        except Exception as e:
            report.errors.append(str(e))
            logger.error(f"Failed to generate mute_ltc: {e}")

        report.generation_time_ms = int(
            (datetime.now() - start_time).total_seconds() * 1000
        )
        return report

    def generate_apply_luts(
        self,
        project_name: str,
        output_path: str,
        color_profiles: List[ColorProfile]
    ) -> JSXGenerationReport:
        """
        Génère le script d'application des LUTs.

        Args:
            project_name: Nom du projet
            output_path: Chemin du fichier JSX de sortie
            color_profiles: Liste des profils couleur par bin

        Returns:
            Rapport de génération
        """
        start_time = datetime.now()

        report = JSXGenerationReport(
            project_name=project_name,
            output_path=output_path,
            script_type="luts",
            color_profiles_count=len(color_profiles)
        )

        try:
            context = {
                "project_name": project_name,
                "generation_date": datetime.now().isoformat(),
                "color_profiles": [
                    {
                        "bin_name": self._escape_js_string(p.bin_name),
                        "preset_name": self._escape_js_string(p.preset_name or ""),
                        "color_space": self._escape_js_string(p.color_space),
                        "lut_file": self._escape_js_string(p.lut_file or "")
                    }
                    for p in color_profiles
                    if p.preset_name  # Ignorer les profils sans preset
                ]
            }

            content = self._render_template("apply_luts.jsx.j2", context)

            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(content)

            logger.info(f"Generated apply_luts script: {output_path}")

        except Exception as e:
            report.errors.append(str(e))
            logger.error(f"Failed to generate apply_luts: {e}")

        report.generation_time_ms = int(
            (datetime.now() - start_time).total_seconds() * 1000
        )
        return report

    def generate_master_script(
        self,
        project_name: str,
        output_path: str,
        day: Optional[str] = None,
        proxy_mappings: Optional[List[ProxyMapping]] = None,
        ltc_clips: Optional[List[LtcClipInfo]] = None,
        color_profiles: Optional[List[ColorProfile]] = None
    ) -> JSXGenerationReport:
        """
        Génère le script maître qui combine toutes les opérations.

        Args:
            project_name: Nom du projet
            output_path: Chemin du fichier JSX de sortie
            day: Jour de tournage (optionnel)
            proxy_mappings: Liste des mappings original->proxy
            ltc_clips: Liste des clips avec LTC
            color_profiles: Liste des profils couleur

        Returns:
            Rapport de génération
        """
        start_time = datetime.now()

        proxy_mappings = proxy_mappings or []
        ltc_clips = ltc_clips or []
        color_profiles = color_profiles or []

        report = JSXGenerationReport(
            project_name=project_name,
            output_path=output_path,
            script_type="master",
            proxy_count=len(proxy_mappings),
            ltc_clips_count=len(ltc_clips),
            color_profiles_count=len(color_profiles)
        )

        try:
            context = {
                "project_name": project_name,
                "day": day or "ALL",
                "generation_date": datetime.now().isoformat(),
                "proxy_mappings": [
                    {
                        "original_path": self._escape_js_string(m.original_path),
                        "proxy_path": self._escape_js_string(m.proxy_path)
                    }
                    for m in proxy_mappings
                ],
                "ltc_clips": [
                    {
                        "name": self._escape_js_string(c.name),
                        "ltc_channel": c.ltc_channel
                    }
                    for c in ltc_clips
                ],
                "color_profiles": [
                    {
                        "bin_name": self._escape_js_string(p.bin_name),
                        "preset_name": self._escape_js_string(p.preset_name or ""),
                        "color_space": self._escape_js_string(p.color_space)
                    }
                    for p in color_profiles
                    if p.preset_name
                ]
            }

            content = self._render_template("post_import_master.jsx.j2", context)

            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(content)

            logger.info(
                f"Generated master script: {output_path} "
                f"({len(proxy_mappings)} proxies, {len(ltc_clips)} LTC, "
                f"{len(color_profiles)} colors)"
            )

        except Exception as e:
            report.errors.append(str(e))
            logger.error(f"Failed to generate master script: {e}")

        report.generation_time_ms = int(
            (datetime.now() - start_time).total_seconds() * 1000
        )
        return report

    @staticmethod
    def _escape_js_string(s: str) -> str:
        """Échappe une chaîne pour utilisation en JavaScript."""
        if not s:
            return ""
        return (s
                .replace("\\", "\\\\")
                .replace('"', '\\"')
                .replace("'", "\\'")
                .replace("\n", "\\n")
                .replace("\r", "\\r"))


# =============================================================================
# FONCTIONS UTILITAIRES
# =============================================================================

def get_proxy_mappings_for_task(task_id: int) -> List[ProxyMapping]:
    """
    Récupère les mappings proxy pour une tâche.

    Args:
        task_id: ID de la tâche B1

    Returns:
        Liste de ProxyMapping
    """
    db = get_db()
    mappings = []

    # Récupérer les fichiers B1
    b1_files = db.get_b1_files(task_id)

    for file_data in b1_files:
        file_hash = file_data.get("sha256_hash", "")
        original_path = file_data.get("path", file_data.get("absolute_path", ""))

        if not original_path:
            continue

        # Chercher le proxy correspondant dans B2
        proxy_data = db.get_b2_proxy_by_source(file_hash) if file_hash else None

        if proxy_data and proxy_data.get("proxy_path"):
            mappings.append(ProxyMapping(
                original_path=original_path,
                proxy_path=proxy_data["proxy_path"],
                clip_name=file_data.get("filename", "")
            ))

    return mappings


def get_color_profiles_from_b2() -> List[ColorProfile]:
    """
    Génère les profils couleur à partir des métadonnées B2.

    Returns:
        Liste de ColorProfile
    """
    # Pour l'instant, retourner les profils par défaut
    # TODO: Lire les métadonnées color_transfer de B2 pour personnaliser
    return [
        ColorProfile(**profile)
        for profile in COLOR_PROFILE_PRESETS.values()
        if profile.get("preset_name")
    ]


def generate_jsx_for_task(
    task_id: int,
    project_name: str,
    output_dir: str,
    options: Optional[JSXGenerationOptions] = None
) -> Dict[str, JSXGenerationReport]:
    """
    Génère tous les scripts JSX pour une tâche.

    Args:
        task_id: ID de la tâche B1
        project_name: Nom du projet
        output_dir: Dossier de sortie
        options: Options de génération

    Returns:
        Dictionnaire des rapports par type de script
    """
    options = options or JSXGenerationOptions()
    gen = JSXGenerator()
    reports = {}

    # Récupérer les données
    proxy_mappings = get_proxy_mappings_for_task(task_id) if options.include_proxies else []
    ltc_clips = []  # TODO: Détecter depuis B2 (metadata audio)
    color_profiles = get_color_profiles_from_b2() if options.include_color_info else []

    # Générer le script maître
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    master_path = Path(output_dir) / f"{project_name}_{timestamp}_PostImport.jsx"

    reports["master"] = gen.generate_master_script(
        project_name=project_name,
        output_path=str(master_path),
        proxy_mappings=proxy_mappings,
        ltc_clips=ltc_clips,
        color_profiles=color_profiles
    )

    return reports


# =============================================================================
# EXPORTS
# =============================================================================

__all__ = [
    "JSXGenerator",
    "ProxyMapping",
    "LtcClipInfo",
    "ColorProfile",
    "JSXGenerationOptions",
    "JSXGenerationReport",
    "get_proxy_mappings_for_task",
    "get_color_profiles_from_b2",
    "generate_jsx_for_task",
    "COLOR_PROFILE_PRESETS",
]
