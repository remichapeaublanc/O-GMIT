"""
Tests des endpoints publics : health, info, config
"""

import pytest


class TestHealthEndpoint:
    """Tests pour GET /health"""

    def test_health_returns_ok(self, client):
        """Le health check retourne status ok."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["service"] == "notes-b3"

    def test_health_contains_version(self, client):
        """Le health check contient la version."""
        response = client.get("/health")
        data = response.json()
        assert "version" in data
        assert data["version"] == "1.0.0"

    def test_health_contains_counts(self, client):
        """Le health check contient les compteurs de notes."""
        response = client.get("/health")
        data = response.json()
        assert "notes_count" in data
        assert "active_notes" in data
        assert isinstance(data["notes_count"], int)

    def test_health_contains_database_status(self, client):
        """Le health check contient le statut de la DB."""
        response = client.get("/health")
        data = response.json()
        assert "database" in data
        assert data["database"] == "ok"


class TestInfoEndpoint:
    """Tests pour GET /api/info"""

    def test_info_returns_service_name(self, client):
        """L'endpoint info retourne le nom du service."""
        response = client.get("/api/info")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Notes B3"

    def test_info_contains_features(self, client):
        """L'endpoint info liste les fonctionnalités."""
        response = client.get("/api/info")
        data = response.json()
        assert "features" in data
        assert isinstance(data["features"], list)
        assert len(data["features"]) > 0

    def test_info_contains_tags_config(self, client):
        """L'endpoint info contient les tags prédéfinis."""
        response = client.get("/api/info")
        data = response.json()
        assert "location_tags" in data
        assert "time_of_day" in data
        assert "désert" in data["location_tags"]
        assert "matin" in data["time_of_day"]


class TestConfigEndpoint:
    """Tests pour GET /api/config"""

    def test_config_returns_operators_list(self, client):
        """L'endpoint config retourne la liste des opérateurs."""
        response = client.get("/api/config")
        assert response.status_code == 200
        data = response.json()
        assert "operators" in data
        assert isinstance(data["operators"], list)

    def test_config_returns_cameras_list(self, client):
        """L'endpoint config retourne la liste des caméras."""
        response = client.get("/api/config")
        data = response.json()
        assert "cameras" in data
        assert isinstance(data["cameras"], list)

    def test_config_returns_location_tags(self, client):
        """L'endpoint config retourne les tags de lieu."""
        response = client.get("/api/config")
        data = response.json()
        assert "location_tags" in data
        expected_tags = ["désert", "mer", "route", "montagne", "ville"]
        for tag in expected_tags:
            assert tag in data["location_tags"]

    def test_config_returns_time_of_day(self, client):
        """L'endpoint config retourne les moments de la journée."""
        response = client.get("/api/config")
        data = response.json()
        assert "time_of_day" in data
        expected_times = ["matin", "midi", "soir", "coucher-soleil"]
        for time in expected_times:
            assert time in data["time_of_day"]
