"""
Tests d'authentification
"""

import pytest


class TestTokenValidation:
    """Tests pour la validation des tokens"""

    def test_validate_token_with_admin(self, client, admin_headers):
        """Un token admin valide retourne les infos du token."""
        response = client.get("/api/auth/validate", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["role"] == "admin"

    def test_validate_token_with_team(self, client, team_headers):
        """Un token team valide retourne les infos du token."""
        response = client.get("/api/auth/validate", headers=team_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["role"] == "team"

    def test_validate_token_with_operator(self, client, operator_headers):
        """Un token operator valide retourne les infos du token."""
        response = client.get("/api/auth/validate", headers=operator_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["role"] == "operator"

    def test_missing_token_returns_401(self, client):
        """Une requête sans token retourne 401."""
        response = client.get("/api/auth/validate")
        assert response.status_code == 401
        assert "manquant" in response.json()["detail"].lower()

    def test_invalid_token_returns_401(self, client, invalid_headers):
        """Un token invalide retourne 401."""
        response = client.get("/api/auth/validate", headers=invalid_headers)
        assert response.status_code == 401
        assert "invalide" in response.json()["detail"].lower()


class TestProtectedEndpoints:
    """Tests que les endpoints protégés nécessitent un token"""

    def test_notes_list_requires_token(self, client):
        """GET /api/notes nécessite un token."""
        response = client.get("/api/notes")
        assert response.status_code == 401

    def test_notes_list_works_with_token(self, client, team_headers):
        """GET /api/notes fonctionne avec un token valide."""
        response = client.get("/api/notes", headers=team_headers)
        assert response.status_code == 200

    def test_sync_requires_token(self, client, sample_sync_request):
        """POST /api/sync nécessite un token."""
        response = client.post("/api/sync", json=sample_sync_request)
        assert response.status_code == 401

    def test_stats_requires_token(self, client):
        """GET /api/stats nécessite un token."""
        response = client.get("/api/stats")
        assert response.status_code == 401
