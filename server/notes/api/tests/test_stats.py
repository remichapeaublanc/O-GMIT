"""
Tests des statistiques et des tâches B1
"""

import pytest


class TestStatistics:
    """Tests des statistiques globales"""

    def test_stats_returns_counters(self, client, admin_headers):
        """Stats retourne les compteurs de notes."""
        response = client.get("/api/stats", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()

        required_fields = [
            "total_notes",
            "active_notes",
            "archived_notes",
            "matched_notes",
            "unmatched_notes",
            "operators_count",
            "days_count",
            "avg_rating"
        ]
        for field in required_fields:
            assert field in data

    def test_stats_by_operator(self, client, admin_headers, sample_sync_request, sample_note_minimal):
        """Stats retourne le décompte par opérateur."""
        # Créer des notes pour différents opérateurs
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)

        sync_request_2 = {
            "device_id": "test-device",
            "operator": "SANDRO",
            "notes": [sample_note_minimal]
        }
        client.post("/api/sync", json=sync_request_2, headers=admin_headers)

        response = client.get("/api/stats", headers=admin_headers)
        data = response.json()

        assert "by_operator" in data
        assert isinstance(data["by_operator"], list)
        assert data["operators_count"] >= 2

    def test_stats_by_day(self, client, admin_headers, sample_sync_request):
        """Stats retourne le décompte par jour."""
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)

        response = client.get("/api/stats", headers=admin_headers)
        data = response.json()

        assert "by_day" in data
        assert isinstance(data["by_day"], list)

    def test_stats_counters_update_after_sync(self, client, admin_headers, sample_sync_request):
        """Les compteurs stats sont mis à jour après sync."""
        # Stats avant
        response = client.get("/api/stats", headers=admin_headers)
        total_before = response.json()["total_notes"]

        # Sync
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)

        # Stats après
        response = client.get("/api/stats", headers=admin_headers)
        total_after = response.json()["total_notes"]

        assert total_after == total_before + 1


class TestTasksEndpoints:
    """Tests des endpoints tâches B1"""

    def test_list_tasks(self, client, admin_headers, mock_b1_tasks):
        """Liste les tâches B1."""
        response = client.get("/api/tasks", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "tasks" in data
        assert "count" in data

    def test_filter_tasks_by_operator(self, client, admin_headers, mock_b1_tasks):
        """Filtre les tâches par opérateur."""
        response = client.get("/api/tasks?operator=REMI", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        for task in data["tasks"]:
            assert task.get("cadreur", "").upper() == "REMI"

    def test_filter_tasks_by_day(self, client, admin_headers, mock_b1_tasks):
        """Filtre les tâches par jour."""
        response = client.get("/api/tasks?day=2025-01-02", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        for task in data["tasks"]:
            assert task.get("shoot_date") == "2025-01-02"

    def test_filter_tasks_by_status(self, client, admin_headers, mock_b1_tasks):
        """Filtre les tâches par statut."""
        response = client.get("/api/tasks?status=completed", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        for task in data["tasks"]:
            assert task.get("status") == "completed"

    def test_get_task_by_id(self, client, admin_headers, mock_b1_tasks):
        """Récupère une tâche par son ID."""
        response = client.get("/api/tasks/task-001", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == "task-001"

    def test_get_task_not_found(self, client, admin_headers, mock_b1_tasks):
        """Retourne 404 pour une tâche inexistante."""
        response = client.get("/api/tasks/nonexistent-task", headers=admin_headers)
        assert response.status_code == 404

    def test_task_includes_notes_count(self, client, admin_headers, mock_b1_tasks, sample_sync_request):
        """Les tâches incluent le nombre de notes liées."""
        # Créer une note et la lier
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        note_id = sample_sync_request["notes"][0]["id"]
        link_request = {"task_id": "task-001", "link_type": "TASK"}
        client.post(f"/api/notes/{note_id}/link", json=link_request, headers=admin_headers)

        # Vérifier le count
        response = client.get("/api/tasks", headers=admin_headers)
        tasks = response.json()["tasks"]
        task_001 = next((t for t in tasks if t["id"] == "task-001"), None)
        if task_001:
            assert task_001["notes_count"] >= 1

    def test_task_detail_includes_linked_notes(self, client, admin_headers, mock_b1_tasks, sample_sync_request):
        """Le détail d'une tâche inclut les notes liées."""
        # Créer une note et la lier
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        note_id = sample_sync_request["notes"][0]["id"]
        link_request = {"task_id": "task-001", "link_type": "TASK"}
        client.post(f"/api/notes/{note_id}/link", json=link_request, headers=admin_headers)

        # Vérifier les notes dans le détail
        response = client.get("/api/tasks/task-001", headers=admin_headers)
        data = response.json()
        assert "linked_notes" in data
        assert len(data["linked_notes"]) >= 1
