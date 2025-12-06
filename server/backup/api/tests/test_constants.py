"""
Tests unitaires pour le module constants.py
O-GMIT v10.14.2
"""
import pytest
import os
import sys
import tempfile
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))


@pytest.fixture
def temp_constants_file():
    """Crée un fichier constants.yaml temporaire."""
    with tempfile.TemporaryDirectory() as tmpdir:
        constants_file = os.path.join(tmpdir, "constants.yaml")

        constants_content = {
            "upload": {
                "chunk_size_bytes": 1000000,
                "timeout_hours": 12,
                "max_size_gb": 100,
                "max_concurrent": 5
            },
            "hash": {
                "sample_size_bytes": 500000,
                "threshold_bytes": 25000000
            },
            "state": {
                "wal_compaction_interval": 120,
                "progress_update_threshold": 10
            },
            "polling": {
                "pwa_interval": 2.0,
                "dashboard_interval": 3.0
            }
        }

        with open(constants_file, 'w') as f:
            yaml.dump(constants_content, f)

        # Configurer l'environnement
        os.environ["CONFIG_FILE_PATH"] = tmpdir

        yield constants_file, constants_content


class TestLoadConstants:
    """Tests du chargement des constantes."""

    def test_get_constant_existing(self, temp_constants_file):
        """Test récupération d'une constante existante."""
        constants_file, expected = temp_constants_file

        import importlib
        import constants
        constants._constants_cache = None  # Reset cache
        importlib.reload(constants)

        result = constants.get_constant("upload", "chunk_size_bytes")

        assert result == expected["upload"]["chunk_size_bytes"]

    def test_get_constant_default(self, temp_constants_file):
        """Test valeur par défaut si constante absente."""
        constants_file, _ = temp_constants_file

        import importlib
        import constants
        constants._constants_cache = None
        importlib.reload(constants)

        result = constants.get_constant("nonexistent", "key", default=42)

        assert result == 42

    def test_get_constant_nested(self, temp_constants_file):
        """Test récupération constante imbriquée."""
        constants_file, expected = temp_constants_file

        import importlib
        import constants
        constants._constants_cache = None
        importlib.reload(constants)

        result = constants.get_constant("hash", "threshold_bytes")

        assert result == expected["hash"]["threshold_bytes"]


class TestExposedConstants:
    """Tests des constantes exposées."""

    def test_chunk_size_default_loaded(self, temp_constants_file):
        """Test que CHUNK_SIZE_DEFAULT est chargé."""
        constants_file, expected = temp_constants_file

        import importlib
        import constants
        constants._constants_cache = None
        importlib.reload(constants)

        assert constants.CHUNK_SIZE_DEFAULT == expected["upload"]["chunk_size_bytes"]

    def test_quick_hash_sample_size_loaded(self, temp_constants_file):
        """Test que QUICK_HASH_SAMPLE_SIZE est chargé."""
        constants_file, expected = temp_constants_file

        import importlib
        import constants
        constants._constants_cache = None
        importlib.reload(constants)

        assert constants.QUICK_HASH_SAMPLE_SIZE == expected["hash"]["sample_size_bytes"]


class TestReloadConstants:
    """Tests du rechargement des constantes."""

    def test_reload_updates_values(self, temp_constants_file):
        """Test que reload met à jour les valeurs."""
        constants_file, _ = temp_constants_file

        import importlib
        import constants
        constants._constants_cache = None
        importlib.reload(constants)

        # Valeur initiale
        initial = constants.get_constant("upload", "timeout_hours")

        # Modifier le fichier
        with open(constants_file, 'r') as f:
            data = yaml.safe_load(f)
        data["upload"]["timeout_hours"] = 999
        with open(constants_file, 'w') as f:
            yaml.dump(data, f)

        # Recharger
        constants.reload_constants()

        # Nouvelle valeur
        new_value = constants.get_constant("upload", "timeout_hours")

        assert new_value == 999
        assert new_value != initial


class TestMissingFile:
    """Tests avec fichier manquant."""

    def test_missing_file_uses_defaults(self):
        """Test que les valeurs par défaut sont utilisées si fichier absent."""
        # Configurer un chemin inexistant
        os.environ["CONFIG_FILE_PATH"] = "/nonexistent/path"

        import importlib
        import constants
        constants._constants_cache = None
        importlib.reload(constants)

        # Doit retourner la valeur par défaut
        result = constants.get_constant("upload", "chunk_size_bytes", default=60*1024*1024)

        assert result == 60*1024*1024
