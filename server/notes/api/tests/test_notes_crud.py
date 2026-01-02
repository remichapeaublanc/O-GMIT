"""
Tests CRUD des notes
"""

import pytest


class TestCreateNote:
    """Tests pour la création de notes via sync"""

    def test_sync_creates_note(self, client, admin_headers, sample_sync_request):
        """La sync crée une nouvelle note."""
        response = client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["synced_count"] == 1
        assert sample_sync_request["notes"][0]["id"] in data["synced_ids"]

    def test_sync_creates_minimal_note(self, client, admin_headers, sample_note_minimal):
        """La sync crée une note avec les champs minimaux."""
        sync_request = {
            "device_id": "test-device",
            "operator": "SANDRO",
            "notes": [sample_note_minimal]
        }
        response = client.post("/api/sync", json=sync_request, headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["synced_count"] == 1


class TestReadNotes:
    """Tests pour la lecture des notes"""

    def test_list_notes_empty(self, client, admin_headers):
        """Liste des notes vide au départ."""
        response = client.get("/api/notes", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "notes" in data
        assert isinstance(data["notes"], list)

    def test_list_notes_after_sync(self, client, admin_headers, sample_sync_request):
        """Liste des notes contient la note synchronisée."""
        # Créer une note
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)

        # Lister les notes
        response = client.get("/api/notes", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["count"] >= 1

        # Vérifier que la note est présente
        note_ids = [n["id"] for n in data["notes"]]
        assert sample_sync_request["notes"][0]["id"] in note_ids

    def test_get_note_by_id(self, client, admin_headers, sample_sync_request):
        """Récupère une note par son ID."""
        note_id = sample_sync_request["notes"][0]["id"]
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)

        response = client.get(f"/api/notes/{note_id}", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == note_id
        assert data["operator"] == "REMI"

    def test_get_note_not_found(self, client, admin_headers):
        """Retourne 404 pour une note inexistante."""
        response = client.get("/api/notes/nonexistent-id", headers=admin_headers)
        assert response.status_code == 404

    def test_filter_notes_by_operator(self, client, admin_headers, sample_sync_request, sample_note_minimal):
        """Filtre les notes par opérateur."""
        # Créer deux notes avec des opérateurs différents
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        sync_request_2 = {
            "device_id": "test-device",
            "operator": "SANDRO",
            "notes": [sample_note_minimal]
        }
        client.post("/api/sync", json=sync_request_2, headers=admin_headers)

        # Filtrer par REMI
        response = client.get("/api/notes?operator=REMI", headers=admin_headers)
        data = response.json()
        assert all(n["operator"] == "REMI" for n in data["notes"])

    def test_filter_notes_by_day(self, client, admin_headers, sample_sync_request):
        """Filtre les notes par jour."""
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)

        response = client.get("/api/notes?day=2025-01-02", headers=admin_headers)
        data = response.json()
        assert all(n["day"] == "2025-01-02" for n in data["notes"])

    def test_get_unmatched_notes(self, client, admin_headers, sample_sync_request):
        """Récupère les notes non rattachées."""
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)

        response = client.get("/api/notes/unmatched", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "notes" in data
        assert "count" in data


class TestUpdateNote:
    """Tests pour la mise à jour des notes"""

    def test_update_note_content(self, client, admin_headers, sample_sync_request, sample_note):
        """Met à jour le contenu d'une note."""
        note_id = sample_note["id"]
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)

        updated_note = sample_note.copy()
        updated_note["content"] = "Contenu modifié"

        response = client.put(f"/api/notes/{note_id}", json=updated_note, headers=admin_headers)
        assert response.status_code == 200
        assert response.json()["success"] is True

        # Vérifier la modification
        response = client.get(f"/api/notes/{note_id}", headers=admin_headers)
        assert response.json()["content"] == "Contenu modifié"

    def test_update_note_rating(self, client, admin_headers, sample_sync_request, sample_note):
        """Met à jour la notation d'une note."""
        note_id = sample_note["id"]
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)

        updated_note = sample_note.copy()
        updated_note["rating"] = 5

        response = client.put(f"/api/notes/{note_id}", json=updated_note, headers=admin_headers)
        assert response.status_code == 200

        response = client.get(f"/api/notes/{note_id}", headers=admin_headers)
        assert response.json()["rating"] == 5

    def test_update_note_not_found(self, client, admin_headers, sample_note):
        """Retourne 404 pour une note inexistante."""
        response = client.put("/api/notes/nonexistent-id", json=sample_note, headers=admin_headers)
        assert response.status_code == 404


class TestDeleteNote:
    """Tests pour la suppression des notes"""

    def test_delete_note_requires_admin(self, client, team_headers, sample_sync_request):
        """La suppression nécessite le rôle admin."""
        note_id = sample_sync_request["notes"][0]["id"]
        client.post("/api/sync", json=sample_sync_request, headers=team_headers)

        response = client.delete(f"/api/notes/{note_id}", headers=team_headers)
        assert response.status_code == 403

    def test_delete_note_as_admin(self, client, admin_headers, sample_sync_request):
        """Un admin peut supprimer une note."""
        note_id = sample_sync_request["notes"][0]["id"]
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)

        response = client.delete(f"/api/notes/{note_id}", headers=admin_headers)
        assert response.status_code == 200
        assert response.json()["success"] is True

        # La note ne doit plus être visible
        response = client.get(f"/api/notes/{note_id}", headers=admin_headers)
        assert response.status_code == 404

    def test_delete_note_not_found(self, client, admin_headers):
        """Retourne 404 pour une note inexistante."""
        response = client.delete("/api/notes/nonexistent-id", headers=admin_headers)
        assert response.status_code == 404
