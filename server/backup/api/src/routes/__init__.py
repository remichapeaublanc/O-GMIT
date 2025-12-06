"""
Routes API O-GMIT v11.4

Ce module expose tous les routers FastAPI.
"""
from fastapi import APIRouter

from .health import router as health_router
from .state import router as state_router
from .jobs import router as jobs_router
from .uploads import router as uploads_router
from .config import router as config_router
from .admin import router as admin_router
from .cards import router as cards_router
from .activity import router as activity_router
from .system import router as system_router
from .pwa import router as pwa_router
from .auth import router as auth_router

__all__ = [
    "health_router",
    "state_router",
    "jobs_router",
    "uploads_router",
    "config_router",
    "admin_router",
    "cards_router",
    "activity_router",
    "system_router",
    "pwa_router",
    "auth_router",
]
