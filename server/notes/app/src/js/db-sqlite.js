/**
 * O-GMIT Notes - SQLite Database Layer (Capacitor)
 * =================================================
 * Remplace IndexedDB/Dexie.js par SQLite natif.
 * Avantage : Données JAMAIS supprimées par iOS (pas d'éviction 7 jours).
 *
 * Compatible avec :
 * - Capacitor (iOS/Android) : SQLite natif
 * - Web/Browser : sql.js (SQLite compilé en WebAssembly)
 */

// Database configuration
const DB_NAME = 'ogmit_notes';
const DB_VERSION = 1;

// SQLite instance
let db = null;
let isNative = false;

/**
 * Initialize the database
 */
async function initDatabase() {
    console.log('[DB] Initializing SQLite database...');

    // Check if running in Capacitor native environment
    isNative = window.Capacitor && window.Capacitor.isNativePlatform();

    if (isNative) {
        await initNativeSQLite();
    } else {
        await initWebSQLite();
    }

    // Create tables if they don't exist
    await createTables();

    console.log('[DB] Database initialized successfully');
    return true;
}

/**
 * Initialize SQLite for native platforms (iOS/Android)
 */
async function initNativeSQLite() {
    console.log('[DB] Using native SQLite (Capacitor)');

    const { CapacitorSQLite } = window.Capacitor.Plugins;

    // Check connection consistency (for iOS)
    await CapacitorSQLite.checkConnectionsConsistency({
        dbNames: [DB_NAME],
        openModes: ['RW']
    });

    // Create/open the database
    await CapacitorSQLite.createConnection({
        database: DB_NAME,
        version: DB_VERSION,
        encrypted: false,
        mode: 'no-encryption'
    });

    await CapacitorSQLite.open({ database: DB_NAME });

    db = CapacitorSQLite;
}

/**
 * Initialize SQLite for web browsers (using sql.js)
 * Fallback for development/testing in browser
 */
async function initWebSQLite() {
    console.log('[DB] Using sql.js (WebAssembly SQLite)');

    // For web, we'll use a simple localStorage-based approach as fallback
    // In production, you'd use sql.js for full SQLite compatibility
    db = {
        _storage: {},

        async execute(options) {
            // Simple in-memory execution for dev
            console.log('[DB-Web] Execute:', options.statement);
            return { changes: { changes: 0 } };
        },

        async query(options) {
            // Return from localStorage-backed storage
            const key = `ogmit_${options.statement.includes('notes') ? 'notes' : 'prefs'}`;
            const data = JSON.parse(localStorage.getItem(key) || '[]');
            return { values: data };
        },

        async run(options) {
            console.log('[DB-Web] Run:', options.statement);
            return { changes: { changes: 1 } };
        }
    };

    // For web fallback, use localStorage-based implementation
    window.webDBFallback = true;
}

/**
 * Create database tables
 */
async function createTables() {
    const createNotesTable = `
        CREATE TABLE IF NOT EXISTS notes (
            id TEXT PRIMARY KEY,
            content TEXT,
            operator TEXT NOT NULL,
            camera TEXT,
            day TEXT NOT NULL,
            rating INTEGER DEFAULT 0,
            time_of_day TEXT,
            other_operators TEXT,
            location_tags TEXT,
            custom_tags TEXT,
            latitude REAL,
            longitude REAL,
            gps_accuracy REAL,
            scene TEXT,
            shot TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            version INTEGER DEFAULT 1,
            synced INTEGER DEFAULT 0,
            archived INTEGER DEFAULT 0
        )
    `;

    const createSyncQueueTable = `
        CREATE TABLE IF NOT EXISTS sync_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,
            action TEXT NOT NULL,
            note_id TEXT,
            created_at TEXT NOT NULL,
            retry_count INTEGER DEFAULT 0
        )
    `;

    const createPreferencesTable = `
        CREATE TABLE IF NOT EXISTS preferences (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    `;

    if (isNative) {
        await db.execute({ database: DB_NAME, statements: createNotesTable });
        await db.execute({ database: DB_NAME, statements: createSyncQueueTable });
        await db.execute({ database: DB_NAME, statements: createPreferencesTable });
    } else {
        // Web fallback - tables exist in localStorage structure
        if (!localStorage.getItem('ogmit_notes')) {
            localStorage.setItem('ogmit_notes', '[]');
        }
        if (!localStorage.getItem('ogmit_prefs')) {
            localStorage.setItem('ogmit_prefs', '{}');
        }
    }
}

/**
 * Generate UUID v4
 */
function generateUUID() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
        const r = Math.random() * 16 | 0;
        const v = c === 'x' ? r : (r & 0x3 | 0x8);
        return v.toString(16);
    });
}

/**
 * Create a new note object with all fields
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
        rating: data.rating || 0,
        time_of_day: data.time_of_day || null,
        other_operators: JSON.stringify(data.other_operators || []),
        location_tags: JSON.stringify(data.location_tags || []),
        custom_tags: JSON.stringify(data.custom_tags || []),
        latitude: data.latitude || null,
        longitude: data.longitude || null,
        gps_accuracy: data.gps_accuracy || null,
        scene: data.scene || null,
        shot: data.shot || null,
        created_at: data.created_at || now,
        updated_at: now,
        version: data.version || 1,
        synced: 0,
        archived: 0
    };
}

/**
 * Parse a note from database row
 */
function parseNoteRow(row) {
    return {
        ...row,
        other_operators: JSON.parse(row.other_operators || '[]'),
        location_tags: JSON.parse(row.location_tags || '[]'),
        custom_tags: JSON.parse(row.custom_tags || '[]'),
        synced: !!row.synced,
        archived: !!row.archived
    };
}

/**
 * Save a note (insert or update)
 */
async function saveNote(noteData) {
    const note = createNote(noteData);

    if (isNative) {
        // Check if note exists
        const existing = await db.query({
            database: DB_NAME,
            statement: 'SELECT id, version, created_at FROM notes WHERE id = ?',
            values: [note.id]
        });

        if (existing.values && existing.values.length > 0) {
            // Update existing note
            note.version = (existing.values[0].version || 0) + 1;
            note.created_at = existing.values[0].created_at;

            await db.run({
                database: DB_NAME,
                statement: `
                    UPDATE notes SET
                        content = ?, operator = ?, camera = ?, day = ?,
                        rating = ?, time_of_day = ?, other_operators = ?,
                        location_tags = ?, custom_tags = ?, latitude = ?,
                        longitude = ?, gps_accuracy = ?, scene = ?, shot = ?,
                        updated_at = ?, version = ?, synced = 0
                    WHERE id = ?
                `,
                values: [
                    note.content, note.operator, note.camera, note.day,
                    note.rating, note.time_of_day, note.other_operators,
                    note.location_tags, note.custom_tags, note.latitude,
                    note.longitude, note.gps_accuracy, note.scene, note.shot,
                    note.updated_at, note.version, note.id
                ]
            });
        } else {
            // Insert new note
            await db.run({
                database: DB_NAME,
                statement: `
                    INSERT INTO notes (
                        id, content, operator, camera, day, rating, time_of_day,
                        other_operators, location_tags, custom_tags, latitude,
                        longitude, gps_accuracy, scene, shot, created_at,
                        updated_at, version, synced, archived
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                `,
                values: [
                    note.id, note.content, note.operator, note.camera, note.day,
                    note.rating, note.time_of_day, note.other_operators,
                    note.location_tags, note.custom_tags, note.latitude,
                    note.longitude, note.gps_accuracy, note.scene, note.shot,
                    note.created_at, note.updated_at, note.version,
                    note.synced, note.archived
                ]
            });
        }

        // Add to sync queue
        await db.run({
            database: DB_NAME,
            statement: 'INSERT INTO sync_queue (type, action, note_id, created_at, retry_count) VALUES (?, ?, ?, ?, ?)',
            values: ['NOTE', 'UPSERT', note.id, new Date().toISOString(), 0]
        });
    } else {
        // Web fallback using localStorage
        const notes = JSON.parse(localStorage.getItem('ogmit_notes') || '[]');
        const existingIndex = notes.findIndex(n => n.id === note.id);

        if (existingIndex >= 0) {
            note.version = (notes[existingIndex].version || 0) + 1;
            note.created_at = notes[existingIndex].created_at;
            notes[existingIndex] = note;
        } else {
            notes.push(note);
        }

        localStorage.setItem('ogmit_notes', JSON.stringify(notes));
    }

    console.log('[DB] Note saved:', note.id);
    return parseNoteRow(note);
}

/**
 * Get all notes
 */
async function getAllNotes(filter = 'all') {
    let notes = [];

    if (isNative) {
        const result = await db.query({
            database: DB_NAME,
            statement: 'SELECT * FROM notes ORDER BY updated_at DESC',
            values: []
        });
        notes = (result.values || []).map(parseNoteRow);
    } else {
        // Web fallback
        notes = JSON.parse(localStorage.getItem('ogmit_notes') || '[]')
            .map(n => ({
                ...n,
                other_operators: typeof n.other_operators === 'string' ? JSON.parse(n.other_operators) : n.other_operators || [],
                location_tags: typeof n.location_tags === 'string' ? JSON.parse(n.location_tags) : n.location_tags || [],
                custom_tags: typeof n.custom_tags === 'string' ? JSON.parse(n.custom_tags) : n.custom_tags || []
            }))
            .sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at));
    }

    // Apply filter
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
 * Get note by ID
 */
async function getNoteById(id) {
    if (isNative) {
        const result = await db.query({
            database: DB_NAME,
            statement: 'SELECT * FROM notes WHERE id = ?',
            values: [id]
        });
        return result.values && result.values.length > 0 ? parseNoteRow(result.values[0]) : null;
    } else {
        const notes = JSON.parse(localStorage.getItem('ogmit_notes') || '[]');
        const note = notes.find(n => n.id === id);
        return note ? parseNoteRow(note) : null;
    }
}

/**
 * Delete a note
 */
async function deleteNote(id) {
    if (isNative) {
        await db.run({
            database: DB_NAME,
            statement: 'DELETE FROM notes WHERE id = ?',
            values: [id]
        });

        await db.run({
            database: DB_NAME,
            statement: 'INSERT INTO sync_queue (type, action, note_id, created_at, retry_count) VALUES (?, ?, ?, ?, ?)',
            values: ['NOTE', 'DELETE', id, new Date().toISOString(), 0]
        });
    } else {
        const notes = JSON.parse(localStorage.getItem('ogmit_notes') || '[]');
        const filtered = notes.filter(n => n.id !== id);
        localStorage.setItem('ogmit_notes', JSON.stringify(filtered));
    }

    console.log('[DB] Note deleted:', id);
}

/**
 * Get notes to sync (not synced, not archived)
 */
async function getNotesToSync() {
    if (isNative) {
        const result = await db.query({
            database: DB_NAME,
            statement: 'SELECT * FROM notes WHERE synced = 0 AND archived = 0',
            values: []
        });
        return (result.values || []).map(parseNoteRow);
    } else {
        const notes = JSON.parse(localStorage.getItem('ogmit_notes') || '[]');
        return notes.filter(n => !n.synced && !n.archived).map(parseNoteRow);
    }
}

/**
 * Mark notes as synced
 */
async function markNotesSynced(noteIds) {
    if (isNative) {
        const placeholders = noteIds.map(() => '?').join(',');
        await db.run({
            database: DB_NAME,
            statement: `UPDATE notes SET synced = 1 WHERE id IN (${placeholders})`,
            values: noteIds
        });
    } else {
        const notes = JSON.parse(localStorage.getItem('ogmit_notes') || '[]');
        notes.forEach(n => {
            if (noteIds.includes(n.id)) {
                n.synced = 1;
            }
        });
        localStorage.setItem('ogmit_notes', JSON.stringify(notes));
    }

    console.log('[DB] Notes marked as synced:', noteIds.length);
}

/**
 * Archive notes
 */
async function archiveNotes(noteIds) {
    if (isNative) {
        const placeholders = noteIds.map(() => '?').join(',');
        await db.run({
            database: DB_NAME,
            statement: `UPDATE notes SET archived = 1, synced = 1 WHERE id IN (${placeholders})`,
            values: noteIds
        });
    } else {
        const notes = JSON.parse(localStorage.getItem('ogmit_notes') || '[]');
        notes.forEach(n => {
            if (noteIds.includes(n.id)) {
                n.archived = 1;
                n.synced = 1;
            }
        });
        localStorage.setItem('ogmit_notes', JSON.stringify(notes));
    }

    console.log('[DB] Notes archived:', noteIds.length);
}

/**
 * Clear sync queue
 */
async function clearSyncQueue(noteIds) {
    if (!noteIds || noteIds.length === 0) return;

    if (isNative) {
        const placeholders = noteIds.map(() => '?').join(',');
        await db.run({
            database: DB_NAME,
            statement: `DELETE FROM sync_queue WHERE note_id IN (${placeholders})`,
            values: noteIds
        });
    }

    console.log('[DB] Sync queue cleared for:', noteIds.length, 'notes');
}

/**
 * Save preference
 */
async function savePreference(key, value) {
    if (isNative) {
        await db.run({
            database: DB_NAME,
            statement: 'INSERT OR REPLACE INTO preferences (key, value) VALUES (?, ?)',
            values: [key, JSON.stringify(value)]
        });
    } else {
        const prefs = JSON.parse(localStorage.getItem('ogmit_prefs') || '{}');
        prefs[key] = value;
        localStorage.setItem('ogmit_prefs', JSON.stringify(prefs));
    }
}

/**
 * Get preference
 */
async function getPreference(key, defaultValue = null) {
    if (isNative) {
        const result = await db.query({
            database: DB_NAME,
            statement: 'SELECT value FROM preferences WHERE key = ?',
            values: [key]
        });
        if (result.values && result.values.length > 0) {
            return JSON.parse(result.values[0].value);
        }
        return defaultValue;
    } else {
        const prefs = JSON.parse(localStorage.getItem('ogmit_prefs') || '{}');
        return prefs[key] !== undefined ? prefs[key] : defaultValue;
    }
}

/**
 * Get local statistics
 */
async function getLocalStats() {
    const allNotes = await getAllNotes('all');
    const archivedNotes = await getAllNotes('archived');
    const allIncludingArchived = [...allNotes, ...archivedNotes];

    return {
        totalNotes: allIncludingArchived.length,
        activeNotes: allNotes.length,
        unsyncedNotes: allNotes.filter(n => !n.synced).length,
        archivedNotes: archivedNotes.length,
        queueSize: 0  // TODO: Implement if needed
    };
}

/**
 * Clear all data (for debug)
 */
async function clearAllData() {
    if (isNative) {
        await db.execute({ database: DB_NAME, statements: 'DELETE FROM notes' });
        await db.execute({ database: DB_NAME, statements: 'DELETE FROM sync_queue' });
        await db.execute({ database: DB_NAME, statements: 'DELETE FROM preferences' });
    } else {
        localStorage.removeItem('ogmit_notes');
        localStorage.removeItem('ogmit_prefs');
    }

    console.log('[DB] All data cleared');
}

// Export for global access
window.notesDB = {
    init: initDatabase,
    generateUUID,
    createNote,
    saveNote,
    getAllNotes,
    getNoteById,
    deleteNote,
    getNotesToSync,
    markNotesSynced,
    archiveNotes,
    clearSyncQueue,
    savePreference,
    getPreference,
    getLocalStats,
    clearAllData,
    isNative: () => isNative
};

// Auto-initialize on load
document.addEventListener('DOMContentLoaded', async () => {
    try {
        await initDatabase();
    } catch (error) {
        console.error('[DB] Initialization failed:', error);
    }
});
