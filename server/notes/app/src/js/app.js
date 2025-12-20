/**
 * O-GMIT Notes - Application Capacitor
 * =====================================
 * Version native iOS/Android avec SQLite
 */

// Configuration par défaut
const DEFAULT_CONFIG = {
    operators: ['REMI', 'SANDRO', 'JULES', 'XAVIER', 'LUCAS', 'PIERRE'],
    cameras: ['FX3', 'A7S3', 'Ronin4D', 'Mavic3Pro', 'OsmoAction5', 'GoPro12'],
    location_tags: ['désert', 'dunes', 'piste', 'route', 'mer', 'plage', 'montagne', 'ville', 'bivouac', 'forêt'],
    time_of_day: ['matin', 'midi', 'après-midi', 'soir', 'lever-soleil', 'coucher-soleil']
};

let appConfig = { ...DEFAULT_CONFIG };
let currentNote = null;
let currentFilter = 'all';
let gpsPosition = { latitude: null, longitude: null, accuracy: null };

// ============================================
// INITIALISATION
// ============================================

document.addEventListener('DOMContentLoaded', async () => {
    console.log('[App] Initializing Capacitor app...');

    try {
        // 1. Initialiser les plugins Capacitor
        if (window.CapacitorPlugins?.initializePlugins) {
            await window.CapacitorPlugins.initializePlugins();
        }

        // 2. Initialiser la base SQLite
        await notesDB.init();

        // 3. Initialiser le sync manager
        await window.syncManager.init();

        // 4. Charger la config depuis l'API
        await loadConfig();

        // 5. Initialiser l'UI
        initOperatorButtons();
        initCameraButtons();
        initOtherOperatorsButtons();
        initStarRating();
        initTimeButtons();
        initLocationButtons();
        initEventListeners();

        // 6. Afficher les notes
        await refreshNotesList();

        // 7. Afficher le modal de configuration si nécessaire
        await checkFirstLaunch();

        console.log('[App] Ready');
    } catch (error) {
        console.error('[App] Initialization error:', error);
        showToast('Erreur d\'initialisation', 'error');
    }
});

/**
 * Vérifie si c'est le premier lancement et affiche la config
 */
async function checkFirstLaunch() {
    const apiUrl = await notesDB.getPreference('api_base_url');
    const apiToken = await notesDB.getPreference('api_token');

    if (!apiUrl || !apiToken) {
        showSettingsModal();
    }
}

/**
 * Charge la configuration depuis l'API
 */
async function loadConfig() {
    const isOnline = window.syncManager?.isOnline() || navigator.onLine;
    if (!isOnline) return;

    const apiUrl = await notesDB.getPreference('api_base_url');
    if (!apiUrl) return;

    try {
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 3000);

        const response = await fetch(`${apiUrl}/api/config`, {
            signal: controller.signal
        });
        clearTimeout(timeoutId);

        if (response.ok) {
            const data = await response.json();
            if (data.operators?.length) appConfig.operators = data.operators;
            if (data.cameras?.length) appConfig.cameras = data.cameras;
            console.log('[App] Config loaded from API');
        }
    } catch (e) {
        if (e.name !== 'AbortError') {
            console.log('[App] Using default config');
        }
    }
}

// ============================================
// INITIALISATION DES BOUTONS
// ============================================

function initOperatorButtons() {
    const container = document.getElementById('operator-buttons');
    if (!container) return;
    container.innerHTML = '';

    appConfig.operators.forEach(op => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'operator-btn';
        btn.textContent = op;
        btn.dataset.value = op;
        btn.onclick = () => selectOperator(op);
        container.appendChild(btn);
    });
}

function initCameraButtons() {
    const container = document.getElementById('camera-buttons');
    if (!container) return;
    container.innerHTML = '';

    appConfig.cameras.forEach(cam => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'camera-btn';
        btn.textContent = cam;
        btn.dataset.value = cam;
        btn.onclick = () => selectCamera(cam);
        container.appendChild(btn);
    });
}

function initOtherOperatorsButtons() {
    const container = document.getElementById('other-operators-buttons');
    if (!container) return;
    container.innerHTML = '';

    appConfig.operators.forEach(op => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'operator-btn';
        btn.textContent = op;
        btn.dataset.value = op;
        btn.onclick = () => toggleOtherOperator(op);
        container.appendChild(btn);
    });
}

function initStarRating() {
    const stars = document.querySelectorAll('#rating-stars .star');
    stars.forEach(star => {
        star.onclick = () => setRating(parseInt(star.dataset.value));
    });
}

function initTimeButtons() {
    const buttons = document.querySelectorAll('#time-buttons .tag-btn');
    buttons.forEach(btn => {
        btn.onclick = () => selectTimeOfDay(btn.dataset.value);
    });
}

function initLocationButtons() {
    const buttons = document.querySelectorAll('#location-buttons .tag-btn');
    buttons.forEach(btn => {
        btn.onclick = () => toggleLocationTag(btn.dataset.value);
    });
}

// ============================================
// SÉLECTIONS
// ============================================

function selectOperator(operator) {
    document.querySelectorAll('#operator-buttons .operator-btn').forEach(btn => {
        btn.classList.remove('selected');
    });

    const btn = document.querySelector(`#operator-buttons .operator-btn[data-value="${operator}"]`);
    if (btn) btn.classList.add('selected');

    document.querySelectorAll('#other-operators-buttons .operator-btn').forEach(btn => {
        if (btn.dataset.value === operator) {
            btn.classList.add('disabled');
            btn.classList.remove('selected');
        } else {
            btn.classList.remove('disabled');
        }
    });

    window.syncManager?.setOperator(operator);
}

function selectCamera(camera) {
    document.querySelectorAll('#camera-buttons .camera-btn').forEach(btn => {
        btn.classList.remove('selected');
    });

    const btn = document.querySelector(`#camera-buttons .camera-btn[data-value="${camera}"]`);
    if (btn) btn.classList.add('selected');
}

function setRating(value) {
    document.getElementById('note-rating').value = value;

    document.querySelectorAll('#rating-stars .star').forEach(star => {
        const starValue = parseInt(star.dataset.value);
        star.classList.toggle('active', starValue <= value);
    });
}

function selectTimeOfDay(time) {
    document.querySelectorAll('#time-buttons .tag-btn').forEach(btn => {
        btn.classList.remove('selected');
    });

    const btn = document.querySelector(`#time-buttons .tag-btn[data-value="${time}"]`);
    if (btn) btn.classList.add('selected');

    document.getElementById('note-time-of-day').value = time;
}

function toggleOtherOperator(operator) {
    const btn = document.querySelector(`#other-operators-buttons .operator-btn[data-value="${operator}"]`);
    if (btn && !btn.classList.contains('disabled')) {
        btn.classList.toggle('selected');
    }
}

function toggleLocationTag(tag) {
    const btn = document.querySelector(`#location-buttons .tag-btn[data-value="${tag}"]`);
    if (btn) {
        btn.classList.toggle('selected');
    }
}

// ============================================
// COLLECTE DES DONNÉES DU FORMULAIRE
// ============================================

function getFormData() {
    const operatorBtn = document.querySelector('#operator-buttons .operator-btn.selected');
    const operator = operatorBtn?.dataset.value || '';

    const cameraBtn = document.querySelector('#camera-buttons .camera-btn.selected');
    const camera = cameraBtn?.dataset.value || null;

    const rating = parseInt(document.getElementById('note-rating').value) || 0;
    const time_of_day = document.getElementById('note-time-of-day').value || null;

    const location_tags = [];
    document.querySelectorAll('#location-buttons .tag-btn.selected').forEach(btn => {
        location_tags.push(btn.dataset.value);
    });

    const other_operators = [];
    document.querySelectorAll('#other-operators-buttons .operator-btn.selected').forEach(btn => {
        other_operators.push(btn.dataset.value);
    });

    const content = document.getElementById('note-content').value.trim();

    return {
        id: document.getElementById('note-id').value || null,
        content,
        operator,
        camera,
        rating,
        time_of_day,
        location_tags,
        other_operators,
        latitude: gpsPosition.latitude,
        longitude: gpsPosition.longitude,
        gps_accuracy: gpsPosition.accuracy,
        day: new Date().toISOString().split('T')[0]
    };
}

// ============================================
// GPS - VIA CAPACITOR PLUGIN
// ============================================

async function startGPSCapture() {
    updateGPSStatus('GPS: Recherche...', '');

    if (window.CapacitorPlugins?.GPS) {
        await window.CapacitorPlugins.GPS.start(
            (position) => {
                gpsPosition = {
                    latitude: position.latitude,
                    longitude: position.longitude,
                    accuracy: position.accuracy
                };
                const accuracy = Math.round(position.accuracy);
                updateGPSStatus(`GPS: ±${accuracy}m`, 'active');
            },
            (error) => {
                console.log('[GPS] Error:', error);
                updateGPSStatus('GPS: Indisponible', 'error');
            }
        );
    } else {
        // Fallback pour navigateur web
        if ('geolocation' in navigator) {
            navigator.geolocation.getCurrentPosition(
                (position) => {
                    gpsPosition = {
                        latitude: position.coords.latitude,
                        longitude: position.coords.longitude,
                        accuracy: position.coords.accuracy
                    };
                    const accuracy = Math.round(position.coords.accuracy);
                    updateGPSStatus(`GPS: ±${accuracy}m`, 'active');
                },
                (error) => {
                    updateGPSStatus('GPS: Indisponible', 'error');
                },
                { enableHighAccuracy: true, timeout: 10000 }
            );
        } else {
            updateGPSStatus('GPS non disponible', 'error');
        }
    }
}

async function stopGPSCapture() {
    if (window.CapacitorPlugins?.GPS) {
        await window.CapacitorPlugins.GPS.stop();
    }
    updateGPSStatus('GPS: Arrêté', '');
}

function updateGPSStatus(text, status) {
    const el = document.getElementById('gps-status');
    if (!el) return;

    const textEl = el.querySelector('.gps-text');
    if (textEl) textEl.textContent = text;
    el.className = 'gps-status ' + (status || '');
}

// ============================================
// EVENT LISTENERS
// ============================================

function initEventListeners() {
    document.getElementById('btn-new-note')?.addEventListener('click', () => {
        showNoteForm();
    });

    document.getElementById('btn-back')?.addEventListener('click', () => {
        hideNoteForm();
    });

    document.getElementById('btn-sync')?.addEventListener('click', () => {
        performSync();
    });

    document.getElementById('btn-settings')?.addEventListener('click', () => {
        showSettingsModal();
    });

    document.getElementById('note-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await saveCurrentNote();
    });

    document.getElementById('btn-delete-note')?.addEventListener('click', async () => {
        await deleteCurrentNote();
    });

    document.querySelectorAll('.filter-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            currentFilter = btn.dataset.filter;
            refreshNotesList();
        });
    });
}

// ============================================
// NAVIGATION
// ============================================

function showNoteForm(note = null) {
    currentNote = note;
    resetForm();

    if (note) {
        document.getElementById('header-title').textContent = 'Modifier';
        document.getElementById('note-id').value = note.id;
        document.getElementById('note-content').value = note.content || '';

        if (note.operator) selectOperator(note.operator);
        if (note.camera) selectCamera(note.camera);
        if (note.rating) setRating(note.rating);
        if (note.time_of_day) selectTimeOfDay(note.time_of_day);
        if (note.location_tags) note.location_tags.forEach(tag => toggleLocationTag(tag));
        if (note.other_operators) note.other_operators.forEach(op => toggleOtherOperator(op));

        document.getElementById('btn-delete-note').classList.remove('hidden');

        // Utiliser les coordonnées existantes
        gpsPosition = {
            latitude: note.latitude,
            longitude: note.longitude,
            accuracy: note.gps_accuracy
        };
    } else {
        document.getElementById('header-title').textContent = 'Nouvelle note';
        document.getElementById('btn-delete-note').classList.add('hidden');

        const savedOperator = window.syncManager?.operator;
        if (savedOperator) selectOperator(savedOperator);

        // Reset GPS position
        gpsPosition = { latitude: null, longitude: null, accuracy: null };
    }

    document.getElementById('notes-list-section').classList.add('hidden');
    document.getElementById('note-form-section').classList.remove('hidden');
    document.getElementById('btn-new-note').classList.add('hidden');
    document.getElementById('btn-back').classList.remove('hidden');

    // Start GPS when showing form
    startGPSCapture();
}

function hideNoteForm() {
    currentNote = null;

    // Stop GPS when hiding form
    stopGPSCapture();

    document.getElementById('notes-list-section').classList.remove('hidden');
    document.getElementById('note-form-section').classList.add('hidden');
    document.getElementById('btn-new-note').classList.remove('hidden');
    document.getElementById('btn-back').classList.add('hidden');
    document.getElementById('header-title').textContent = 'Notes';

    refreshNotesList();
}

function resetForm() {
    document.getElementById('note-id').value = '';
    document.getElementById('note-content').value = '';
    document.getElementById('note-rating').value = '0';
    document.getElementById('note-time-of-day').value = '';

    document.querySelectorAll('.operator-btn').forEach(btn => btn.classList.remove('selected', 'disabled'));
    document.querySelectorAll('.camera-btn').forEach(btn => btn.classList.remove('selected'));
    document.querySelectorAll('.star').forEach(btn => btn.classList.remove('active'));
    document.querySelectorAll('.tag-btn').forEach(btn => btn.classList.remove('selected'));
}

// ============================================
// NOTES CRUD
// ============================================

async function saveCurrentNote() {
    const data = getFormData();

    if (!data.operator) {
        showToast('Sélectionnez un opérateur', 'warning');
        return;
    }

    try {
        await notesDB.saveNote(data);
        showToast('Note enregistrée', 'success');
        hideNoteForm();
    } catch (e) {
        console.error('[App] Save error:', e);
        showToast('Erreur lors de la sauvegarde', 'error');
    }
}

async function deleteCurrentNote() {
    if (!currentNote?.id) return;
    if (!confirm('Supprimer cette note ?')) return;

    try {
        await notesDB.deleteNote(currentNote.id);
        showToast('Note supprimée', 'success');
        hideNoteForm();
    } catch (e) {
        console.error('[App] Delete error:', e);
        showToast('Erreur lors de la suppression', 'error');
    }
}

// ============================================
// AFFICHAGE DES NOTES
// ============================================

async function refreshNotesList() {
    const notes = await notesDB.getAllNotes(currentFilter);
    const container = document.getElementById('notes-container');
    const emptyState = document.getElementById('empty-state');

    if (!container || !emptyState) return;

    container.innerHTML = '';

    if (notes.length === 0) {
        emptyState.classList.remove('hidden');
        return;
    }

    emptyState.classList.add('hidden');

    notes.forEach(note => {
        const card = createNoteCard(note);
        container.appendChild(card);
    });
}

function createNoteCard(note) {
    const card = document.createElement('div');
    card.className = 'note-card';

    if (note.synced) card.classList.add('synced');
    if (note.archived) card.classList.add('archived');

    const stars = '★'.repeat(note.rating || 0) + '☆'.repeat(5 - (note.rating || 0));

    const tags = [];
    if (note.time_of_day) tags.push(getTimeEmoji(note.time_of_day));
    if (note.location_tags?.length) {
        note.location_tags.forEach(t => tags.push(getLocationEmoji(t)));
    }

    card.innerHTML = `
        <div class="note-card-header">
            <div class="note-card-meta">
                <span class="note-meta-tag">${note.operator || '?'}</span>
                ${note.camera ? `<span class="note-meta-tag">${note.camera}</span>` : ''}
            </div>
            <span class="note-card-stars">${stars}</span>
        </div>
        <div class="note-card-content">${escapeHtml(note.content) || '<em>Pas de description</em>'}</div>
        ${tags.length ? `<div class="note-card-tags">${tags.map(t => `<span class="tag">${t}</span>`).join('')}</div>` : ''}
        <div class="note-card-footer">
            <span>${formatDate(note.created_at)}</span>
            <span>${note.synced ? '✓ Sync' : 'En attente'}</span>
        </div>
    `;

    card.onclick = () => showNoteForm(note);
    return card;
}

function getTimeEmoji(time) {
    const map = {
        'matin': '🌅', 'midi': '☀️', 'après-midi': '🌤️',
        'soir': '🌆', 'lever-soleil': '🌄', 'coucher-soleil': '🌇'
    };
    return map[time] || time;
}

function getLocationEmoji(loc) {
    const map = {
        'désert': '🏜️', 'dunes': '🏝️', 'piste': '🛤️', 'route': '🛣️',
        'mer': '🌊', 'plage': '🏖️', 'montagne': '🏔️', 'ville': '🏙️',
        'bivouac': '⛺', 'forêt': '🌲'
    };
    return map[loc] || loc;
}

// ============================================
// SETTINGS MODAL
// ============================================

function showSettingsModal() {
    const modal = document.getElementById('settings-modal');
    if (!modal) return;

    // Pré-remplir les champs
    notesDB.getPreference('api_base_url').then(url => {
        document.getElementById('settings-api-url').value = url || '';
    });
    notesDB.getPreference('api_token').then(token => {
        document.getElementById('settings-api-token').value = token || '';
    });

    modal.classList.remove('hidden');
    document.body.classList.add('modal-open');
}

function closeSettingsModal() {
    const modal = document.getElementById('settings-modal');
    if (modal) {
        modal.classList.add('hidden');
        document.body.classList.remove('modal-open');
    }
}

async function saveSettings() {
    const apiUrl = document.getElementById('settings-api-url').value.trim();
    const apiToken = document.getElementById('settings-api-token').value.trim();

    if (!apiUrl || !apiToken) {
        showToast('Tous les champs sont requis', 'warning');
        return;
    }

    // Test de connexion
    try {
        const response = await fetch(`${apiUrl}/health`, {
            signal: AbortSignal.timeout(5000)
        });
        if (!response.ok) {
            throw new Error('Serveur inaccessible');
        }
    } catch (e) {
        showToast('Impossible de joindre le serveur', 'error');
        return;
    }

    await window.syncManager.setApiBaseUrl(apiUrl);
    await window.syncManager.setApiToken(apiToken);

    showToast('Configuration sauvegardée', 'success');
    closeSettingsModal();

    // Recharger la config depuis le serveur
    await loadConfig();
    initOperatorButtons();
    initCameraButtons();
    initOtherOperatorsButtons();
}

// ============================================
// EXPORT MODAL
// ============================================

async function showExportModal() {
    const modal = document.getElementById('export-modal');
    const statsEl = document.getElementById('export-stats');
    if (!modal || !statsEl) return;

    const stats = await notesDB.getLocalStats();

    statsEl.innerHTML = `
        <div class="export-stats-row">
            <span class="export-stats-label">Notes totales</span>
            <span class="export-stats-value">${stats.totalNotes}</span>
        </div>
        <div class="export-stats-row">
            <span class="export-stats-label">Notes actives</span>
            <span class="export-stats-value">${stats.activeNotes}</span>
        </div>
        <div class="export-stats-row">
            <span class="export-stats-label">Non synchronisées</span>
            <span class="export-stats-value" style="color: var(--warning)">${stats.unsyncedNotes}</span>
        </div>
        <div class="export-stats-row">
            <span class="export-stats-label">Archivées</span>
            <span class="export-stats-value">${stats.archivedNotes}</span>
        </div>
    `;

    modal.classList.remove('hidden');
    document.body.classList.add('modal-open');
}

function closeExportModal() {
    const modal = document.getElementById('export-modal');
    if (modal) {
        modal.classList.add('hidden');
        document.body.classList.remove('modal-open');
    }
}

async function exportNotes(format) {
    try {
        const allNotes = await notesDB.getAllNotes('all');

        if (allNotes.length === 0) {
            showToast('Aucune note à exporter', 'warning');
            return;
        }

        const timestamp = new Date().toISOString().split('T')[0];
        let content, filename, mimeType;

        if (format === 'json') {
            content = JSON.stringify({
                exported_at: new Date().toISOString(),
                device_id: window.syncManager?.deviceId,
                total_notes: allNotes.length,
                notes: allNotes
            }, null, 2);
            filename = `ogmit-notes-${timestamp}.json`;
            mimeType = 'application/json';
        } else if (format === 'csv') {
            const headers = [
                'id', 'operator', 'camera', 'content', 'rating',
                'time_of_day', 'location_tags', 'other_operators',
                'latitude', 'longitude', 'day', 'created_at', 'synced', 'archived'
            ];

            const rows = allNotes.map(note => {
                return headers.map(h => {
                    let value = note[h];
                    if (Array.isArray(value)) value = value.join(';');
                    if (value === null || value === undefined) value = '';
                    if (typeof value === 'string' && (value.includes(',') || value.includes('"') || value.includes('\n'))) {
                        value = '"' + value.replace(/"/g, '""') + '"';
                    }
                    return value;
                }).join(',');
            });

            content = headers.join(',') + '\n' + rows.join('\n');
            filename = `ogmit-notes-${timestamp}.csv`;
            mimeType = 'text/csv';
        }

        // Créer et télécharger le fichier
        const blob = new Blob([content], { type: mimeType });
        const url = URL.createObjectURL(blob);

        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);

        showToast(`${allNotes.length} notes exportées en ${format.toUpperCase()}`, 'success');
        closeExportModal();

    } catch (error) {
        console.error('[App] Export error:', error);
        showToast('Erreur lors de l\'export', 'error');
    }
}

// ============================================
// UTILITAIRES
// ============================================

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatDate(isoString) {
    if (!isoString) return '';
    const date = new Date(isoString);
    return date.toLocaleDateString('fr-FR', {
        day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'
    });
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3000);
}

// ============================================
// EXPORTS GLOBAUX
// ============================================

window.refreshNotesList = refreshNotesList;
window.showToast = showToast;
window.showNoteForm = showNoteForm;
window.hideNoteForm = hideNoteForm;
window.showSettingsModal = showSettingsModal;
window.closeSettingsModal = closeSettingsModal;
window.saveSettings = saveSettings;
window.showExportModal = showExportModal;
window.closeExportModal = closeExportModal;
window.exportNotes = exportNotes;
