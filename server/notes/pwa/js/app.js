/**
 * O-GMIT Notes - Application principale
 * =====================================
 */

// État de l'application
let currentNote = null;
let selectedImages = [];

// ============================================================
// Initialisation
// ============================================================

document.addEventListener('DOMContentLoaded', async () => {
    // Vérifier iOS non installé
    checkIOSInstallation();

    // Charger les préférences
    await loadPreferences();

    // Afficher les notes
    await refreshNotesList();

    // Event listeners
    setupEventListeners();

    // Mettre à jour le statut
    updateOnlineStatus();
});

function setupEventListeners() {
    // Bouton nouvelle note
    document.getElementById('btn-new-note').addEventListener('click', showNoteForm);

    // Bouton retour
    document.getElementById('btn-back').addEventListener('click', hideNoteForm);

    // Formulaire de note
    document.getElementById('note-form').addEventListener('submit', handleNoteSubmit);

    // Bouton sync manuel
    document.getElementById('btn-sync').addEventListener('click', () => {
        if (window.syncManager) {
            window.syncManager.processQueue();
        }
    });

    // Suppression de note
    document.getElementById('btn-delete-note').addEventListener('click', handleDeleteNote);

    // Images
    document.getElementById('note-images').addEventListener('change', handleImageSelect);
}

// ============================================================
// Gestion des Notes
// ============================================================

async function refreshNotesList() {
    const notes = await getAllNotes();
    const container = document.getElementById('notes-container');
    const emptyState = document.getElementById('empty-state');

    container.innerHTML = '';

    if (notes.length === 0) {
        emptyState.classList.remove('hidden');
        return;
    }

    emptyState.classList.add('hidden');

    for (const note of notes) {
        const card = createNoteCard(note);
        container.appendChild(card);
    }
}

function createNoteCard(note) {
    const card = document.createElement('div');
    card.className = `note-card ${note.synced ? 'synced' : 'pending'} ${note.conflict ? 'conflict' : ''}`;
    card.onclick = () => editNote(note.id);

    const statusIcon = note.conflict ? '⚠️' : (note.synced ? '✓' : '⏳');

    card.innerHTML = `
        <div class="note-card-header">
            <div class="note-card-meta">
                ${note.operator ? `<span class="note-meta-tag">👤 ${note.operator}</span>` : ''}
                ${note.camera ? `<span class="note-meta-tag">🎥 ${note.camera}</span>` : ''}
                ${note.scene ? `<span class="note-meta-tag">🎬 ${note.scene}</span>` : ''}
            </div>
            <span class="sync-icon">${statusIcon}</span>
        </div>
        <div class="note-card-content">${escapeHtml(note.content)}</div>
        <div class="note-card-footer">
            <span>${formatDate(note.updated_at)}</span>
            <span>${note.day || ''}</span>
        </div>
    `;

    return card;
}

function showNoteForm(noteToEdit = null) {
    document.getElementById('notes-list-section').classList.add('hidden');
    document.getElementById('note-form-section').classList.remove('hidden');

    const form = document.getElementById('note-form');
    form.reset();
    selectedImages = [];
    document.getElementById('images-preview').innerHTML = '';

    if (noteToEdit) {
        // Mode édition
        document.getElementById('form-title').textContent = 'Modifier la Note';
        document.getElementById('btn-delete-note').classList.remove('hidden');
        document.getElementById('note-id').value = noteToEdit.id;
        document.getElementById('note-content').value = noteToEdit.content;
        document.getElementById('note-operator').value = noteToEdit.operator || '';
        document.getElementById('note-camera').value = noteToEdit.camera || '';
        document.getElementById('note-scene').value = noteToEdit.scene || '';
        document.getElementById('note-shot').value = noteToEdit.shot || '';
        document.getElementById('note-day').value = noteToEdit.day || '';
        currentNote = noteToEdit;
    } else {
        // Mode création
        document.getElementById('form-title').textContent = 'Nouvelle Note';
        document.getElementById('btn-delete-note').classList.add('hidden');
        document.getElementById('note-id').value = '';
        currentNote = null;

        // Pré-remplir avec les dernières valeurs
        const lastOperator = localStorage.getItem('last_operator');
        const lastCamera = localStorage.getItem('last_camera');
        if (lastOperator) document.getElementById('note-operator').value = lastOperator;
        if (lastCamera) document.getElementById('note-camera').value = lastCamera;

        // Date du jour
        document.getElementById('note-day').value = new Date().toISOString().split('T')[0];
    }
}

function hideNoteForm() {
    document.getElementById('notes-list-section').classList.remove('hidden');
    document.getElementById('note-form-section').classList.add('hidden');
    currentNote = null;
    refreshNotesList();
}

async function editNote(id) {
    const note = await getNoteById(id);
    if (note) {
        if (note.conflict) {
            // Si en conflit, afficher le modal
            showConflictModal(note);
        } else {
            showNoteForm(note);
        }
    }
}

async function handleNoteSubmit(e) {
    e.preventDefault();

    const noteData = {
        id: document.getElementById('note-id').value || null,
        content: document.getElementById('note-content').value,
        operator: document.getElementById('note-operator').value,
        camera: document.getElementById('note-camera').value || null,
        scene: document.getElementById('note-scene').value || null,
        shot: document.getElementById('note-shot').value || null,
        day: document.getElementById('note-day').value || null,
        version: currentNote ? currentNote.version : 0,
        images: selectedImages
    };

    // Sauvegarder les dernières valeurs
    localStorage.setItem('last_operator', noteData.operator);
    if (noteData.camera) localStorage.setItem('last_camera', noteData.camera);

    try {
        await saveNote(noteData);
        showToast('Note sauvegardée', 'success');
        hideNoteForm();
    } catch (error) {
        console.error('Erreur sauvegarde:', error);
        showToast('Erreur de sauvegarde', 'error');
    }
}

async function handleDeleteNote() {
    if (!currentNote) return;

    if (confirm('Supprimer cette note ?')) {
        try {
            await deleteNote(currentNote.id);
            showToast('Note supprimée', 'success');
            hideNoteForm();
        } catch (error) {
            console.error('Erreur suppression:', error);
            showToast('Erreur de suppression', 'error');
        }
    }
}

// ============================================================
// Gestion des Images
// ============================================================

async function handleImageSelect(e) {
    const files = Array.from(e.target.files);
    const preview = document.getElementById('images-preview');

    for (const file of files) {
        try {
            // Compresser l'image
            const compressed = await compressImage(file);

            // Créer l'aperçu
            const item = document.createElement('div');
            item.className = 'image-preview-item';

            const img = document.createElement('img');
            img.src = URL.createObjectURL(compressed);

            const removeBtn = document.createElement('button');
            removeBtn.className = 'remove';
            removeBtn.textContent = '×';
            removeBtn.onclick = (e) => {
                e.stopPropagation();
                item.remove();
                const idx = selectedImages.indexOf(compressed);
                if (idx > -1) selectedImages.splice(idx, 1);
            };

            item.appendChild(img);
            item.appendChild(removeBtn);
            preview.appendChild(item);

            selectedImages.push(compressed);
        } catch (error) {
            console.error('Erreur compression image:', error);
        }
    }

    // Reset input pour permettre de resélectionner
    e.target.value = '';
}

async function compressImage(file) {
    const MAX_WIDTH = 1920;
    const MAX_HEIGHT = 1080;
    const QUALITY = 0.8;

    return new Promise((resolve, reject) => {
        const img = new Image();
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');

        img.onload = () => {
            let { width, height } = img;

            if (width > MAX_WIDTH) {
                height = (height * MAX_WIDTH) / width;
                width = MAX_WIDTH;
            }
            if (height > MAX_HEIGHT) {
                width = (width * MAX_HEIGHT) / height;
                height = MAX_HEIGHT;
            }

            canvas.width = width;
            canvas.height = height;
            ctx.drawImage(img, 0, 0, width, height);

            canvas.toBlob(
                (blob) => resolve(blob),
                'image/jpeg',
                QUALITY
            );

            URL.revokeObjectURL(img.src);
        };

        img.onerror = reject;
        img.src = URL.createObjectURL(file);
    });
}

// ============================================================
// Gestion des Conflits
// ============================================================

function showConflictModal(note) {
    const modal = document.getElementById('conflict-modal');
    modal.classList.remove('hidden');

    document.getElementById('local-content').textContent = note.content;
    document.getElementById('server-content').textContent =
        note.server_version ? note.server_version.content : '(Non disponible)';

    window.currentConflictNote = note;
}

function hideConflictModal() {
    document.getElementById('conflict-modal').classList.add('hidden');
    window.currentConflictNote = null;
}

async function resolveConflict(keepVersion) {
    if (!window.currentConflictNote) return;

    try {
        await resolveNoteConflict(window.currentConflictNote.id, keepVersion);
        showToast('Conflit résolu', 'success');
        hideConflictModal();
        refreshNotesList();
    } catch (error) {
        console.error('Erreur résolution conflit:', error);
        showToast('Erreur de résolution', 'error');
    }
}

// ============================================================
// iOS Installation
// ============================================================

function checkIOSInstallation() {
    const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
    const isSafari = /Safari/.test(navigator.userAgent) && !/Chrome/.test(navigator.userAgent);
    const isStandalone = window.matchMedia('(display-mode: standalone)').matches
                         || window.navigator.standalone === true;

    if (isIOS && isSafari && !isStandalone) {
        // Vérifier si déjà dismissé
        const dismissed = localStorage.getItem('ios_install_dismissed');
        if (!dismissed) {
            document.getElementById('ios-install-prompt').classList.remove('hidden');
        }
    }
}

function dismissInstallPrompt() {
    document.getElementById('ios-install-prompt').classList.add('hidden');
    localStorage.setItem('ios_install_dismissed', 'true');
}

// ============================================================
// Utilitaires
// ============================================================

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;

    container.appendChild(toast);

    setTimeout(() => {
        toast.remove();
    }, 3000);
}

function updateOnlineStatus() {
    if (window.syncManager) {
        window.syncManager.updateStatus(navigator.onLine ? 'online' : 'offline');
    }
}

function formatDate(isoString) {
    if (!isoString) return '';
    const date = new Date(isoString);
    return date.toLocaleDateString('fr-FR', {
        day: '2-digit',
        month: '2-digit',
        hour: '2-digit',
        minute: '2-digit'
    });
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

async function loadPreferences() {
    // Charger les préférences utilisateur
}
