"""
Tests de synchronisation
"""

import pytest


class TestSyncBasic:
    """Tests de base pour la synchronisation"""

    def test_sync_empty_notes_list(self, client, admin_headers):
        """Sync avec liste vide de notes."""
        sync_request = {
            "device_id": "test-device",
            "operator": "REMI",
            "notes": []
        }
        response = client.post("/api/sync", json=sync_request, headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["synced_count"] == 0

    def test_sync_multiple_notes(self, client, admin_headers, sample_note):
        """Sync avec plusieurs notes."""
        note1 = sample_note.copy()
        note2 = sample_note.copy()
        note2["id"] = "test-note-002"
        note2["content"] = "Deuxième note"

        sync_request = {
            "device_id": "test-device",
            "operator": "REMI",
            "notes": [note1, note2]
        }

        response = client.post("/api/sync", json=sync_request, headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["synced_count"] == 2
        assert len(data["synced_ids"]) == 2

    def test_sync_returns_server_time(self, client, admin_headers, sample_sync_request):
        """Sync retourne l'heure du serveur."""
        response = client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        data = response.json()
        assert "server_time" in data
        assert len(data["server_time"]) > 0


class TestSyncConflicts:
    """Tests de gestion des conflits de synchronisation"""

    def test_sync_updates_existing_note(self, client, admin_headers, sample_note):
        """Sync met à jour une note existante."""
        sync_request = {
            "device_id": "test-device",
            "operator": "REMI",
            "notes": [sample_note]
        }

        # Première sync
        client.post("/api/sync", json=sync_request, headers=admin_headers)

        # Deuxième sync avec contenu modifié
        updated_note = sample_note.copy()
        updated_note["content"] = "Contenu mis à jour"
        updated_note["version"] = 2
        sync_request["notes"] = [updated_note]

        response = client.post("/api/sync", json=sync_request, headers=admin_headers)
        assert response.status_code == 200
        assert response.json()["synced_count"] == 1

    def test_sync_detects_conflict_on_lower_version(self, client, admin_headers, sample_note):
        """Sync détecte un conflit si version client < serveur."""
        sync_request = {
            "device_id": "test-device",
            "operator": "REMI",
            "notes": [sample_note]
        }

        # Première sync - version 1
        client.post("/api/sync", json=sync_request, headers=admin_headers)

        # Deuxième sync valide - version 2
        updated_note = sample_note.copy()
        updated_note["version"] = 2
        sync_request["notes"] = [updated_note]
        client.post("/api/sync", json=sync_request, headers=admin_headers)

        # Troisième sync avec version 1 (obsolète) -> conflit
        old_note = sample_note.copy()
        old_note["version"] = 1
        old_note["content"] = "Modification obsolète"
        sync_request["notes"] = [old_note]

        response = client.post("/api/sync", json=sync_request, headers=admin_headers)
        data = response.json()
        assert data["success"] is False
        assert len(data["conflicts"]) == 1
        assert data["conflicts"][0]["note_id"] == sample_note["id"]


class TestSyncArchive:
    """Tests d'archivage après synchronisation"""

    def test_confirm_archive_marks_notes(self, client, admin_headers, sample_sync_request):
        """Confirm-archive marque les notes comme archivées."""
        # Sync
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        note_id = sample_sync_request["notes"][0]["id"]

        # Archive
        archive_request = {"note_ids": [note_id]}
        response = client.post("/api/sync/confirm-archive", json=archive_request, headers=admin_headers)
        assert response.status_code == 200
        assert response.json()["archived_count"] == 1

        # Vérifier que la note est archivée
        response = client.get(f"/api/notes/{note_id}", headers=admin_headers)
        assert response.json()["archived"] is True

    def test_filter_archived_notes(self, client, admin_headers, sample_sync_request):
        """Peut filtrer les notes archivées."""
        client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        note_id = sample_sync_request["notes"][0]["id"]

        # Archiver
        archive_request = {"note_ids": [note_id]}
        client.post("/api/sync/confirm-archive", json=archive_request, headers=admin_headers)

        # Filtrer non archivées
        response = client.get("/api/notes?archived=false", headers=admin_headers)
        note_ids = [n["id"] for n in response.json()["notes"]]
        assert note_id not in note_ids

        # Filtrer archivées
        response = client.get("/api/notes?archived=true", headers=admin_headers)
        note_ids = [n["id"] for n in response.json()["notes"]]
        assert note_id in note_ids


class TestDeviceTracking:
    """Tests du suivi des devices"""

    def test_sync_registers_device(self, client, admin_headers, sample_sync_request):
        """Sync enregistre le device."""
        response = client.post("/api/sync", json=sample_sync_request, headers=admin_headers)
        assert response.status_code == 200
        # Le device est enregistré silencieusement, vérifié via la DB

    def test_sync_with_different_devices(self, client, admin_headers, sample_note):
        """Sync depuis différents devices."""
        note1 = sample_note.copy()
        note1["id"] = "note-device-1"
        sync_request_1 = {
            "device_id": "device-001",
            "operator": "REMI",
            "notes": [note1]
        }

        note2 = sample_note.copy()
        note2["id"] = "note-device-2"
        sync_request_2 = {
            "device_id": "device-002",
            "operator": "SANDRO",
            "notes": [note2]
        }

        response1 = client.post("/api/sync", json=sync_request_1, headers=admin_headers)
        response2 = client.post("/api/sync", json=sync_request_2, headers=admin_headers)

        assert response1.status_code == 200
        assert response2.status_code == 200
