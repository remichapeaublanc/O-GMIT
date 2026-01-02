"""
Tests de matching et linking des notes
"""

import pytest


class TestManualLinking:
    """Tests de liaison manuelle des notes"""

    def test_link_note_to_task(self, client, admin_headers, sample_sync_request):
        """Lie une note à une tâche manuellement."""
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        note_id = sample_sync_request["notes"][0]["id"]

        link_request = {
            "task_id": "task-001",
            "link_type": "TASK"
        }
        response = client.post(f"/api/notes/{note_id}/link", json=link_request, headers=admin_headers)
        assert response.status_code == 200
        assert response.json()["success"] is True

        # Vérifier le lien
        response = client.get(f"/api/notes/{note_id}", headers=admin_headers)
        data = response.json()
        assert "task-001" in data["linked_tasks"]
        assert data["match_level"] == "TASK"
        assert data["match_confidence"] == "MANUAL"

    def test_link_note_to_file(self, client, admin_headers, sample_sync_request):
        """Lie une note à un fichier manuellement."""
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        note_id = sample_sync_request["notes"][0]["id"]

        link_request = {
            "file_path": "/rushes/A7S3_20250102/clip001.mp4",
            "link_type": "FILE"
        }
        response = client.post(f"/api/notes/{note_id}/link", json=link_request, headers=admin_headers)
        assert response.status_code == 200
        assert response.json()["success"] is True

        # Vérifier le lien
        response = client.get(f"/api/notes/{note_id}", headers=admin_headers)
        data = response.json()
        assert "/rushes/A7S3_20250102/clip001.mp4" in data["linked_files"]
        assert data["match_level"] == "FILE"

    def test_link_note_requires_task_or_file(self, client, admin_headers, sample_sync_request):
        """Le link nécessite task_id ou file_path."""
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        note_id = sample_sync_request["notes"][0]["id"]

        link_request = {"link_type": "TASK"}
        response = client.post(f"/api/notes/{note_id}/link", json=link_request, headers=admin_headers)
        assert response.status_code == 400

    def test_link_note_not_found(self, client, admin_headers):
        """Link sur note inexistante retourne 404."""
        link_request = {"task_id": "task-001", "link_type": "TASK"}
        response = client.post("/api/notes/nonexistent/link", json=link_request, headers=admin_headers)
        assert response.status_code == 404


class TestUnlinking:
    """Tests de suppression des liens"""

    def test_unlink_removes_all_links(self, client, admin_headers, sample_sync_request):
        """Unlink supprime tous les liens d'une note."""
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        note_id = sample_sync_request["notes"][0]["id"]

        # Créer un lien
        link_request = {"task_id": "task-001", "link_type": "TASK"}
        client.post(f"/api/notes/{note_id}/link", json=link_request, headers=admin_headers)

        # Supprimer les liens
        response = client.delete(f"/api/notes/{note_id}/links", headers=admin_headers)
        assert response.status_code == 200
        assert response.json()["success"] is True

        # Vérifier
        response = client.get(f"/api/notes/{note_id}", headers=admin_headers)
        data = response.json()
        assert len(data["linked_tasks"]) == 0
        assert data["match_level"] is None


class TestFilterByMatched:
    """Tests de filtrage par statut de matching"""

    def test_filter_matched_notes(self, client, admin_headers, sample_sync_request):
        """Filtre les notes matchées."""
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        note_id = sample_sync_request["notes"][0]["id"]

        # Lier la note
        link_request = {"task_id": "task-001", "link_type": "TASK"}
        client.post(f"/api/notes/{note_id}/link", json=link_request, headers=admin_headers)

        # Filtrer matched=true
        response = client.get("/api/notes?matched=true", headers=admin_headers)
        note_ids = [n["id"] for n in response.json()["notes"]]
        assert note_id in note_ids

    def test_filter_unmatched_notes(self, client, admin_headers, sample_sync_request):
        """Filtre les notes non matchées."""
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        note_id = sample_sync_request["notes"][0]["id"]

        # Sans liaison, la note doit être dans unmatched
        response = client.get("/api/notes?matched=false", headers=admin_headers)
        note_ids = [n["id"] for n in response.json()["notes"]]
        assert note_id in note_ids
