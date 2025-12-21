/**
 * O-GMIT PWA - Wake Lock Module
 * Module: wakelock.js
 * Version: 13.2.0
 *
 * Empêche la mise en veille du mobile pendant les transferts.
 *
 * Stratégie:
 * 1. Screen Wake Lock API (standard W3C) - Chrome Android, Safari iOS 16.4+
 * 2. Fallback NoSleep.js pattern - vidéo invisible en boucle
 *
 * Référence: https://developer.mozilla.org/en-US/docs/Web/API/Screen_Wake_Lock_API
 */

// ============================================================
// CONFIGURATION
// ============================================================

const WAKELOCK_STORAGE_KEY = 'ogmit_wakelock_enabled';
const WAKELOCK_DEFAULT = true; // Activé par défaut

// ============================================================
// ÉTAT
// ============================================================

let wakeLockSentinel = null;
let noSleepVideo = null;
let isWakeLockEnabled = true;
let isWakeLockActive = false;

// ============================================================
// DÉTECTION DES CAPACITÉS
// ============================================================

/**
 * Vérifie si l'API Screen Wake Lock est supportée
 */
function hasNativeWakeLock() {
    return 'wakeLock' in navigator;
}

/**
 * Vérifie si on peut utiliser le fallback vidéo (mobile)
 */
function canUseVideoFallback() {
    // Le fallback vidéo fonctionne sur la plupart des navigateurs mobiles
    return /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
}

// ============================================================
// INITIALISATION
// ============================================================

/**
 * Initialise le module Wake Lock.
 * Charge la préférence utilisateur depuis localStorage.
 */
function initWakeLock() {
    // Charger la préférence utilisateur
    const stored = localStorage.getItem(WAKELOCK_STORAGE_KEY);
    if (stored !== null) {
        isWakeLockEnabled = stored === 'true';
    } else {
        isWakeLockEnabled = WAKELOCK_DEFAULT;
    }

    // Mettre à jour l'UI si le toggle existe
    updateWakeLockToggleUI();

    // Log des capacités
    const capabilities = [];
    if (hasNativeWakeLock()) capabilities.push('Wake Lock API');
    if (canUseVideoFallback()) capabilities.push('Video fallback');

    console.log(`[WakeLock] Init - enabled=${isWakeLockEnabled}, capabilities=[${capabilities.join(', ')}]`);

    // Écouter les changements de visibilité pour réacquérir le wake lock
    document.addEventListener('visibilitychange', handleVisibilityChange);
}

/**
 * Gère le retour au premier plan - réacquiert le wake lock si nécessaire
 */
async function handleVisibilityChange() {
    if (document.visibilityState === 'visible' && isWakeLockActive && isWakeLockEnabled) {
        console.log('[WakeLock] Page visible - réacquisition...');
        await acquireWakeLock();
    }
}

// ============================================================
// ACTIVATION / DÉSACTIVATION
// ============================================================

/**
 * Active le wake lock (empêche la mise en veille).
 * À appeler au début d'un transfert.
 */
async function enableWakeLock() {
    if (!isWakeLockEnabled) {
        console.log('[WakeLock] Désactivé par l\'utilisateur');
        return false;
    }

    isWakeLockActive = true;
    return await acquireWakeLock();
}

/**
 * Acquiert effectivement le wake lock
 */
async function acquireWakeLock() {
    // Essayer l'API native d'abord
    if (hasNativeWakeLock()) {
        try {
            wakeLockSentinel = await navigator.wakeLock.request('screen');

            wakeLockSentinel.addEventListener('release', () => {
                console.log('[WakeLock] Wake lock libéré (système)');
            });

            console.log('[WakeLock] Wake Lock API activé');
            return true;
        } catch (err) {
            console.warn('[WakeLock] Wake Lock API échoué:', err.message);
            // Continuer vers le fallback
        }
    }

    // Fallback: vidéo invisible en boucle
    if (canUseVideoFallback()) {
        return enableNoSleepFallback();
    }

    console.log('[WakeLock] Aucune méthode disponible');
    return false;
}

/**
 * Désactive le wake lock.
 * À appeler à la fin d'un transfert (succès, erreur ou annulation).
 */
async function disableWakeLock() {
    isWakeLockActive = false;

    // Libérer l'API native
    if (wakeLockSentinel) {
        try {
            await wakeLockSentinel.release();
            console.log('[WakeLock] Wake Lock API désactivé');
        } catch (err) {
            console.warn('[WakeLock] Erreur libération:', err.message);
        }
        wakeLockSentinel = null;
    }

    // Désactiver le fallback vidéo
    if (noSleepVideo) {
        disableNoSleepFallback();
    }
}

// ============================================================
// FALLBACK NOSLEEP.JS PATTERN
// ============================================================

/**
 * Active le fallback vidéo (pattern NoSleep.js).
 * Joue une vidéo transparente en boucle pour empêcher la veille.
 */
function enableNoSleepFallback() {
    try {
        if (!noSleepVideo) {
            noSleepVideo = document.createElement('video');
            noSleepVideo.setAttribute('playsinline', '');
            noSleepVideo.setAttribute('muted', '');
            noSleepVideo.setAttribute('loop', '');
            noSleepVideo.style.cssText = `
                position: fixed;
                top: -9999px;
                left: -9999px;
                width: 1px;
                height: 1px;
                opacity: 0;
                pointer-events: none;
            `;

            // Vidéo minimale base64 (1x1 pixel transparent WebM)
            // Source: https://github.com/nicola/nicola.github.io/blob/master/nosleep.js
            noSleepVideo.src = 'data:video/webm;base64,GkXfo59ChoEBQveBAULygQRC84EIQoKEd2VibUKHgQRChYECGFOAZwEAAAAAAAHTEU2bdLpNu4tTq4QVSalmU6yBoU27i1OrhBZUrmtTrIHGTbuMU6uEElTDZ1OssQAPTbuMU6uEHFO7a1OsggESTbuMU6uEHFO7a1OsggETTbuMU6uEElTDZ1OsQhVJqWLhAQAAAAAAAG1BhVJqBSf/AQAAAAAAARQ=';

            document.body.appendChild(noSleepVideo);
        }

        noSleepVideo.play()
            .then(() => console.log('[WakeLock] Fallback vidéo activé'))
            .catch(err => console.warn('[WakeLock] Fallback vidéo échoué:', err.message));

        return true;
    } catch (err) {
        console.warn('[WakeLock] Erreur création fallback:', err.message);
        return false;
    }
}

/**
 * Désactive le fallback vidéo
 */
function disableNoSleepFallback() {
    if (noSleepVideo) {
        noSleepVideo.pause();
        noSleepVideo.remove();
        noSleepVideo = null;
        console.log('[WakeLock] Fallback vidéo désactivé');
    }
}

// ============================================================
// PRÉFÉRENCE UTILISATEUR
// ============================================================

/**
 * Active/désactive la préférence wake lock.
 * @param {boolean} enabled - Nouvelle valeur
 */
function setWakeLockPreference(enabled) {
    isWakeLockEnabled = enabled;
    localStorage.setItem(WAKELOCK_STORAGE_KEY, String(enabled));

    console.log(`[WakeLock] Préférence mise à jour: ${enabled}`);

    // Si un transfert est en cours, appliquer immédiatement
    if (OGMIT.uploadState?.isUploading) {
        if (enabled && !isWakeLockActive) {
            enableWakeLock();
        } else if (!enabled && isWakeLockActive) {
            disableWakeLock();
        }
    }

    updateWakeLockToggleUI();
}

/**
 * Bascule la préférence wake lock
 */
function toggleWakeLockPreference() {
    setWakeLockPreference(!isWakeLockEnabled);
}

/**
 * Retourne l'état actuel de la préférence
 */
function getWakeLockPreference() {
    return isWakeLockEnabled;
}

/**
 * Retourne si le wake lock est actuellement actif
 */
function getWakeLockActive() {
    return isWakeLockActive;
}

// ============================================================
// UI
// ============================================================

/**
 * Met à jour l'affichage du toggle dans l'UI
 */
function updateWakeLockToggleUI() {
    const toggle = document.getElementById('wakeLockToggle');
    const label = document.getElementById('wakeLockLabel');
    const indicator = document.getElementById('wakeLockIndicator');

    if (toggle) {
        toggle.checked = isWakeLockEnabled;
    }

    if (label) {
        label.textContent = isWakeLockEnabled ? t('wakelock.enabled') : t('wakelock.disabled');
    }

    if (indicator) {
        indicator.className = `wakelock-indicator ${isWakeLockEnabled ? 'active' : ''}`;
    }
}

// ============================================================
// EXPORTS
// ============================================================

window.OGMIT = window.OGMIT || {};
Object.assign(window.OGMIT, {
    // Initialisation
    initWakeLock,

    // Contrôle
    enableWakeLock,
    disableWakeLock,

    // Préférences
    setWakeLockPreference,
    toggleWakeLockPreference,
    getWakeLockPreference,
    getWakeLockActive,

    // Détection
    hasNativeWakeLock,
    canUseVideoFallback,

    // UI
    updateWakeLockToggleUI
});
