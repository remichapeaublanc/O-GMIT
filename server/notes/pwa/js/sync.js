/**
 * O-GMIT Notes - Gestionnaire de Synchronisation
 * ===============================================
 * Implémente le Outbox Pattern avec fallbacks multi-stratégies.
 */

const API_BASE = '/api';

class SyncManager {
    constructor() {
        this.isSyncing = false;
        this.deviceId = null;
        this.lastSync = null;

        this.init();
    }

    async init() {
        // Récupérer ou générer le device ID
        this.deviceId = await getPreference('device_id');
        if (!this.deviceId) {
            this.deviceId = generateUUID();
            await savePreference('device_id', this.deviceId);
        }

        // Récupérer la dernière sync
        this.lastSync = await getPreference('last_sync');

        // Configurer les listeners
        this.setupListeners();

        // Sync au démarrage si online
        if (navigator.onLine) {
            setTimeout(() => this.processQueue(), 2000);
        }
    }

    setupListeners() {
        // Événement 'online'
        window.addEventListener('online', () => {
            console.log('[Sync] Network reconnected');
            this.updateStatus('online');
            this.processQueue();
        });

        // Événement 'offline'
        window.addEventListener('offline', () => {
            console.log('[Sync] Network disconnected');
            this.updateStatus('offline');
        });

        // Événement 'visibilitychange' (CRITIQUE pour iOS)
        document.addEventListener('visibilitychange', () => {
            if (document.visibilityState === 'visible' && navigator.onLine) {
                console.log('[Sync] App visible + online, checking queue...');
                this.processQueue();
            }
        });
    }

    updateStatus(status) {
        const statusEl = document.getElementById('sync-status');
        if (!statusEl) return;

        const dotEl = statusEl.querySelector('.dot');
        const textEl = statusEl.querySelector('.text');

        dotEl.className = 'dot ' + status;

        switch (status) {
            case 'online':
                textEl.textContent = 'En ligne';
                break;
            case 'offline':
                textEl.textContent = 'Hors ligne';
                break;
            case 'syncing':
                textEl.textContent = 'Sync...';
                break;
            case 'error':
                textEl.textContent = 'Erreur sync';
                break;
        }
    }

    async processQueue() {
        // Mutex : éviter les sync parallèles
        if (this.isSyncing) {
            console.log('[Sync] Already in progress, skipping');
            return;
        }

        if (!navigator.onLine) {
            console.log('[Sync] Offline, skipping');
            return;
        }

        this.isSyncing = true;
        this.updateStatus('syncing');

        try {
            // Lire la queue
            const queue = await db.sync_queue.orderBy('created_at').toArray();

            if (queue.length === 0) {
                console.log('[Sync] Queue empty');
                this.updateStatus('online');
                this.isSyncing = false;
                return;
            }

            console.log(`[Sync] Processing ${queue.length} items`);

            // Regrouper les notes
            const notesToSync = [];
            for (const task of queue) {
                if (task.type === 'NOTE' && task.action === 'UPSERT') {
                    notesToSync.push(task.payload);
                }
            }

            if (notesToSync.length > 0) {
                await this.syncNotes(notesToSync, queue);
            }

            // Récupérer les notes du serveur
            await this.pullServerNotes();

            this.updateStatus('online');
            showToast('Synchronisation réussie', 'success');

        } catch (error) {
            console.error('[Sync] Error:', error);
            this.updateStatus('error');
            showToast('Erreur de synchronisation', 'error');
        } finally {
            this.isSyncing = false;
        }
    }

    async syncNotes(notes, queue) {
        try {
            const response = await fetch(`${API_BASE}/notes/sync`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    device_id: this.deviceId,
                    notes: notes,
                    last_sync: this.lastSync
                })
            });

            if (response.status === 409) {
                // Conflit global - ne devrait pas arriver avec notre implémentation
                throw new Error('Conflict detected');
            }

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }

            const result = await response.json();

            // Traiter les notes synchronisées
            for (const noteId of result.synced) {
                await markNoteSynced(noteId);
            }

            // Traiter les conflits
            for (const conflict of result.conflicts) {
                await markNoteConflict(conflict.note_id, conflict.server_data);
                showConflictNotification(conflict.note_id);
            }

            // Supprimer les tâches traitées de la queue
            for (const task of queue) {
                if (task.type === 'NOTE') {
                    await db.sync_queue.delete(task.id);
                }
            }

            // Sauvegarder le timestamp de sync
            this.lastSync = result.server_time;
            await savePreference('last_sync', this.lastSync);

            console.log(`[Sync] Synced: ${result.synced.length}, Conflicts: ${result.conflicts.length}`);

        } catch (error) {
            // Gérer les erreurs par type
            if (error.message.includes('HTTP 4')) {
                // Erreur client (400, 401, 403) - supprimer de la queue
                console.error('[Sync] Client error, removing from queue');
                for (const task of queue) {
                    await db.sync_queue.delete(task.id);
                }
            } else {
                // Erreur réseau/serveur - incrémenter retry
                for (const task of queue) {
                    const newRetryCount = (task.retry_count || 0) + 1;
                    if (newRetryCount >= 5) {
                        console.error(`[Sync] Max retries for task ${task.id}`);
                        await db.sync_queue.delete(task.id);
                    } else {
                        await db.sync_queue.update(task.id, { retry_count: newRetryCount });
                    }
                }
            }
            throw error;
        }
    }

    async pullServerNotes() {
        if (!this.lastSync) return;

        try {
            const response = await fetch(
                `${API_BASE}/notes?updated_since=${encodeURIComponent(this.lastSync)}`
            );

            if (!response.ok) return;

            const data = await response.json();

            // Mettre à jour les notes locales
            for (const serverNote of data.notes) {
                const localNote = await getNoteById(serverNote.id);

                if (!localNote || serverNote.version > localNote.version) {
                    // Note plus récente sur le serveur
                    await db.notes.put({
                        ...serverNote,
                        synced: true,
                        conflict: false
                    });
                }
            }
        } catch (error) {
            console.error('[Sync] Pull error:', error);
        }
    }
}

// Déclencher la sync (appelé après save)
function triggerSync() {
    if (window.syncManager) {
        // Attendre un peu pour batching
        setTimeout(() => window.syncManager.processQueue(), 500);
    }
}

// Notification de conflit
function showConflictNotification(noteId) {
    showToast('Conflit détecté sur une note', 'warning');

    // Vérifier s'il y a des conflits à résoudre
    checkConflicts();
}

// Vérifier les conflits
async function checkConflicts() {
    const conflicts = await getConflictNotes();
    if (conflicts.length > 0) {
        // Afficher le premier conflit
        showConflictModal(conflicts[0]);
    }
}

// Initialiser le SyncManager
window.syncManager = new SyncManager();
