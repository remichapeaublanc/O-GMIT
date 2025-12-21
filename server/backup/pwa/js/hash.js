/**
 * O-GMIT PWA - Hash & Manifest
 * Module: hash.js
 *
 * Contient:
 * - Calcul du quick hash (premier + dernier Mo)
 * - Calcul du manifest rapide
 * - Signature de carte
 * - Filtrage des fichiers système
 */

// ============================================================
// FILTRAGE DES FICHIERS SYSTÈME
// ============================================================

/**
 * Vérifie si un fichier doit être ignoré (fichier système).
 * @param {string} filePath - Chemin du fichier
 * @returns {boolean} - true si le fichier doit être ignoré
 */
function shouldIgnoreFile(filePath) {
    const fileName = filePath.split('/').pop();

    // Fichiers explicitement ignorés
    if (OGMIT.IGNORED_FILES.includes(fileName)) return true;

    // Fichiers MHL JSON (manifestes générés)
    if (fileName.endsWith('.mhl.json')) return true;

    // Préfixes ignorés (fichiers cachés, resource forks)
    for (const prefix of OGMIT.IGNORED_PREFIXES) {
        if (fileName.startsWith(prefix)) return true;
    }

    // Dossiers ignorés
    const pathParts = filePath.split('/');
    for (const dir of pathParts.slice(0, -1)) {
        if (OGMIT.IGNORED_DIRS.includes(dir)) return true;
        if (dir.startsWith('.')) return true;  // Dossiers cachés
    }

    return false;
}

// ============================================================
// CALCUL DU QUICK HASH
// ============================================================

/**
 * Calcule le hash rapide d'un fichier (premier Mo + dernier Mo).
 * Compatible avec l'agent macOS _generate_quick_manifest().
 *
 * @param {File} file - Fichier à hasher
 * @param {string} filePath - Chemin du fichier (pour virtual_sig)
 * @returns {Promise<string>} - Hash hexadécimal
 */
async function computeFileHashQuick(file, filePath) {
    // v12.4: CORRECTION IMP-01 - S'assurer que xxhash est initialisé
    await OGMIT.ensureXXHashReady();

    const { QUICK_HASH_THRESHOLD, QUICK_HASH_SAMPLE_SIZE, xxhashInstance } = OGMIT;

    // v12.3.2: Petits fichiers: signature virtuelle (taille + nom de fichier uniquement)
    // Le chemin complet est trop variable entre agents (PWA inclut le dossier racine,
    // l'agent macOS non). Le nom de fichier seul est plus stable et suffisant
    // car le seuil de 1% protège contre les faux positifs système.
    if (file.size < QUICK_HASH_THRESHOLD) {
        const hasher = xxhashInstance.create64();
        const fileName = filePath.split('/').pop();  // Extraire uniquement le nom
        const sigData = `${file.size}_${fileName}`;
        hasher.update(new TextEncoder().encode(sigData));
        // v12.3.4: padStart(16, '0') pour préserver les zéros de tête (compatibilité Python hexdigest)
        return `small_${hasher.digest().toString(16).padStart(16, '0')}`;
    }

    // Vérifier que xxhash est initialisé
    if (!xxhashInstance || typeof xxhashInstance.create64 !== 'function') {
        throw new Error('xxhash non initialisé. Rechargez la page.');
    }

    try {
        const hasher = xxhashInstance.create64();

        // Premier Mo
        const firstChunk = file.slice(0, QUICK_HASH_SAMPLE_SIZE);
        const firstBuffer = await firstChunk.arrayBuffer();
        hasher.update(new Uint8Array(firstBuffer));

        // Dernier Mo (si fichier assez grand)
        if (file.size > QUICK_HASH_SAMPLE_SIZE) {
            const lastStart = Math.max(0, file.size - QUICK_HASH_SAMPLE_SIZE);
            const lastChunk = file.slice(lastStart, file.size);
            const lastBuffer = await lastChunk.arrayBuffer();
            hasher.update(new Uint8Array(lastBuffer));
        }

        const digest = hasher.digest();
        if (!digest) {
            throw new Error('Hash digest retourne null');
        }
        // v12.3.4: padStart(16, '0') pour préserver les zéros de tête (compatibilité Python hexdigest)
        return digest.toString(16).padStart(16, '0');

    } catch (error) {
        console.error(`Erreur hash rapide ${file.name}:`, error);
        throw new Error(`Erreur calcul hash pour ${file.name}: ${error.message}`);
    }
}

/**
 * Calcule le quick hash pour un seul fichier.
 * Utilisé par repairCorruptedFiles() pour recalculer le manifest.
 */
async function computeQuickHashForFile(file) {
    // v12.4: CORRECTION IMP-01 - S'assurer que xxhash est initialisé
    await OGMIT.ensureXXHashReady();

    const { QUICK_HASH_SAMPLE_SIZE, QUICK_HASH_THRESHOLD, xxhashInstance } = OGMIT;

    // v12.3.2: Petits fichiers: signature virtuelle (taille + nom)
    // Harmonisé avec computeFileHashQuick() et l'agent macOS
    if (file.size < QUICK_HASH_THRESHOLD) {
        const hasher = xxhashInstance.create64();
        const fileName = file.name;  // File.name = nom du fichier uniquement
        const sigData = `${file.size}_${fileName}`;
        hasher.update(new TextEncoder().encode(sigData));
        // v12.3.4: padStart(16, '0') pour préserver les zéros de tête
        return `small_${hasher.digest().toString(16).padStart(16, '0')}`;
    }

    const hasher = xxhashInstance.create64();

    // Premier Mo
    const firstChunk = file.slice(0, QUICK_HASH_SAMPLE_SIZE);
    const firstData = new Uint8Array(await firstChunk.arrayBuffer());
    hasher.update(firstData);

    // Dernier Mo
    const lastChunk = file.slice(-QUICK_HASH_SAMPLE_SIZE);
    const lastData = new Uint8Array(await lastChunk.arrayBuffer());
    hasher.update(lastData);

    // v12.3.4: padStart(16, '0') pour préserver les zéros de tête
    return hasher.digest().toString(16).padStart(16, '0');
}

// ============================================================
// CALCUL DU MANIFEST RAPIDE
// ============================================================

/**
 * Calcule le manifest rapide de tous les fichiers sélectionnés.
 * Utilisé pour la détection de doublons et l'identification de carte.
 *
 * @returns {Promise<Array>} - Liste [{path, size, quick_hash, mtime}]
 */
async function computeQuickManifest() {
    const { uploadState } = OGMIT;
    const manifest = [];

    for (const file of uploadState.files) {
        const filePath = file.webkitRelativePath || file.name;

        // Ignorer les fichiers système
        if (shouldIgnoreFile(filePath)) {
            continue;
        }

        // Ignorer les fichiers vides (souvent des fichiers système/metadata)
        if (file.size === 0) {
            console.log(`Fichier vide ignoré: ${filePath}`);
            continue;
        }

        const quickHash = await computeFileHashQuick(file, filePath);
        manifest.push({
            path: filePath,
            size: file.size,
            quick_hash: quickHash,
            mtime: file.lastModified / 1000  // Timestamp en secondes
        });
    }

    return manifest;
}

// ============================================================
// SIGNATURE DE CARTE
// ============================================================

/**
 * Calcule la signature unique d'une carte.
 * Compatible avec card_registry.compute_card_signature().
 *
 * @param {Array} quickManifest - Manifest rapide des fichiers
 * @returns {Promise<string>} - Signature SHA256 ou xxhash fallback
 */
async function computeCardSignature(quickManifest) {
    // v12.4: CORRECTION IMP-01 - S'assurer que xxhash est initialisé (pour fallback HTTP)
    await OGMIT.ensureXXHashReady();

    // Trier les fichiers par chemin pour signature déterministe
    const sortedFiles = quickManifest.slice().sort((a, b) => a.path.localeCompare(b.path));
    const signatureParts = sortedFiles.map(f => `${f.path}|${f.size}|${f.quick_hash}`);
    const signatureString = signatureParts.join('\n');

    // Essayer SHA256 (disponible en HTTPS ou localhost)
    if (window.crypto && window.crypto.subtle) {
        try {
            const buffer = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(signatureString));
            return Array.from(new Uint8Array(buffer))
                .map(b => b.toString(16).padStart(2, '0'))
                .join('');
        } catch (error) {
            console.warn('crypto.subtle.digest échoué, fallback xxhash:', error);
        }
    }

    // Fallback HTTP: utiliser xxhash
    console.log('Mode HTTP: utilisation xxhash pour signature carte');
    const { xxhashInstance } = OGMIT;
    if (!xxhashInstance) {
        throw new Error('xxhash non initialisé pour calculer la signature');
    }
    const hasher = xxhashInstance.create64();
    hasher.update(new TextEncoder().encode(signatureString));
    // v12.3.4: padStart(16, '0') pour préserver les zéros de tête
    return hasher.digest().toString(16).padStart(16, '0');
}

// ============================================================
// IDENTIFICATION DE CARTE
// ============================================================

/**
 * Gère le résultat de l'identification de carte.
 * Affiche les modals appropriés et retourne le choix utilisateur.
 *
 * @param {Object} result - Résultat de /api/cards/identify
 * @param {Array} quickManifest - Manifest rapide
 * @returns {Promise<string>} - 'CONTINUE', 'CANCEL', 'DELTA', 'FORCE', 'RESUME'
 */
async function handleCardIdentification(result, quickManifest) {
    const status = result.status;
    const { uploadState, showDecisionModal } = OGMIT;

    if (status === 'NEW') {
        console.log('Nouvelle carte détectée');
        return 'CONTINUE';
    }

    if (status === 'EXACT_MATCH') {
        console.log('Doublon exact détecté:', result);
        const count = result.existing_files_count || quickManifest.length;

        return await showDecisionModal({
            icon: '⚠️',
            title: t('modal.exactMatch.title'),
            message: t('modal.exactMatch.message', {count: count}),
            buttons: [
                { label: t('btn.cancel'), value: 'CANCEL', primary: false },
                { label: t('btn.newCopy'), value: 'FORCE', primary: true }
            ]
        });
    }

    if (status === 'PARTIAL_MATCH') {
        const newCount = result.new_files_count || 0;
        const existingCount = result.existing_files_count || 0;

        if (result.prompt_required) {
            console.log('PARTIAL_MATCH avec prompt:', result);

            return await showDecisionModal({
                icon: '📁',
                title: t('modal.partialMatch.title'),
                message: t('modal.partialMatch.message', {existing: existingCount, new: newCount}),
                existingCount: existingCount,
                newCount: newCount,
                buttons: [
                    { label: t('btn.cancel'), value: 'CANCEL', primary: false },
                    { label: t('btn.copyAll'), value: 'FORCE', primary: false },
                    { label: t('btn.newFiles', {count: newCount}), value: 'DELTA', primary: true, recommended: true }
                ]
            });
        } else {
            // DELTA automatique (peu de nouveaux fichiers)
            console.log(`Mode DELTA automatique: ${newCount} nouveaux fichiers`);
            return 'DELTA';
        }
    }

    if (status === 'RESUMABLE') {
        console.log('RESUMABLE détecté:', result);

        const previousJob = result.previous_card || result.failed_job || {};
        const progress = previousJob.progress || 0;
        const jobId = previousJob.job_id;
        const uploadId = previousJob.upload_id;

        const choice = await showDecisionModal({
            icon: '🔄',
            title: t('modal.resumable.title'),
            message: t('modal.resumable.message', {progress: progress}),
            buttons: [
                { label: t('btn.cancel'), value: 'CANCEL', primary: false },
                { label: t('btn.restart'), value: 'FORCE', primary: false },
                { label: t('btn.resume'), value: 'RESUME', primary: true, recommended: true }
            ]
        });

        // Si RESUME, configurer l'état pour reprise
        if (choice === 'RESUME' && jobId) {
            console.log(`[PWA] 🔄 Configuration reprise: job_id=${jobId}, upload_id=${uploadId}, progress=${progress}%`);
            uploadState.isResuming = true;
            uploadState.jobId = jobId;
            uploadState.uploadId = uploadId;
            return 'RESUME';
        }

        return choice;
    }

    // Cas inconnu, on continue comme nouvelle carte (sécurité)
    console.warn('Status inconnu:', status);
    return 'CONTINUE';
}

// Exporter pour les autres modules
window.OGMIT = window.OGMIT || {};
Object.assign(window.OGMIT, {
    shouldIgnoreFile,
    computeFileHashQuick,
    computeQuickHashForFile,
    computeQuickManifest,
    computeCardSignature,
    handleCardIdentification
});
