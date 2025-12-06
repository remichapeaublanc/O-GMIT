"""
Configuration pytest pour les tests O-GMIT API
"""
import os
import sys
import pytest
import tempfile
import json

# Ajouter le dossier src au path pour les imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

# Variables d'environnement pour les tests
os.environ.setdefault("STATE_FILE_PATH", "/tmp/test_tasks.json")
os.environ.setdefault("WAL_FILE_PATH", "/tmp/test_wal.log")
os.environ.setdefault("UPLOADS_DIR", "/tmp/test_uploads")
os.environ.setdefault("NAS_ROOT_MOUNT_POINT", "/tmp/test_nas")
os.environ.setdefault("CONFIG_FILE_PATH", "/tmp/test_config")


@pytest.fixture
def temp_dir():
    """Crée un dossier temporaire pour les tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def sample_job():
    """Retourne un job de test."""
    return {
        "id": "job_test_123",
        "upload_id": "upl_test_123",
        "project_name": "TEST_PROJECT",
        "cadreur": "TESTEUR",
        "camera": "TEST_CAM",
        "shoot_date": "2025-11-28",
        "status": "PENDING",
        "progress": 0,
        "total_files": 5,
        "total_size": 1000000,
        "created_at": 1732800000.0
    }


@pytest.fixture
def sample_file_manifest():
    """Retourne un manifeste de fichiers de test."""
    return [
        {"path": "test/file1.mov", "size": 100000, "quick_hash": "abc123"},
        {"path": "test/file2.mov", "size": 200000, "quick_hash": "def456"},
        {"path": "test/file3.mov", "size": 300000, "quick_hash": "ghi789"},
    ]


@pytest.fixture
def mock_tokens_yaml(temp_dir):
    """Crée un fichier tokens.yaml de test."""
    tokens_file = os.path.join(temp_dir, "tokens.yaml")
    tokens_content = """
settings:
  guest_enabled: false
  log_user_actions: true

roles:
  admin:
    can_upload: true
    can_access_dashboard: true
    can_block_devices: true
  team:
    can_upload: true
    can_access_dashboard: true
    can_block_devices: false

tokens:
  - token: "test_admin_token"
    name: "Test Admin"
    role: "admin"
    active: true
  - token: "test_team_token"
    name: "Test Team"
    role: "team"
    active: true
  - token: "test_inactive_token"
    name: "Inactive User"
    role: "team"
    active: false
"""
    with open(tokens_file, 'w') as f:
        f.write(tokens_content)
    return tokens_file
