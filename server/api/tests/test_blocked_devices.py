"""
Tests unitaires pour le module blocked_devices.py
O-GMIT v10.14.2
"""
import pytest
import os
import sys
import json
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))


@pytest.fixture
def temp_blocked_file():
    """Crée un fichier blocked_devices.json temporaire."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump({"blocked": [], "history": []}, f)
        temp_path = f.name

    # Configurer l'environnement
    os.environ["BLOCKED_DEVICES_FILE"] = temp_path

    yield temp_path

    # Nettoyer
    if os.path.exists(temp_path):
        os.unlink(temp_path)


class TestBlockDevice:
    """Tests du blocage de devices."""

    def test_block_device_new(self, temp_blocked_file):
        """Test blocage d'un nouveau device."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        result = blocked_devices.block_device(
            device_id="fp_test123",
            local_ip="192.168.1.100",
            blocked_by="admin_test",
            token_name="Test User"
        )

        assert result["device_id"] == "fp_test123"
        assert result["blocked_by"] == "admin_test"

    def test_block_device_already_blocked(self, temp_blocked_file):
        """Test blocage d'un device déjà bloqué."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        # Premier blocage
        blocked_devices.block_device(device_id="fp_test456", blocked_by="admin")

        # Deuxième blocage du même device
        result = blocked_devices.block_device(device_id="fp_test456", blocked_by="admin")

        # Doit retourner l'entrée existante sans créer de doublon
        assert result["device_id"] == "fp_test456"

        # Vérifier qu'il n'y a qu'une seule entrée
        all_blocked = blocked_devices.get_all_blocked()
        count = len([d for d in all_blocked if d["device_id"] == "fp_test456"])
        assert count == 1

    def test_block_device_ignores_unknown_ip(self, temp_blocked_file):
        """Test que 'unknown' comme IP n'est pas stocké."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        result = blocked_devices.block_device(
            device_id="fp_test789",
            local_ip="unknown",
            blocked_by="admin"
        )

        assert result["local_ip"] is None


class TestIsDeviceBlocked:
    """Tests de vérification de blocage."""

    def test_is_blocked_by_fingerprint(self, temp_blocked_file):
        """Test détection blocage par fingerprint."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        # Bloquer un device
        blocked_devices.block_device(device_id="fp_blocked", blocked_by="admin")

        # Vérifier
        is_blocked, info = blocked_devices.is_device_blocked(device_id="fp_blocked")

        assert is_blocked == True
        assert info["device_id"] == "fp_blocked"

    def test_is_not_blocked(self, temp_blocked_file):
        """Test device non bloqué."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        is_blocked, info = blocked_devices.is_device_blocked(device_id="fp_not_blocked")

        assert is_blocked == False
        assert info is None

    def test_is_blocked_empty_params(self, temp_blocked_file):
        """Test avec paramètres vides."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        is_blocked, info = blocked_devices.is_device_blocked()

        assert is_blocked == False
        assert info is None


class TestUnblockDevice:
    """Tests du déblocage de devices."""

    def test_unblock_device_success(self, temp_blocked_file):
        """Test déblocage réussi."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        # Bloquer puis débloquer
        blocked_devices.block_device(device_id="fp_to_unblock", blocked_by="admin")
        result = blocked_devices.unblock_device(device_id="fp_to_unblock", unblocked_by="admin")

        assert result == True

        # Vérifier qu'il n'est plus bloqué
        is_blocked, _ = blocked_devices.is_device_blocked(device_id="fp_to_unblock")
        assert is_blocked == False

    def test_unblock_device_not_found(self, temp_blocked_file):
        """Test déblocage d'un device non bloqué."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        result = blocked_devices.unblock_device(device_id="fp_not_exists")

        assert result == False


class TestHistory:
    """Tests de l'historique des blocages."""

    def test_history_records_block(self, temp_blocked_file):
        """Test que l'historique enregistre les blocages."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        blocked_devices.block_device(device_id="fp_history_test", blocked_by="admin")

        history = blocked_devices.get_block_history()

        assert len(history) >= 1
        assert history[0]["action"] == "BLOCK"
        assert history[0]["device_id"] == "fp_history_test"

    def test_history_records_unblock(self, temp_blocked_file):
        """Test que l'historique enregistre les déblocages."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        blocked_devices.block_device(device_id="fp_history_test2", blocked_by="admin")
        blocked_devices.unblock_device(device_id="fp_history_test2", unblocked_by="admin")

        history = blocked_devices.get_block_history()

        # Le plus récent (UNBLOCK) devrait être en premier
        assert history[0]["action"] == "UNBLOCK"
        assert history[0]["device_id"] == "fp_history_test2"


class TestClearAllBlocks:
    """Tests du reset complet."""

    def test_clear_all_blocks(self, temp_blocked_file):
        """Test suppression de tous les blocages."""
        import importlib
        import blocked_devices
        importlib.reload(blocked_devices)

        # Bloquer plusieurs devices
        blocked_devices.block_device(device_id="fp_clear1", blocked_by="admin")
        blocked_devices.block_device(device_id="fp_clear2", blocked_by="admin")
        blocked_devices.block_device(device_id="fp_clear3", blocked_by="admin")

        # Tout supprimer
        count = blocked_devices.clear_all_blocks()

        assert count == 3

        # Vérifier qu'il n'y a plus de blocages
        all_blocked = blocked_devices.get_all_blocked()
        assert len(all_blocked) == 0
