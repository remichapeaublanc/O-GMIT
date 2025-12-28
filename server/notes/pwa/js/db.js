/**
 * O-GMIT Notes - IndexedDB via Dexie.js
 * ======================================
 * Stockage offline-first avec nouveaux champs:
 * - rating (étoiles 0-5)
 * - time_of_day (matin, midi, soir...)
 * - location_tags (désert, mer, route...)
 * - other_operators (autres cadreurs présents)
 * - GPS (latitude, longitude, accuracy)
 */

// Initialiser Dexie
const db = new Dexie('ogmit_notes_v2');

// Schéma de la base de données
db.version(1).stores({
    notes: 'id, operator, day, updated_at, synced, archived',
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
 * Crée une nouvelle note avec tous les champs
 */
function createNote(data) {
    const now = new Date().toISOString();
    const today = new Date().toISOString().split('T')[0];

    return {
        id: data.id || generateUUID(),
        content: data.content || '',
        operator: data.operator || '',
        camera: data.camera || null,
        day: data.day || today,

        // Nouveaux champs
        rating: data.rating || 0,
        time: data.time || null,
        competitors: data.competitors || [],
        other_operators: data.other_operators || [],
        location_tags: data.location_tags || [],
        custom_tags: data.custom_tags || [],

        // GPS
        latitude: data.latitude || null,
        longitude: data.longitude || null,
        gps_accuracy: data.gps_accuracy || null,

        // Métadonnées
        scene: data.scene || null,
        shot: data.shot || null,

        // Timestamps et versioning
        created_at: data.created_at || now,
        updated_at: now,
        version: data.version || 1,

        // Sync status
        synced: false,
        archived: false
    };
}

/**
 * Sauvegarde une note (locale + queue de sync)
 */
async function saveNote(noteData) {
    const note = createNote(noteData);

    // Si c'est une mise à jour, préserver les champs originaux
    if (noteData.id) {
        const existing = await db.notes.get(noteData.id);
        if (existing) {
            note.version = (existing.version || 0) + 1;
            note.created_at = existing.created_at;
            note.day = existing.day;  // Préserver la date du tournage originale
        }
    }

    // Transaction atomique : note + queue
    await db.transaction('rw', [db.notes, db.sync_queue], async () => {
        // Sauvegarder la note
        await db.notes.put(note);

        // Ajouter à la queue de sync
        await db.sync_queue.add({
            type: 'NOTE',
            action: 'UPSERT',
            note_id: note.id,
            created_at: new Date().toISOString(),
            retry_count: 0
        });
    });

    console.log('[DB] Note saved:', note.id);
    return note;
}

/**
 * Récupère toutes les notes
 */
async function getAllNotes(filter = 'all') {
    let query = db.notes.orderBy('updated_at').reverse();

    const notes = await query.toArray();

    // Filtrer selon le paramètre
    switch (filter) {
        case 'pending':
            return notes.filter(n => !n.synced && !n.archived);
        case 'synced':
            return notes.filter(n => n.synced && !n.archived);
        case 'archived':
            return notes.filter(n => n.archived);
        default:
            return notes.filter(n => !n.archived);
    }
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
    await db.transaction('rw', [db.notes, db.sync_queue], async () => {
        await db.notes.delete(id);

        // Ajouter à la queue de sync
        await db.sync_queue.add({
            type: 'NOTE',
            action: 'DELETE',
            note_id: id,
            created_at: new Date().toISOString(),
            retry_count: 0
        });
    });

    console.log('[DB] Note deleted:', id);
}

/**
 * Récupère les notes non synchronisées
 */
async function getUnsyncedNotes() {
    return await db.notes.where('synced').equals(0).toArray();
}

/**
 * Récupère les notes à synchroniser (non archivées, non synced)
 */
async function getNotesToSync() {
    const notes = await db.notes.toArray();
    return notes.filter(n => !n.synced && !n.archived);
}

/**
 * Marque des notes comme synchronisées
 */
async function markNotesSynced(noteIds) {
    await db.notes.where('id').anyOf(noteIds).modify({ synced: true });
    console.log('[DB] Notes marked as synced:', noteIds.length);
}

/**
 * Archive des notes après confirmation serveur
 */
async function archiveNotes(noteIds) {
    await db.notes.where('id').anyOf(noteIds).modify({
        archived: true,
        synced: true
    });
    console.log('[DB] Notes archived:', noteIds.length);
}

/**
 * Vide la queue de sync pour les notes données
 */
async function clearSyncQueue(noteIds) {
    if (!noteIds || noteIds.length === 0) return;

    await db.sync_queue
        .where('note_id')
        .anyOf(noteIds)
        .delete();

    console.log('[DB] Sync queue cleared for:', noteIds.length, 'notes');
}

/**
 * Récupère le nombre d'éléments dans la queue
 */
async function getSyncQueueCount() {
    return await db.sync_queue.count();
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
    const allNotes = await db.notes.toArray();
    const queueSize = await db.sync_queue.count();

    return {
        totalNotes: allNotes.length,
        activeNotes: allNotes.filter(n => !n.archived).length,
        unsyncedNotes: allNotes.filter(n => !n.synced && !n.archived).length,
        archivedNotes: allNotes.filter(n => n.archived).length,
        queueSize: queueSize
    };
}

/**
 * Efface toutes les données locales (pour debug)
 */
async function clearAllData() {
    await db.notes.clear();
    await db.sync_queue.clear();
    console.log('[DB] All data cleared');
}

// Export pour utilisation globale
window.notesDB = {
    generateUUID,
    createNote,
    saveNote,
    getAllNotes,
    getNoteById,
    deleteNote,
    getUnsyncedNotes,
    getNotesToSync,
    markNotesSynced,
    archiveNotes,
    clearSyncQueue,
    getSyncQueueCount,
    savePreference,
    getPreference,
    getLocalStats,
    clearAllData
};
