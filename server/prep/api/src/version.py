"""
O-GMIT B2 Prep - Version centralisée
=====================================
Source unique de vérité pour la version de la brique B2.

Utilisée par:
- main.py (FastAPI, health check)
- api_v3.py (endpoints stats)

Créé: v3.2.1 (2025-12-28)
"""

# Version de la brique B2 Prep
# Format: MAJOR.MINOR.PATCH
# - MAJOR: Changements incompatibles d'API
# - MINOR: Nouvelles fonctionnalités rétro-compatibles
# - PATCH: Corrections de bugs
__version__ = "3.2.1"

# Alias pour compatibilité
VERSION = __version__
