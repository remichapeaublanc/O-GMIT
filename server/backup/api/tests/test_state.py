"""
Tests unitaires pour le module state.py
O-GMIT v10.14.2
"""
import pytest
import os
import sys
import json
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))


@pytest.fixture
def temp_state_file():
    """Crée un fichier state temporaire."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        initial_state = {
            "jobs": [],
            "drives": {},
            "heartbeats": {}
        }
        json.dump(initial_state, f)
        temp_path = f.name

    # Créer le dossier backups
    backup_dir = os.path.join(os.path.dirname(temp_path), "backups")
    os.makedirs(backup_dir, exist_ok=True)

    os.environ["STATE_FILE_PATH"] = temp_path

    yield temp_path

    # Nettoyer
    if os.path.exists(temp_path):
        os.unlink(temp_path)


class TestAddNewJob:
    """Tests d'ajout de jobs."""

    def test_add_new_job(self, temp_state_file, sample_job):
        """Test ajout d'un nouveau job."""
        import importlib
        import state
        importlib.reload(state)

        result = state.add_new_job(sample_job)

        assert result is not None
        assert result["id"] == sample_job["id"]
        assert result["status"] == "PENDING"

    def test_add_job_generates_id_if_missing(self, temp_state_file):
        """Test que l'ID est généré si absent."""
        import importlib
        import state
        importlib.reload(state)

        job_without_id = {
            "project_name": "TEST",
            "cadreur": "TESTEUR",
            "status": "PENDING"
        }

        result = state.add_new_job(job_without_id)

        assert result is not None
        assert "id" in result
        assert result["id"].startswith("job_")


class TestGetJob:
    """Tests de récupération de jobs."""

    def test_get_existing_job(self, temp_state_file, sample_job):
        """Test récupération d'un job existant."""
        import importlib
        import state
        importlib.reload(state)

        # Ajouter le job
        state.add_new_job(sample_job)

        # Le récupérer
        result = state.get_job(sample_job["id"])

        assert result is not None
        assert result["id"] == sample_job["id"]

    def test_get_nonexistent_job(self, temp_state_file):
        """Test récupération d'un job inexistant."""
        import importlib
        import state
        importlib.reload(state)

        result = state.get_job("job_does_not_exist")

        assert result is None


class TestUpdateJobStatus:
    """Tests de mise à jour de statut."""

    def test_update_status(self, temp_state_file, sample_job):
        """Test mise à jour du statut."""
        import importlib
        import state
        importlib.reload(state)

        state.add_new_job(sample_job)
        state.update_job_status(sample_job["id"], "RUNNING", progress=50)

        job = state.get_job(sample_job["id"])

        assert job["status"] == "RUNNING"
        assert job["progress"] == 50

    def test_update_with_error(self, temp_state_file, sample_job):
        """Test mise à jour avec message d'erreur."""
        import importlib
        import state
        importlib.reload(state)

        state.add_new_job(sample_job)
        state.update_job_status(
            sample_job["id"],
            "FAILED",
            error_message="Test error message"
        )

        job = state.get_job(sample_job["id"])

        assert job["status"] == "FAILED"
        assert job["error_message"] == "Test error message"


class TestGetFullState:
    """Tests de récupération de l'état complet."""

    def test_get_full_state_structure(self, temp_state_file):
        """Test que l'état a la bonne structure."""
        import importlib
        import state
        importlib.reload(state)

        result = state.get_full_state()

        assert "jobs" in result
        assert "drives" in result
        assert "heartbeats" in result
        assert isinstance(result["jobs"], list)

    def test_get_full_state_with_jobs(self, temp_state_file, sample_job):
        """Test état avec jobs."""
        import importlib
        import state
        importlib.reload(state)

        state.add_new_job(sample_job)

        result = state.get_full_state()

        assert len(result["jobs"]) >= 1


class TestArchiveJob:
    """Tests d'archivage de jobs."""

    def test_archive_job(self, temp_state_file, sample_job):
        """Test archivage d'un job."""
        import importlib
        import state
        importlib.reload(state)

        state.add_new_job(sample_job)
        result = state.archive_specific_job(sample_job["id"])

        assert result == True

        job = state.get_job(sample_job["id"])
        assert job["archived"] == True

    def test_archive_nonexistent_job(self, temp_state_file):
        """Test archivage d'un job inexistant."""
        import importlib
        import state
        importlib.reload(state)

        result = state.archive_specific_job("job_not_found")

        assert result == False


class TestBlockDeviceJobs:
    """Tests du blocage des jobs d'un device."""

    def test_block_device_jobs(self, temp_state_file):
        """Test blocage des jobs actifs d'un device."""
        import importlib
        import state
        importlib.reload(state)

        # Créer des jobs pour le même device
        job1 = {
            "id": "job_block_test_1",
            "device_id": "fp_to_block",
            "status": "RUNNING",
            "project_name": "TEST"
        }
        job2 = {
            "id": "job_block_test_2",
            "device_id": "fp_to_block",
            "status": "PAUSED",
            "project_name": "TEST"
        }
        job3 = {
            "id": "job_block_test_3",
            "device_id": "fp_other",
            "status": "RUNNING",
            "project_name": "TEST"
        }

        state.add_new_job(job1)
        state.add_new_job(job2)
        state.add_new_job(job3)

        # Bloquer le device
        count = state.block_device_jobs(device_id="fp_to_block")

        assert count == 2  # job1 et job2

        # Vérifier les statuts
        j1 = state.get_job("job_block_test_1")
        j2 = state.get_job("job_block_test_2")
        j3 = state.get_job("job_block_test_3")

        assert j1["status"] == "BLOCKED"
        assert j2["status"] == "BLOCKED"
        assert j3["status"] == "RUNNING"  # Non affecté


class TestHeartbeats:
    """Tests des heartbeats agents."""

    def test_update_agent_heartbeat(self, temp_state_file):
        """Test mise à jour du heartbeat."""
        import importlib
        import state
        importlib.reload(state)

        state.update_agent_drives("test_agent_1", [
            {"name": "TestDisk", "mountpoint": "/Volumes/TestDisk"}
        ])

        full_state = state.get_full_state()

        assert "test_agent_1" in full_state["heartbeats"]
        assert "test_agent_1" in full_state["drives"]
