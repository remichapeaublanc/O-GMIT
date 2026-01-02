"""
O-GMIT B3 Notes - Configuration des tests
==========================================
Fixtures partagées pour tous les tests de l'API Notes.
"""

import os
import sys
import tempfile
import pytest
from typing import Generator, Dict
from unittest.mock import patch, MagicMock

# Ajouter src au path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from fastapi.testclient import TestClient


# =============================================================================
# Fixtures de base
# =============================================================================

@pytest.fixture(scope="function")
def temp_data_dir() -> Generator[str, None, None]:
    """Crée un répertoire temporaire pour les données de test (un par test)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def mock_tokens() -> Dict:
    """Tokens de test."""
    return {
        "test_admin_token": {
            "token": "test_admin_token",
            "name": "Test Admin",
            "role": "admin",
            "active": True
        },
        "test_team_token": {
            "token": "test_team_token",
            "name": "Test Team",
            "role": "team",
            "active": True
        },
        "test_operator_token": {
            "token": "test_operator_token",
            "name": "Test Operator",
            "role": "operator",
            "active": True
        }
    }


@pytest.fixture
def mock_auth(mock_tokens):
    """Mock le système d'authentification."""
    def get_token_info(token: str):
        return mock_tokens.get(token)

    with patch("auth.load_tokens", return_value=mock_tokens):
        with patch("auth.get_token_info", side_effect=get_token_info):
            with patch("auth.os.path.exists", return_value=True):
                yield mock_tokens


@pytest.fixture
def client(temp_data_dir, mock_auth) -> Generator[TestClient, None, None]:
    """
    Client de test FastAPI avec DB en mémoire et auth mockée.
    """
    # Configurer l'environnement de test
    os.environ["DATA_DIR"] = temp_data_dir
    os.environ["TOKENS_FILE"] = "/fake/tokens.yaml"

    # Importer l'app après avoir configuré l'environnement
    from main import app, init_db, DB_PATH

    # Patcher le chemin de la DB
    with patch("main.DB_PATH", os.path.join(temp_data_dir, "test_notes.db")):
        with patch("main.TASKS_JSON_PATH", os.path.join(temp_data_dir, "tasks.json")):
            # Créer un fichier tasks.json vide pour les tests
            tasks_path = os.path.join(temp_data_dir, "tasks.json")
            with open(tasks_path, "w") as f:
                f.write('{"jobs": []}')

            # Initialiser la DB de test
            init_db()

            with TestClient(app) as test_client:
                yield test_client


@pytest.fixture
def admin_headers() -> Dict[str, str]:
    """Headers avec token admin."""
    return {"X-API-Token": "test_admin_token"}


@pytest.fixture
def team_headers() -> Dict[str, str]:
    """Headers avec token team."""
    return {"X-API-Token": "test_team_token"}


@pytest.fixture
def operator_headers() -> Dict[str, str]:
    """Headers avec token operator."""
    return {"X-API-Token": "test_operator_token"}


@pytest.fixture
def invalid_headers() -> Dict[str, str]:
    """Headers avec token invalide."""
    return {"X-API-Token": "invalid_token_xyz"}


# =============================================================================
# Fixtures de données
# =============================================================================

@pytest.fixture
def sample_note() -> Dict:
    """Note de test standard."""
    return {
        "id": "test-note-001",
        "content": "Test note content - belle scène de coucher de soleil",
        "operator": "REMI",
        "camera": "A7S3",
        "day": "2025-01-02",
        "rating": 4,
        "time": "18:30",
        "time_of_day": "coucher-soleil",
        "other_operators": ["SANDRO"],
        "competitors": ["42", "13"],
        "location_tags": ["désert", "dunes"],
        "custom_tags": ["moto", "panorama"],
        "latitude": 31.7917,
        "longitude": -7.0926,
        "gps_accuracy": 5.0,
        "scene": "S01",
        "shot": "P003",
        "version": 1,
        "created_at": "2025-01-02T18:30:00Z",
        "updated_at": "2025-01-02T18:30:00Z"
    }


@pytest.fixture
def sample_note_minimal() -> Dict:
    """Note de test minimale (champs requis uniquement)."""
    return {
        "id": "test-note-minimal",
        "content": "Note minimale",
        "operator": "SANDRO",
        "version": 1,
        "created_at": "2025-01-02T10:00:00Z",
        "updated_at": "2025-01-02T10:00:00Z"
    }


@pytest.fixture
def sample_sync_request(sample_note) -> Dict:
    """Requête de synchronisation de test."""
    return {
        "device_id": "test-device-001",
        "operator": "REMI",
        "notes": [sample_note],
        "last_sync": None
    }


@pytest.fixture
def mock_b1_tasks(temp_data_dir) -> Generator[None, None, None]:
    """Crée des tâches B1 mockées pour les tests de matching."""
    tasks_data = {
        "jobs": [
            {
                "id": "task-001",
                "name": "A7S3_20250102",
                "status": "completed",
                "cadreur": "REMI",
                "camera": "A7S3",
                "shoot_date": "2025-01-02",
                "source_path": "/rushes/A7S3_20250102"
            },
            {
                "id": "task-002",
                "name": "FX6_20250102",
                "status": "completed",
                "cadreur": "SANDRO",
                "camera": "FX6",
                "shoot_date": "2025-01-02",
                "source_path": "/rushes/FX6_20250102"
            },
            {
                "id": "task-003",
                "name": "A7S3_20250101",
                "status": "in_progress",
                "cadreur": "REMI",
                "camera": "A7S3",
                "shoot_date": "2025-01-01",
                "source_path": "/rushes/A7S3_20250101"
            }
        ]
    }

    import json
    tasks_path = os.path.join(temp_data_dir, "tasks.json")
    with open(tasks_path, "w") as f:
        json.dump(tasks_data, f)

    yield
