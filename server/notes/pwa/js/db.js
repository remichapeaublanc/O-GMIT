/**
 * O-GMIT Notes - IndexedDB via Dexie.js
 * ======================================
 * Stockage offline-first avec synchronisation.
 */

// Initialiser Dexie
const db = new Dexie('ogmit_notes');

// Schéma de la base de données
db.version(1).stores({
    notes: 'id, operator, day, updated_at, synced, conflict',
    images: 'id, noteId, created_at',
    sync_queue: '++id, type, created_at, retry_count',
    preferences: 'key'
});

/**
 * Génère un UUID v4
 */
function generateUUID() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
        const r = Math.random() * 16 | 0;
        const v = c === 'x' ? r : (r & 0x3 | 0x8);
        return v.toString(16);
    });
}

/**
 * Sauvegarde une note (locale + queue de sync)
 */
async function saveNote(noteData) {
    const now = new Date().toISOString();

    // Préparer la note
    const note = {
        id: noteData.id || generateUUID(),
        content: noteData.content,
        operator: noteData.operator,
        scene: noteData.scene || null,
        shot: noteData.shot || null,
        camera: noteData.camera || null,
        day: noteData.day || null,
        tags: noteData.tags || [],
        created_at: noteData.created_at || now,
        updated_at: now,
        version: (noteData.version || 0) + 1,
        synced: false,
        conflict: false,
        images: noteData.images || []
    };

    // Transaction atomique : note + queue
    await db.transaction('rw', [db.notes, db.sync_queue], async () => {
        // Sauvegarder la note
        await db.notes.put(note);

        // Ajouter à la queue de sync
        await db.sync_queue.add({
            type: 'NOTE',
            action: 'UPSERT',
            payload: note,
            created_at: now,
            retry_count: 0
        });
    });

    // Déclencher sync si online
    triggerSync();

    return note;
}

/**
 * Récupère toutes les notes
 */
async function getAllNotes() {
    return await db.notes.orderBy('updated_at').reverse().toArray();
}

/**
 * Récupère une note par ID
 */
async function getNoteById(id) {
    return await db.notes.get(id);
}

/**
 * Supprime une note
 */
async function deleteNote(id) {
    const now = new Date().toISOString();

    await db.transaction('rw', [db.notes, db.sync_queue], async () => {
        // Supprimer localement
        await db.notes.delete(id);

        // Ajouter à la queue
        await db.sync_queue.add({
            type: 'NOTE',
            action: 'DELETE',
            payload: { id },
            created_at: now,
            retry_count: 0
        });
    });

    triggerSync();
}

/**
 * Récupère les notes non synchronisées
 */
async function getUnsyncedNotes() {
    return await db.notes.where('synced').equals(false).toArray();
}

/**
 * Récupère les notes en conflit
 */
async function getConflictNotes() {
    return await db.notes.where('conflict').equals(true).toArray();
}

/**
 * Marque une note comme synchronisée
 */
async function markNoteSynced(id) {
    await db.notes.update(id, { synced: true });
}

/**
 * Marque une note en conflit
 */
async function markNoteConflict(id, serverVersion) {
    await db.notes.update(id, {
        conflict: true,
        server_version: serverVersion
    });
}

/**
 * Résout un conflit (garde version locale ou serveur)
 */
async function resolveNoteConflict(id, keepVersion) {
    const note = await db.notes.get(id);

    if (!note) return;

    if (keepVersion === 'server' && note.server_version) {
        // Remplacer par la version serveur
        const serverNote = {
            ...note.server_version,
            synced: true,
            conflict: false,
            server_version: null
        };
        await db.notes.put(serverNote);
    } else {
        // Garder la version locale, réessayer la sync
        await db.notes.update(id, {
            conflict: false,
            server_version: null,
            version: note.version + 1
        });

        // Réajouter à la queue
        const updatedNote = await db.notes.get(id);
        await db.sync_queue.add({
            type: 'NOTE',
            action: 'UPSERT',
            payload: updatedNote,
            created_at: new Date().toISOString(),
            retry_count: 0
        });

        triggerSync();
    }
}

/**
 * Sauvegarde une image
 */
async function saveImage(blob, noteId = null) {
    const id = generateUUID();

    await db.images.add({
        id,
        noteId,
        blob,
        mimeType: blob.type,
        size: blob.size,
        created_at: new Date().toISOString()
    });

    return id;
}

/**
 * Récupère une image
 */
async function getImage(id) {
    return await db.images.get(id);
}

/**
 * Sauvegarde une préférence
 */
async function savePreference(key, value) {
    await db.preferences.put({ key, value });
}

/**
 * Récupère une préférence
 */
async function getPreference(key, defaultValue = null) {
    const pref = await db.preferences.get(key);
    return pref ? pref.value : defaultValue;
}

/**
 * Statistiques locales
 */
async function getLocalStats() {
    const totalNotes = await db.notes.count();
    const unsyncedNotes = await db.notes.where('synced').equals(false).count();
    const conflictNotes = await db.notes.where('conflict').equals(true).count();
    const queueSize = await db.sync_queue.count();

    return {
        totalNotes,
        unsyncedNotes,
        conflictNotes,
        queueSize
    };
}
