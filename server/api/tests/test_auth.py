"""
Tests unitaires pour le module auth.py
O-GMIT v10.14.2
"""
import pytest
import os
import sys

# Configuration pour les tests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))


class TestTokenValidation:
    """Tests de validation des tokens."""

    def test_get_token_info_valid(self, mock_tokens_yaml):
        """Test qu'un token valide retourne les bonnes infos."""
        # Recharger le module avec le fichier de test
        os.environ["TOKENS_FILE"] = mock_tokens_yaml

        # Import après configuration
        import importlib
        import auth
        importlib.reload(auth)

        result = auth.get_token_info("test_admin_token")

        assert result is not None
        assert result["name"] == "Test Admin"
        assert result["role"] == "admin"

    def test_get_token_info_invalid(self, mock_tokens_yaml):
        """Test qu'un token invalide retourne None."""
        os.environ["TOKENS_FILE"] = mock_tokens_yaml

        import importlib
        import auth
        importlib.reload(auth)

        result = auth.get_token_info("invalid_token_xyz")

        assert result is None

    def test_get_token_info_inactive(self, mock_tokens_yaml):
        """Test qu'un token inactif retourne None."""
        os.environ["TOKENS_FILE"] = mock_tokens_yaml

        import importlib
        import auth
        importlib.reload(auth)

        result = auth.get_token_info("test_inactive_token")

        assert result is None


class TestPermissions:
    """Tests des permissions par rôle."""

    def test_admin_has_block_permission(self, mock_tokens_yaml):
        """Test que l'admin peut bloquer des devices."""
        os.environ["TOKENS_FILE"] = mock_tokens_yaml

        import importlib
        import auth
        importlib.reload(auth)

        token_info = auth.get_token_info("test_admin_token")
        assert token_info is not None

        permissions = auth.get_role_permissions(token_info["role"])
        assert permissions.get("can_block_devices") == True

    def test_team_cannot_block(self, mock_tokens_yaml):
        """Test que team ne peut pas bloquer des devices."""
        os.environ["TOKENS_FILE"] = mock_tokens_yaml

        import importlib
        import auth
        importlib.reload(auth)

        token_info = auth.get_token_info("test_team_token")
        assert token_info is not None

        permissions = auth.get_role_permissions(token_info["role"])
        assert permissions.get("can_block_devices") == False


class TestCheckPermission:
    """Tests de la fonction check_permission."""

    def test_check_permission_granted(self, mock_tokens_yaml):
        """Test permission accordée."""
        os.environ["TOKENS_FILE"] = mock_tokens_yaml

        import importlib
        import auth
        importlib.reload(auth)

        token_info = auth.get_token_info("test_admin_token")
        result = auth.check_permission(token_info, "can_upload")

        assert result == True

    def test_check_permission_denied(self, mock_tokens_yaml):
        """Test permission refusée."""
        os.environ["TOKENS_FILE"] = mock_tokens_yaml

        import importlib
        import auth
        importlib.reload(auth)

        token_info = auth.get_token_info("test_team_token")
        result = auth.check_permission(token_info, "can_block_devices")

        assert result == False

    def test_check_permission_unknown(self, mock_tokens_yaml):
        """Test permission inconnue retourne False."""
        os.environ["TOKENS_FILE"] = mock_tokens_yaml

        import importlib
        import auth
        importlib.reload(auth)

        token_info = auth.get_token_info("test_admin_token")
        result = auth.check_permission(token_info, "can_fly_to_moon")

        assert result == False
