/**
 * O-GMIT PWA - UI Functions
 * Module: ui.js
 *
 * Contient:
 * - Navigation entre sections
 * - Affichage des messages de status
 * - Fonctions de formatage (bytes, time)
 * - Modals et dialogs
 * - Gestion du drop zone
 */

// ============================================================
// NAVIGATION ENTRE SECTIONS
// ============================================================

function showSection(sectionId) {
    // Cacher toutes les sections
    document.querySelectorAll('.config-section').forEach(section => {
        section.classList.remove('active');
    });

    // Afficher la section demandée
    const targetSection = document.getElementById(sectionId);
    if (targetSection) {
        targetSection.classList.add('active');
    }
}

function goToConfig() {
    showSection('configSection');
}

// ============================================================
// MESSAGES DE STATUS
// ============================================================

function showStatus(message, type = 'info') {
    const statusEl = document.getElementById('statusMessage');
    if (!statusEl) return;

    statusEl.textContent = message;
    statusEl.className = `status-message ${type}`;
    statusEl.style.display = 'block';

    // v13.2.1: Auto-hide intelligent selon le type de message
    // Durées adaptées: success=5s, info=8s, warning=10s, error=60s
    const autoHideDelays = {
        success: 5000,
        info: 8000,
        warning: 10000,
        error: 60000
    };

    const delay = autoHideDelays[type] || 8000;

    setTimeout(() => {
        // Ne cacher que si le message n'a pas changé entre-temps
        if (statusEl.textContent === message) {
            statusEl.style.display = 'none';
        }
    }, delay);
}

function hideStatus() {
    const statusEl = document.getElementById('statusMessage');
    if (statusEl) {
        statusEl.style.display = 'none';
    }
}

// ============================================================
// FONCTIONS DE FORMATAGE
// ============================================================

function formatBytes(bytes) {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

function formatTime(seconds) {
    if (!isFinite(seconds) || seconds < 0) return '--:--';

    const hrs = Math.floor(seconds / 3600);
    const mins = Math.floor((seconds % 3600) / 60);
    const secs = Math.floor(seconds % 60);

    if (hrs > 0) {
        return `${hrs}h ${mins.toString().padStart(2, '0')}m`;
    }
    return `${mins}:${secs.toString().padStart(2, '0')}`;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

/**
 * v14.1: Nettoie un chemin relatif pour supprimer tout chemin système absolu.
 * Protège contre les fuites de chemins locaux (Mac, Windows, Linux).
 * Fix: Erreur upload dossier avec chemin "/Users/.../Downloads/file.jpg"
 * @param {string} path - Chemin à nettoyer
 * @returns {string} - Chemin relatif propre
 */
function sanitizeRelativePath(path) {
    if (!path) return path;

    // Détecter les chemins absolus système
    // Mac/Linux: /Users/..., /home/..., /Volumes/...
    // Windows: C:\..., D:\...
    const absolutePatterns = [
        /^\/Users\/[^/]+\//,           // Mac: /Users/username/...
        /^\/home\/[^/]+\//,            // Linux: /home/username/...
        /^\/Volumes\/[^/]+\//,         // Mac volumes: /Volumes/DATA/...
        /^\/private\//,                // Mac: /private/var/...
        /^\/var\//,                    // Unix: /var/...
        /^\/tmp\//,                    // Unix: /tmp/...
        /^[A-Z]:\\/i,                  // Windows: C:\...
        /^\\\\[^\\]+\\/                // UNC: \\server\...
    ];

    for (const pattern of absolutePatterns) {
        if (pattern.test(path)) {
            // Extraire uniquement le nom de fichier ou les derniers composants
            const parts = path.split(/[\/\\]/).filter(p => p);
            // Garder maximum les 3 derniers composants (ex: "DCIM/PRIVATE/file.mp4")
            const keepParts = parts.slice(-Math.min(parts.length, 3));
            const cleanPath = keepParts.join('/');
            console.warn(`[PWA] Chemin absolu détecté et nettoyé: "${path}" → "${cleanPath}"`);
            return cleanPath;
        }
    }

    return path;
}

// ============================================================
// LOADING OVERLAY
// ============================================================

function showLoading(message = null) {
    const overlay = document.getElementById('loadingOverlay');
    if (overlay) {
        const textEl = overlay.querySelector('.loading-content > div:last-child');
        if (textEl) textEl.textContent = message || t('loading.default');
        overlay.classList.remove('hidden');
    }
}

function hideLoading() {
    const overlay = document.getElementById('loadingOverlay');
    if (overlay) {
        overlay.classList.add('hidden');
    }
}

// ============================================================
// MODAL DE DÉCISION
// ============================================================

let modalResolver = null;

/**
 * Affiche un modal de décision et retourne une promesse avec le choix utilisateur.
 * @param {Object} options - Configuration du modal
 * @param {string} options.icon - Emoji/icône à afficher
 * @param {string} options.title - Titre du modal
 * @param {string} options.message - Message explicatif
 * @param {number} options.existingCount - Nombre de fichiers existants (optionnel)
 * @param {number} options.newCount - Nombre de nouveaux fichiers (optionnel)
 * @param {Array} options.buttons - Liste des boutons [{label, value, primary, recommended}]
 * @returns {Promise<string>} - Valeur du bouton cliqué
 */
function showDecisionModal(options) {
    return new Promise((resolve) => {
        modalResolver = resolve;

        // Masquer le status message pour éviter confusion
        hideStatus();

        // Configurer le modal
        document.getElementById('modalIcon').textContent = options.icon || '📁';
        document.getElementById('modalTitle').textContent = options.title || 'Choix requis';
        document.getElementById('modalMessage').textContent = options.message || '';

        // Stats (si présentes)
        const statsEl = document.getElementById('modalStats');
        if (options.existingCount !== undefined && options.newCount !== undefined) {
            document.getElementById('modalExisting').textContent = options.existingCount;
            document.getElementById('modalNew').textContent = options.newCount;
            statsEl.style.display = 'flex';
        } else {
            statsEl.style.display = 'none';
        }

        // Générer les boutons
        const buttonsEl = document.getElementById('modalButtons');
        buttonsEl.innerHTML = '';

        options.buttons.forEach((btn) => {
            const button = document.createElement('button');
            button.className = `btn ${btn.primary ? 'btn-primary' : 'btn-secondary'} ${btn.recommended ? 'btn-recommended' : ''}`;
            button.textContent = btn.label;
            button.onclick = () => {
                const resolver = modalResolver;
                hideDecisionModal();
                if (resolver) resolver(btn.value);
            };
            buttonsEl.appendChild(button);
        });

        // Afficher le modal
        document.getElementById('decisionModal').style.display = 'flex';
    });
}

function hideDecisionModal() {
    document.getElementById('decisionModal').style.display = 'none';
    modalResolver = null;
}

/**
 * Affiche une alerte modale simple.
 */
function showAlert(message, icon = '⚠️') {
    return showDecisionModal({
        icon: icon,
        title: t('modal.attention'),
        message: message,
        buttons: [{ label: t('btn.ok'), value: 'ok', primary: true }]
    });
}

// ============================================================
// SECTION CORRUPTED (Erreurs de vérification)
// ============================================================

/**
 * Affiche la section des fichiers corrompus.
 * @param {string} errorMessage - Message d'erreur principal
 * @param {Array} corruptedFiles - Liste des fichiers corrompus (optionnel)
 */
function showCorruptedSection(errorMessage, corruptedFiles = null) {
    showSection('corruptedSection');

    document.getElementById('corruptedMessage').textContent =
        errorMessage || t('corrupted.default');

    // Afficher les détails si disponibles
    const detailsEl = document.getElementById('corruptedDetails');
    if (corruptedFiles && corruptedFiles.length > 0) {
        // SEC CRIT-04: Échapper les chemins/erreurs pour éviter XSS via noms de fichiers malicieux
        detailsEl.innerHTML = corruptedFiles.map(f =>
            `❌ ${escapeHtml(f.path || String(f))} (${escapeHtml(f.error || 'erreur')})`
        ).join('<br>');
        detailsEl.style.display = 'block';

        // Stocker pour le repair
        OGMIT.uploadState.corruptedFiles = corruptedFiles;
    } else {
        detailsEl.style.display = 'none';
    }

    // Afficher info si fichiers source disponibles
    const repairInfo = document.getElementById('repairInfo');
    if (OGMIT.uploadState.files && OGMIT.uploadState.files.length > 0) {
        repairInfo.style.display = 'none';
    } else {
        repairInfo.style.display = 'block';
    }
}

// ============================================================
// DROP ZONE & FILE SELECTION
// ============================================================

let currentImportMode = 'folder';  // 'folder' ou 'files'

function triggerFileInput() {
    // Utiliser OGMIT.currentImportMode qui est mis à jour par app.js
    const mode = OGMIT.currentImportMode || currentImportMode;
    if (mode === 'folder') {
        document.getElementById('folderInput').click();
    } else {
        document.getElementById('filesInput').click();
    }
}

function setupDropZone() {
    const dropZone = document.getElementById('dropZone');
    if (!dropZone) return;

    // Drag & Drop events
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('drag-over');
    });

    dropZone.addEventListener('dragleave', (e) => {
        e.preventDefault();
        dropZone.classList.remove('drag-over');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('drag-over');

        const items = e.dataTransfer.items;
        if (items && items.length > 0) {
            handleDroppedItems(items);
        }
    });

    // File input change events
    document.getElementById('folderInput').addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleSelectedFiles(Array.from(e.target.files));
        }
    });

    document.getElementById('filesInput').addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleSelectedFiles(Array.from(e.target.files));
        }
    });
}

async function handleDroppedItems(items) {
    const files = [];

    for (const item of items) {
        if (item.kind === 'file') {
            const entry = item.webkitGetAsEntry ? item.webkitGetAsEntry() : null;
            if (entry) {
                if (entry.isDirectory) {
                    await readDirectory(entry, files);
                } else {
                    const file = item.getAsFile();
                    if (file) files.push(file);
                }
            } else {
                const file = item.getAsFile();
                if (file) files.push(file);
            }
        }
    }

    if (files.length > 0) {
        handleSelectedFiles(files);
    }
}

async function readDirectory(dirEntry, files, path = '') {
    return new Promise((resolve) => {
        const reader = dirEntry.createReader();
        const currentPath = path ? `${path}/${dirEntry.name}` : dirEntry.name;

        function readEntries() {
            reader.readEntries(async (entries) => {
                if (entries.length === 0) {
                    resolve();
                    return;
                }

                for (const entry of entries) {
                    if (entry.isFile) {
                        const file = await getFileFromEntry(entry, currentPath);
                        if (file) files.push(file);
                    } else if (entry.isDirectory) {
                        await readDirectory(entry, files, currentPath);
                    }
                }

                // Continue reading (directories can have >100 entries)
                readEntries();
            });
        }

        readEntries();
    });
}

function getFileFromEntry(fileEntry, path) {
    return new Promise((resolve) => {
        fileEntry.file((file) => {
            // v14.1: Nettoyer le chemin pour éviter les chemins absolus système
            const cleanPath = sanitizeRelativePath(path);
            // Ajouter le chemin relatif
            Object.defineProperty(file, 'webkitRelativePath', {
                value: `${cleanPath}/${file.name}`,
                writable: false
            });
            resolve(file);
        }, () => resolve(null));
    });
}

function handleSelectedFiles(files) {
    // Filtrer les fichiers système
    const validFiles = files.filter(f => {
        const name = f.name;
        // v14.1: Nettoyer les chemins absolus système qui peuvent fuiter depuis certains navigateurs
        const path = sanitizeRelativePath(f.webkitRelativePath) || f.name;

        // Ignorer fichiers système
        if (OGMIT.IGNORED_FILES.includes(name)) return false;
        for (const prefix of OGMIT.IGNORED_PREFIXES) {
            if (name.startsWith(prefix)) return false;
        }
        // Ignorer dossiers système
        const parts = path.split('/');
        for (const dir of parts.slice(0, -1)) {
            if (OGMIT.IGNORED_DIRS.includes(dir) || dir.startsWith('.')) return false;
        }
        return true;
    });

    if (validFiles.length === 0) {
        showStatus(t('error.noValidFiles'), 'error');
        return;
    }

    // Stocker les fichiers
    OGMIT.uploadState.files = validFiles;
    OGMIT.uploadState.totalBytes = validFiles.reduce((sum, f) => sum + f.size, 0);

    // Mettre à jour l'UI
    updateFileList(validFiles);

    // Activer le bouton d'upload
    document.getElementById('startUploadBtn').disabled = false;
    document.getElementById('clearListBtn').style.display = 'inline-block';
}

function updateFileList(files) {
    const fileListEl = document.getElementById('fileList');
    const fileSummaryEl = document.getElementById('fileSummary');

    // Limiter l'affichage à 20 fichiers
    const displayFiles = files.slice(0, 20);
    const hasMore = files.length > 20;

    fileListEl.innerHTML = displayFiles.map(f => {
        const path = f.webkitRelativePath || f.name;
        return `<div class="file-item">
            <span class="file-name">${escapeHtml(path)}</span>
            <span class="file-size">${formatBytes(f.size)}</span>
        </div>`;
    }).join('');

    if (hasMore) {
        fileListEl.innerHTML += `<div class="file-item more">${t('files.andMore', {count: files.length - 20})}</div>`;
    }

    // Résumé
    fileSummaryEl.textContent = t('files.summary', {count: files.length, size: formatBytes(OGMIT.uploadState.totalBytes)});
}

function clearFileList() {
    OGMIT.uploadState.files = [];
    OGMIT.uploadState.totalBytes = 0;

    document.getElementById('fileList').innerHTML = '';
    document.getElementById('fileSummary').textContent = '';
    document.getElementById('startUploadBtn').disabled = true;
    document.getElementById('clearListBtn').style.display = 'none';

    // Reset inputs
    document.getElementById('folderInput').value = '';
    document.getElementById('filesInput').value = '';
}

// ============================================================
// PROGRESS BAR
// ============================================================

function updateProgressUI() {
    const { uploadState } = OGMIT;
    const progress = (uploadState.uploadedBytes / uploadState.totalBytes) * 100;

    // Calcul vitesse et ETA
    let effectiveStartTime = uploadState.startTime;
    let effectiveBytes = uploadState.uploadedBytes;

    if (uploadState.isResuming && uploadState.resumeStartTime) {
        effectiveStartTime = uploadState.resumeStartTime;
        effectiveBytes = uploadState.uploadedBytes - uploadState.skippedBytes;
    }

    const elapsed = (Date.now() - effectiveStartTime) / 1000;
    const speed = elapsed > 0 ? effectiveBytes / elapsed : 0;
    const remainingBytes = uploadState.totalBytes - uploadState.uploadedBytes;
    const remaining = speed > 0 ? remainingBytes / speed : 0;

    // Stocker la vitesse pour transmission au dashboard
    uploadState.currentSpeed = speed;

    // Mettre à jour l'UI
    document.getElementById('progressBar').style.width = `${progress}%`;
    document.getElementById('progressBar').textContent = `${Math.round(progress)}%`;
    document.getElementById('statFiles').textContent =
        `${uploadState.currentFileIndex + 1}/${uploadState.files.length}`;
    document.getElementById('statSpeed').textContent = `${formatBytes(speed)}/s`;
    document.getElementById('statEta').textContent = formatTime(remaining);
}

// ============================================================
// ADMIN MESSAGES (Banners persistants)
// ============================================================

function showPersistentAdminMessage(message) {
    let adminBanner = document.getElementById('adminMessageBanner');
    if (!adminBanner) {
        adminBanner = document.createElement('div');
        adminBanner.id = 'adminMessageBanner';
        adminBanner.style.cssText = `
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            background: linear-gradient(135deg, #ffc107 0%, #e0a800 100%);
            color: #212529;
            padding: 12px 20px;
            text-align: center;
            font-weight: 600;
            z-index: 9999;
            box-shadow: 0 2px 10px rgba(255, 193, 7, 0.4);
        `;
        document.body.prepend(adminBanner);
        document.body.style.paddingTop = '50px';
    }
    // SEC: textContent pour éviter XSS
    adminBanner.textContent = '⚠️ ' + message;
    adminBanner.style.display = 'block';
}

function hidePersistentAdminMessage() {
    const adminBanner = document.getElementById('adminMessageBanner');
    if (adminBanner) {
        adminBanner.style.display = 'none';
        const blockedBanner = document.getElementById('blockedBanner');
        if (!blockedBanner || blockedBanner.style.display === 'none') {
            document.body.style.paddingTop = '0';
        }
    }
}

function showBlockedUI() {
    let blockedBanner = document.getElementById('blockedBanner');
    if (!blockedBanner) {
        blockedBanner = document.createElement('div');
        blockedBanner.id = 'blockedBanner';
        blockedBanner.className = 'admin-banner';
        document.body.prepend(blockedBanner);
        document.body.style.paddingTop = '50px';
    }
    blockedBanner.textContent = t('error.blocked');
    blockedBanner.style.display = 'block';
}

function hideBlockedUI() {
    const blockedBanner = document.getElementById('blockedBanner');
    if (blockedBanner) {
        blockedBanner.style.display = 'none';
        document.body.style.paddingTop = '0';
    }
}

// ============================================================
// INITIALISATION
// ============================================================

document.addEventListener('DOMContentLoaded', () => {
    setupDropZone();
});

// Exporter pour les autres modules
window.OGMIT = window.OGMIT || {};
Object.assign(window.OGMIT, {
    // Navigation
    showSection,
    goToConfig,

    // Status
    showStatus,
    hideStatus,

    // Formatage
    formatBytes,
    formatTime,
    escapeHtml,
    sanitizeRelativePath,  // v14.1: Nettoyage chemins absolus

    // Loading
    showLoading,
    hideLoading,

    // Modals
    showDecisionModal,
    hideDecisionModal,
    showAlert,
    showCorruptedSection,

    // Files
    triggerFileInput,
    handleSelectedFiles,
    handleDroppedItems,  // v11.5.1: Export manquant
    updateFileList,
    clearFileList,
    get currentImportMode() { return currentImportMode; },
    set currentImportMode(v) { currentImportMode = v; },

    // Progress
    updateProgressUI,

    // Admin messages
    showPersistentAdminMessage,
    hidePersistentAdminMessage,
    showBlockedUI,
    hideBlockedUI
});
