/**
 * O-GMIT Notes - Application PWA
 * ==============================
 * Interface mobile-first optimisée pour usage à une main
 *
 * v1.2.0 - Configuration serveur avec fallback
 * - Modal de configuration au 1er lancement
 * - Bouton Settings dans le header
 * - Opérateur et caméra par défaut
 */

// Configuration par défaut (fallback si API indisponible)
const DEFAULT_CONFIG = {
    operators: ['REMI', 'SANDRO', 'JULES', 'ABDELGHANI', 'JAVIER', 'TOM', 'SYLVAIN', 'ETIENNE', 'SEB', 'BENOIT'],
    cameras: ['FX3', 'FX6', 'A7S3', 'Ronin4D', 'A7M4', 'A7M3', 'A6700', 'OsmoAction5', 'OsmoAction4', 'OsmoAction3', 'Mavic3Pro', 'Mavic2Pro'],
    location_tags: ['désert', 'dunes', 'piste', 'route', 'mer', 'plage', 'montagne', 'ville', 'bivouac', 'forêt'],
    time_of_day: ['lever-soleil', 'matin', 'midi', 'apres-midi', 'soir', 'coucher-soleil']
};

let appConfig = { ...DEFAULT_CONFIG };
let currentNote = null;
let currentFilter = 'pending';
let gpsWatchId = null;
let isGPSActive = false;
let defaultOperator = null;
let defaultCamera = null;

// ============================================
// INITIALISATION
// ============================================

document.addEventListener('DOMContentLoaded', async () => {
    console.log('[App] Initializing...');

    // Setup cleanup handlers FIRST
    setupCleanupHandlers();

    // Charger la config depuis l'API (si en ligne)
    await loadConfig();

    // Initialiser l'UI
    initOperatorSelect();
    initCameraSelect();
    initOtherOperatorsButtons();
    initStarRating();
    initCompetitorInput();
    initEventListeners();

    // Charger les préférences par défaut
    await loadDefaultPreferences();

    // Afficher les notes
    await refreshNotesList();

    // Vérifier si la configuration serveur est faite
    await checkServerConfiguration();

    // Vérifier iOS install prompt
    checkIOSInstallPrompt();

    // Vérifier iOS warning banner (rappel éviction 7 jours)
    checkIOSWarningBanner();

    // GPS désactivé pour l'instant
    // if (document.visibilityState === 'visible') {
    //     startGPSCapture();
    // }

    console.log('[App] Ready');
});

/**
 * Vérifie si la configuration serveur est faite, sinon affiche le modal
 */
async function checkServerConfiguration() {
    // Attendre que syncManager soit initialisé
    await new Promise(resolve => setTimeout(resolve, 100));

    if (!window.syncManager?.checkConfigured()) {
        console.log('[App] Server not configured, showing config modal');
        showConfigModal(true); // true = premier lancement
    }
}

/**
 * Charge les préférences par défaut (opérateur, caméra)
 */
async function loadDefaultPreferences() {
    try {
        defaultOperator = await notesDB.getPreference('default_operator');
        defaultCamera = await notesDB.getPreference('default_camera');
        console.log('[App] Default preferences loaded:', { defaultOperator, defaultCamera });
    } catch (e) {
        console.log('[App] Could not load default preferences');
    }
}

/**
 * Setup cleanup handlers pour éviter les fuites de ressources
 */
function setupCleanupHandlers() {
    // Cleanup quand la page est fermée/quittée
    window.addEventListener('beforeunload', cleanup);
    window.addEventListener('pagehide', cleanup);

    // Pause GPS quand l'onglet devient invisible
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden') {
            stopGPSCapture();
        } else if (document.visibilityState === 'visible') {
            // GPS désactivé pour l'instant
            // const formSection = document.getElementById('note-form-section');
            // if (formSection && !formSection.classList.contains('hidden')) {
            //     startGPSCapture();
            // }
        }
    });
}

/**
 * Cleanup global - appelé avant fermeture de page
 */
function cleanup() {
    console.log('[App] Cleanup...');
    stopGPSCapture();
}

/**
 * Charge la configuration depuis l'API
 */
async function loadConfig() {
    if (!navigator.onLine) return;

    try {
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 3000);

        const response = await fetch('/api/config', { 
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

function initOperatorSelect() {
    const select = document.getElementById('operator-select');
    select.innerHTML = '<option value="">Cadreur</option>';

    appConfig.operators.forEach(op => {
        const option = document.createElement('option');
        option.value = op;
        option.textContent = op;
        select.appendChild(option);
    });

    // Listener pour mettre à jour la liste "autres cadreurs" quand on change d'opérateur
    select.addEventListener('change', (e) => {
        const selectedOperator = e.target.value;
        updateOtherOperatorsButtons(selectedOperator);
        window.syncManager?.setOperator(selectedOperator);
    });
}

function initCameraSelect() {
    const select = document.getElementById('camera-select');
    select.innerHTML = '<option value="">Caméra</option>';

    appConfig.cameras.forEach(cam => {
        const option = document.createElement('option');
        option.value = cam;
        option.textContent = cam;
        select.appendChild(option);
    });
}

function initOtherOperatorsButtons() {
    updateOtherOperatorsButtons('');
}

/**
 * Met à jour la liste des "autres cadreurs" en excluant l'opérateur principal
 */
function updateOtherOperatorsButtons(excludeOperator) {
    const container = document.getElementById('other-operators-buttons');
    container.innerHTML = '';

    appConfig.operators.forEach(op => {
        // Exclure l'opérateur principal sélectionné
        if (op === excludeOperator) return;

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

/**
 * Initialise le champ de saisie des numéros de concurrent
 * Auto-tag quand l'utilisateur tape 2 chiffres
 */
function initCompetitorInput() {
    const input = document.getElementById('competitor-input');
    if (!input) return;

    input.addEventListener('input', (e) => {
        let value = e.target.value.replace(/\D/g, ''); // Garder que les chiffres

        // Si on a 2 chiffres ou plus, créer un tag
        if (value.length >= 2) {
            const number = value.substring(0, 2); // Prendre les 2 premiers chiffres
            addCompetitorTag(number);
            e.target.value = ''; // Vider le champ
        } else {
            e.target.value = value;
        }
    });

    // Permettre aussi d'ajouter avec Enter (pour nombres à 3 chiffres)
    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            const value = input.value.replace(/\D/g, '');
            if (value.length >= 1) {
                addCompetitorTag(value);
                input.value = '';
            }
        }
    });
}

/**
 * Ajoute un tag de numéro de concurrent
 */
function addCompetitorTag(number) {
    const container = document.getElementById('competitor-tags');
    const hiddenInput = document.getElementById('note-competitors');

    // Récupérer les numéros existants
    let competitors = [];
    try {
        competitors = JSON.parse(hiddenInput.value || '[]');
    } catch (e) {
        competitors = [];
    }

    // Éviter les doublons
    if (competitors.includes(number)) {
        return;
    }

    // Ajouter au tableau
    competitors.push(number);
    hiddenInput.value = JSON.stringify(competitors);

    // Créer l'élément tag
    const tag = document.createElement('span');
    tag.className = 'competitor-tag';
    tag.dataset.number = number;
    tag.innerHTML = `
        <span class="tag-number">#${number}</span>
        <button type="button" class="tag-remove" aria-label="Supprimer">×</button>
    `;

    // Handler pour supprimer le tag
    tag.querySelector('.tag-remove').onclick = () => removeCompetitorTag(number);

    container.appendChild(tag);
}

/**
 * Supprime un tag de numéro de concurrent
 */
function removeCompetitorTag(number) {
    const container = document.getElementById('competitor-tags');
    const hiddenInput = document.getElementById('note-competitors');

    // Retirer du tableau
    let competitors = [];
    try {
        competitors = JSON.parse(hiddenInput.value || '[]');
    } catch (e) {
        competitors = [];
    }
    competitors = competitors.filter(n => n !== number);
    hiddenInput.value = JSON.stringify(competitors);

    // Retirer l'élément du DOM
    const tag = container.querySelector(`.competitor-tag[data-number="${number}"]`);
    if (tag) tag.remove();
}

/**
 * Efface tous les tags de concurrent
 */
function clearCompetitorTags() {
    const container = document.getElementById('competitor-tags');
    const hiddenInput = document.getElementById('note-competitors');
    const input = document.getElementById('competitor-input');

    if (container) container.innerHTML = '';
    if (hiddenInput) hiddenInput.value = '[]';
    if (input) input.value = '';
}

/**
 * Définit les tags de concurrent depuis un tableau
 */
function setCompetitorTags(competitors) {
    clearCompetitorTags();
    if (Array.isArray(competitors)) {
        competitors.forEach(num => addCompetitorTag(num));
    }
}

/**
 * Pré-remplit le champ heure avec l'heure actuelle
 */
function setCurrentTime() {
    const timeInput = document.getElementById('note-time');
    if (!timeInput) return;

    const now = new Date();
    const hours = String(now.getHours()).padStart(2, '0');
    const minutes = String(now.getMinutes()).padStart(2, '0');
    timeInput.value = `${hours}:${minutes}`;
}

// ============================================
// SÉLECTIONS
// ============================================

function selectOperator(operator) {
    const select = document.getElementById('operator-select');
    if (select) select.value = operator || '';

    // Mettre à jour la liste des autres cadreurs
    updateOtherOperatorsButtons(operator);

    window.syncManager?.setOperator(operator);
}

function selectCamera(camera) {
    const select = document.getElementById('camera-select');
    if (select) select.value = camera || '';
}

function setRating(value) {
    document.getElementById('note-rating').value = value;

    document.querySelectorAll('#rating-stars .star').forEach(star => {
        const starValue = parseInt(star.dataset.value);
        star.classList.toggle('active', starValue <= value);
    });
}

function toggleOtherOperator(operator) {
    const btn = document.querySelector(`#other-operators-buttons .operator-btn[data-value="${operator}"]`);
    if (btn && !btn.classList.contains('disabled')) {
        btn.classList.toggle('selected');
    }
}

// ============================================
// COLLECTE DES DONNÉES DU FORMULAIRE
// ============================================

function getFormData() {
    const operator = document.getElementById('operator-select').value || '';
    const camera = document.getElementById('camera-select').value || null;
    const rating = parseInt(document.getElementById('note-rating').value) || 0;
    const time = document.getElementById('note-time').value || null;

    // Récupérer les numéros de concurrent
    let competitors = [];
    try {
        competitors = JSON.parse(document.getElementById('note-competitors').value || '[]');
    } catch (e) {
        competitors = [];
    }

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
        time,
        competitors,
        other_operators,
        day: new Date().toISOString().split('T')[0]
    };
}

// ============================================
// GPS - AVEC CLEANUP PROPER
// ============================================

/**
 * Démarre la capture GPS
 */
function startGPSCapture() {
    if (isGPSActive || gpsWatchId !== null) {
        console.log('[GPS] Already active, skipping');
        return;
    }

    if (!('geolocation' in navigator)) {
        updateGPSStatus('GPS non disponible', 'error');
        return;
    }

    console.log('[GPS] Starting capture...');
    updateGPSStatus('GPS: Recherche...', '');
    isGPSActive = true;

    gpsWatchId = navigator.geolocation.watchPosition(
        (position) => {
            document.getElementById('note-latitude').value = position.coords.latitude;
            document.getElementById('note-longitude').value = position.coords.longitude;
            document.getElementById('note-gps-accuracy').value = position.coords.accuracy;

            const accuracy = Math.round(position.coords.accuracy);
            updateGPSStatus(`GPS: ±${accuracy}m`, 'active');
        },
        (error) => {
            console.log('[GPS] Error:', error.message);
            updateGPSStatus('GPS: Indisponible', 'error');
        },
        {
            enableHighAccuracy: true,
            timeout: 15000,
            maximumAge: 30000  // Cache position for 30s to reduce battery drain
        }
    );
}

/**
 * Arrête la capture GPS - CRITIQUE pour éviter les fuites
 */
function stopGPSCapture() {
    if (gpsWatchId !== null) {
        console.log('[GPS] Stopping capture...');
        navigator.geolocation.clearWatch(gpsWatchId);
        gpsWatchId = null;
        isGPSActive = false;
        updateGPSStatus('GPS: Arrêté', '');
    }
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
    document.getElementById('btn-new-note').addEventListener('click', () => {
        showNoteForm();
    });

    document.getElementById('btn-back').addEventListener('click', () => {
        hideNoteForm();
    });

    document.getElementById('btn-sync').addEventListener('click', () => {
        performSync();
    });

    document.getElementById('btn-settings').addEventListener('click', () => {
        showConfigModal(false);
    });

    document.getElementById('note-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        await saveCurrentNote();
    });

    document.getElementById('config-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        await saveConfig();
    });

    document.getElementById('btn-delete-note').addEventListener('click', async () => {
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
        if (note.time) document.getElementById('note-time').value = note.time;
        if (note.competitors) setCompetitorTags(note.competitors);
        if (note.other_operators) note.other_operators.forEach(op => toggleOtherOperator(op));

        document.getElementById('btn-delete-note').classList.remove('hidden');
    } else {
        document.getElementById('header-title').textContent = 'Nouvelle note';
        document.getElementById('btn-delete-note').classList.add('hidden');

        // Pré-sélectionner l'opérateur (priorité: syncManager > default)
        const savedOperator = window.syncManager?.operator || defaultOperator;
        if (savedOperator) selectOperator(savedOperator);

        // Pré-sélectionner la caméra par défaut
        if (defaultCamera) selectCamera(defaultCamera);

        // Pré-remplir avec l'heure actuelle
        setCurrentTime();
    }

    document.getElementById('notes-list-section').classList.add('hidden');
    document.getElementById('note-form-section').classList.remove('hidden');
    document.getElementById('btn-new-note').classList.add('hidden');
    document.getElementById('btn-back').classList.remove('hidden');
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

    // Reset les selects
    document.getElementById('operator-select').value = '';
    document.getElementById('camera-select').value = '';

    // Reset l'heure (sera pré-remplie après)
    document.getElementById('note-time').value = '';

    // Reset les tags de concurrent
    clearCompetitorTags();

    // Reset les boutons
    document.querySelectorAll('.operator-btn').forEach(btn => btn.classList.remove('selected'));
    document.querySelectorAll('.star').forEach(btn => btn.classList.remove('active'));

    // Réinitialiser la liste des autres cadreurs
    updateOtherOperatorsButtons('');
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

    // Afficher l'heure si disponible
    const timeDisplay = note.time ? `🕐 ${note.time}` : '';

    // Afficher les numéros de concurrent
    const competitorTags = note.competitors?.length
        ? note.competitors.map(n => `#${n}`).join(' ')
        : '';

    card.innerHTML = `
        <div class="note-card-header">
            <div class="note-card-meta">
                <span class="note-meta-tag">${note.operator || '?'}</span>
                ${note.camera ? `<span class="note-meta-tag">${note.camera}</span>` : ''}
                ${timeDisplay ? `<span class="note-meta-tag">${timeDisplay}</span>` : ''}
            </div>
            <span class="note-card-stars">${stars}</span>
        </div>
        ${competitorTags ? `<div class="note-card-competitors">${competitorTags}</div>` : ''}
        <div class="note-card-content">${escapeHtml(note.content) || '<em>Pas de description</em>'}</div>
        <div class="note-card-footer">
            <span>${formatDate(note.created_at)}</span>
            <span>${note.synced ? '✓ Sync' : 'En attente'}</span>
        </div>
    `;

    card.onclick = () => showNoteForm(note);
    return card;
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
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3000);
}

// ============================================
// iOS INSTALL PROMPT
// ============================================

function checkIOSInstallPrompt() {
    const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
    const isStandalone = window.matchMedia('(display-mode: standalone)').matches;
    const hasShown = localStorage.getItem('ios-prompt-shown');

    if (isIOS && !isStandalone && !hasShown) {
        setTimeout(() => {
            document.getElementById('ios-install-prompt').classList.remove('hidden');
        }, 5000);
    }
}

function dismissInstallPrompt() {
    document.getElementById('ios-install-prompt').classList.add('hidden');
    localStorage.setItem('ios-prompt-shown', 'true');
}

// ============================================
// iOS WARNING BANNER
// ============================================

/**
 * Affiche le bandeau d'avertissement iOS si nécessaire
 */
function checkIOSWarningBanner() {
    const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
    const isStandalone = window.matchMedia('(display-mode: standalone)').matches;
    const hasBeenDismissed = localStorage.getItem('ios-warning-dismissed');
    const lastDismissed = localStorage.getItem('ios-warning-dismissed-date');

    // Réafficher l'avertissement tous les 7 jours
    const shouldReshow = lastDismissed &&
        (Date.now() - parseInt(lastDismissed)) > 7 * 24 * 60 * 60 * 1000;

    if (isIOS && !isStandalone && (!hasBeenDismissed || shouldReshow)) {
        document.getElementById('ios-warning-banner').classList.remove('hidden');
    }
}

/**
 * Ferme le bandeau d'avertissement iOS
 */
function dismissIOSWarning() {
    document.getElementById('ios-warning-banner').classList.add('hidden');
    localStorage.setItem('ios-warning-dismissed', 'true');
    localStorage.setItem('ios-warning-dismissed-date', Date.now().toString());
}

// ============================================
// EXPORT MODAL
// ============================================

/**
 * Affiche le modal d'export avec statistiques
 */
async function showExportModal() {
    const modal = document.getElementById('export-modal');
    const statsEl = document.getElementById('export-stats');

    // Récupérer les stats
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

/**
 * Ferme le modal d'export
 */
function closeExportModal() {
    document.getElementById('export-modal').classList.add('hidden');
    document.body.classList.remove('modal-open');
}

/**
 * Exporte les notes dans le format spécifié
 */
async function exportNotes(format) {
    try {
        // Récupérer toutes les notes (y compris archivées)
        const allNotes = await db.notes.toArray();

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
            // En-têtes CSV
            const headers = [
                'id', 'operator', 'camera', 'content', 'rating',
                'time_of_day', 'location_tags', 'other_operators',
                'latitude', 'longitude', 'day', 'created_at', 'synced', 'archived'
            ];

            // Lignes de données
            const rows = allNotes.map(note => {
                return headers.map(h => {
                    let value = note[h];
                    if (Array.isArray(value)) value = value.join(';');
                    if (value === null || value === undefined) value = '';
                    // Échapper les guillemets et virgules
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
// CONFIGURATION MODAL
// ============================================

/**
 * Affiche le modal de configuration
 * @param {boolean} isFirstLaunch - true si c'est le premier lancement (masque le bouton Annuler)
 */
function showConfigModal(isFirstLaunch = false) {
    const modal = document.getElementById('config-modal');
    const cancelBtn = document.getElementById('btn-config-cancel');
    const serverIpGroup = document.getElementById('config-server-ip-group');
    const httpsNotice = document.getElementById('config-https-notice');

    // Remplir les selects avec les opérateurs et caméras
    populateConfigSelects();

    // Pré-remplir avec les valeurs actuelles
    const serverUrl = window.syncManager?.serverUrl || '';
    const apiToken = window.syncManager?.apiToken || '';

    // Détecter le mode HTTPS
    const isHttps = window.location.protocol === 'https:';

    if (isHttps) {
        // En HTTPS, masquer le champ IP et afficher la notice
        if (serverIpGroup) serverIpGroup.classList.add('hidden');
        if (httpsNotice) httpsNotice.classList.remove('hidden');
    } else {
        // En HTTP, afficher le champ IP normalement
        if (serverIpGroup) serverIpGroup.classList.remove('hidden');
        if (httpsNotice) httpsNotice.classList.add('hidden');

        // Extraire l'IP de l'URL stockée (ex: "http://192.168.1.200:8030" -> "192.168.1.200")
        let serverIp = '192.168.1.1'; // valeur par défaut
        if (serverUrl) {
            try {
                const url = new URL(serverUrl);
                serverIp = url.hostname;
            } catch (e) {
                // Si l'URL n'est pas valide, garder la valeur par défaut
            }
        }
        document.getElementById('config-server-ip').value = serverIp;
    }

    document.getElementById('config-api-token').value = apiToken;
    document.getElementById('config-default-operator').value = defaultOperator || '';
    document.getElementById('config-default-camera').value = defaultCamera || '';

    // Masquer le bouton Annuler si c'est le premier lancement
    if (isFirstLaunch) {
        cancelBtn.classList.add('hidden');
    } else {
        cancelBtn.classList.remove('hidden');
    }

    // Cacher le statut
    const statusEl = document.getElementById('config-status');
    statusEl.classList.add('hidden');

    modal.classList.remove('hidden');
    document.body.classList.add('modal-open');
}

/**
 * Ferme le modal de configuration
 */
function closeConfigModal() {
    const modal = document.getElementById('config-modal');
    modal.classList.add('hidden');
    document.body.classList.remove('modal-open');
}

/**
 * Remplit les selects du modal de configuration
 */
function populateConfigSelects() {
    const operatorSelect = document.getElementById('config-default-operator');
    const cameraSelect = document.getElementById('config-default-camera');

    // Vider et remplir opérateurs
    operatorSelect.innerHTML = '<option value="">-- Aucun --</option>';
    appConfig.operators.forEach(op => {
        const option = document.createElement('option');
        option.value = op;
        option.textContent = op;
        operatorSelect.appendChild(option);
    });

    // Vider et remplir caméras
    cameraSelect.innerHTML = '<option value="">-- Aucune --</option>';
    appConfig.cameras.forEach(cam => {
        const option = document.createElement('option');
        option.value = cam;
        option.textContent = cam;
        cameraSelect.appendChild(option);
    });
}

/**
 * Affiche le statut dans le modal de configuration
 */
function showConfigStatus(message, isSuccess) {
    const statusEl = document.getElementById('config-status');
    const iconEl = statusEl.querySelector('.config-status-icon');
    const textEl = statusEl.querySelector('.config-status-text');

    iconEl.textContent = isSuccess ? '✓' : '✗';
    iconEl.style.color = isSuccess ? 'var(--success)' : 'var(--danger)';
    textEl.textContent = message;

    statusEl.classList.remove('hidden');
}

/**
 * Sauvegarde la configuration
 */
async function saveConfig() {
    const apiToken = document.getElementById('config-api-token').value.trim();
    const newDefaultOperator = document.getElementById('config-default-operator').value;
    const newDefaultCamera = document.getElementById('config-default-camera').value;

    // Détecter le mode HTTPS
    const isHttps = window.location.protocol === 'https:';

    let serverUrl;

    if (isHttps) {
        // En HTTPS, utiliser automatiquement le même domaine
        serverUrl = window.location.origin;
        console.log('[Config] HTTPS mode - using same origin:', serverUrl);
    } else {
        // En HTTP, valider et utiliser l'IP configurée
        const serverIp = document.getElementById('config-server-ip').value.trim();

        // Validation de l'IP
        if (!serverIp) {
            showConfigStatus('Adresse IP requise', false);
            return;
        }

        // Vérifier le format de l'IP (simple validation)
        const ipPattern = /^(\d{1,3}\.){3}\d{1,3}$/;
        if (!ipPattern.test(serverIp)) {
            showConfigStatus('Format IP invalide (ex: 192.168.1.1)', false);
            return;
        }

        // Construire l'URL complète (HTTP + port 8030)
        serverUrl = `http://${serverIp}:8030`;
    }

    if (!apiToken) {
        showConfigStatus('Token API requis', false);
        return;
    }

    // Afficher le statut de test
    showConfigStatus('Test de connexion...', true);

    // Tester la connexion au serveur
    const isReachable = await window.syncManager.testServerConnection(serverUrl);

    if (!isReachable) {
        if (isHttps) {
            showConfigStatus('Serveur non accessible. Vérifiez votre connexion.', false);
            // On sauvegarde quand même pour permettre l'utilisation offline
        } else {
            // Essayer le fallback silencieusement (HTTP uniquement)
            const fallbackReachable = await window.syncManager.testServerConnection('http://192.168.1.1:8030');
            if (fallbackReachable) {
                showConfigStatus('Serveur configuré non accessible, mais fallback OK', true);
            } else {
                showConfigStatus('Serveur non accessible. Vérifiez l\'IP et le WiFi.', false);
                // On sauvegarde quand même pour permettre l'utilisation offline
            }
        }
    }

    // Sauvegarder la configuration
    try {
        await window.syncManager.setServerUrl(serverUrl);
        await window.syncManager.setApiToken(apiToken);

        // Sauvegarder les préférences par défaut
        await notesDB.savePreference('default_operator', newDefaultOperator || null);
        await notesDB.savePreference('default_camera', newDefaultCamera || null);

        // Mettre à jour les variables locales
        defaultOperator = newDefaultOperator || null;
        defaultCamera = newDefaultCamera || null;

        // Si opérateur par défaut, le définir aussi comme opérateur actuel
        if (newDefaultOperator) {
            await window.syncManager.setOperator(newDefaultOperator);
        }

        console.log('[App] Configuration saved');
        showConfigStatus('Configuration enregistrée', true);

        // Fermer le modal après un court délai
        setTimeout(() => {
            closeConfigModal();
            showToast('Configuration enregistrée', 'success');
        }, 1000);

    } catch (error) {
        console.error('[App] Config save error:', error);
        showConfigStatus('Erreur lors de la sauvegarde', false);
    }
}

// Export pour accès global
window.refreshNotesList = refreshNotesList;
window.showToast = showToast;
window.dismissInstallPrompt = dismissInstallPrompt;
window.dismissIOSWarning = dismissIOSWarning;
window.showExportModal = showExportModal;
window.closeExportModal = closeExportModal;
window.exportNotes = exportNotes;
window.cleanup = cleanup;
window.showConfigModal = showConfigModal;
window.closeConfigModal = closeConfigModal;
