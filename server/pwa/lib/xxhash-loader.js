/**
 * xxhash-wasm Loader
 * Charge xxhash-wasm ESM et l'expose globalement pour la PWA
 *
 * Ce loader:
 * 1. Charge le module xxhash-wasm ESM local
 * 2. L'expose comme window.xxhash (pour config.js initXXHash)
 * 3. Initialise window.OGMIT si pas encore fait
 * 4. Signale la fin du chargement via window.OGMIT.xxhashLoaded
 */

// Initialiser OGMIT immédiatement (synchrone)
window.OGMIT = window.OGMIT || {};
window.OGMIT.xxhashLoaded = false;
window.OGMIT.xxhashLoadError = null;

// Charger xxhash de manière asynchrone
(async function() {
    try {
        // Charger le module ESM
        const module = await import('./xxhash-wasm.esm.js');

        // Exposer la fonction factory globalement
        // xxhash-wasm exporte une fonction par défaut qu'il faut appeler pour obtenir l'instance
        window.xxhash = module.default;

        // Signaler que le chargement est terminé
        window.OGMIT.xxhashLoaded = true;
        console.log('✓ xxhash-wasm chargé localement');

    } catch (error) {
        console.error('✗ Erreur chargement xxhash-wasm:', error);
        // Marquer l'erreur pour que app.js puisse la détecter
        window.OGMIT.xxhashLoadError = error;
    }
})();
