/**
 * O-GMIT Notes - Capacitor Plugins Initialization
 * ================================================
 * Initialisation des plugins Capacitor natifs
 */

import { Geolocation } from '@capacitor/geolocation';
import { Network } from '@capacitor/network';
import { App as CapApp } from '@capacitor/app';
import { StatusBar, Style } from '@capacitor/status-bar';
import { SplashScreen } from '@capacitor/splash-screen';

/**
 * Configuration GPS
 */
export const GPS = {
    watchId: null,
    isActive: false,

    /**
     * Demande les permissions GPS
     */
    async requestPermissions() {
        try {
            const status = await Geolocation.checkPermissions();
            if (status.location !== 'granted') {
                const result = await Geolocation.requestPermissions();
                return result.location === 'granted';
            }
            return true;
        } catch (error) {
            console.error('[GPS] Permission error:', error);
            return false;
        }
    },

    /**
     * Démarre la capture GPS
     */
    async start(onPosition, onError) {
        if (this.isActive || this.watchId !== null) {
            console.log('[GPS] Already active');
            return;
        }

        const hasPermission = await this.requestPermissions();
        if (!hasPermission) {
            if (onError) onError({ message: 'Permission GPS refusée' });
            return;
        }

        console.log('[GPS] Starting capture...');
        this.isActive = true;

        try {
            this.watchId = await Geolocation.watchPosition(
                {
                    enableHighAccuracy: true,
                    timeout: 15000,
                    maximumAge: 30000
                },
                (position, err) => {
                    if (err) {
                        console.log('[GPS] Error:', err);
                        if (onError) onError(err);
                        return;
                    }
                    if (position && onPosition) {
                        onPosition({
                            latitude: position.coords.latitude,
                            longitude: position.coords.longitude,
                            accuracy: position.coords.accuracy
                        });
                    }
                }
            );
        } catch (error) {
            console.error('[GPS] Watch error:', error);
            this.isActive = false;
            if (onError) onError(error);
        }
    },

    /**
     * Arrête la capture GPS
     */
    async stop() {
        if (this.watchId !== null) {
            console.log('[GPS] Stopping capture...');
            await Geolocation.clearWatch({ id: this.watchId });
            this.watchId = null;
            this.isActive = false;
        }
    },

    /**
     * Obtient la position actuelle (one-shot)
     */
    async getCurrentPosition() {
        try {
            const position = await Geolocation.getCurrentPosition({
                enableHighAccuracy: true,
                timeout: 10000
            });
            return {
                latitude: position.coords.latitude,
                longitude: position.coords.longitude,
                accuracy: position.coords.accuracy
            };
        } catch (error) {
            console.error('[GPS] getCurrentPosition error:', error);
            return null;
        }
    }
};

/**
 * Gestionnaire réseau
 */
export const NetworkManager = {
    isOnline: true,
    listeners: [],

    /**
     * Initialise le monitoring réseau
     */
    async init() {
        const status = await Network.getStatus();
        this.isOnline = status.connected;
        console.log('[Network] Initial status:', this.isOnline ? 'online' : 'offline');

        Network.addListener('networkStatusChange', (status) => {
            this.isOnline = status.connected;
            console.log('[Network] Status changed:', this.isOnline ? 'online' : 'offline');
            this.notifyListeners();
        });
    },

    /**
     * Ajoute un listener pour les changements de réseau
     */
    addListener(callback) {
        this.listeners.push(callback);
    },

    /**
     * Notifie tous les listeners
     */
    notifyListeners() {
        this.listeners.forEach(cb => cb(this.isOnline));
    },

    /**
     * Vérifie si on est en ligne
     */
    getStatus() {
        return this.isOnline;
    }
};

/**
 * Gestionnaire de l'application
 */
export const AppManager = {
    /**
     * Initialise les listeners de l'app
     */
    async init() {
        // Configuration de la status bar
        try {
            await StatusBar.setStyle({ style: Style.Dark });
            await StatusBar.setBackgroundColor({ color: '#1a1a2e' });
        } catch (e) {
            // Status bar not available (web)
            console.log('[App] StatusBar not available');
        }

        // Cache le splash screen
        try {
            await SplashScreen.hide();
        } catch (e) {
            console.log('[App] SplashScreen not available');
        }

        // Listener pour le bouton back Android
        CapApp.addListener('backButton', ({ canGoBack }) => {
            const formSection = document.getElementById('note-form-section');
            if (formSection && !formSection.classList.contains('hidden')) {
                // Si on est sur le formulaire, retour à la liste
                if (typeof window.hideNoteForm === 'function') {
                    window.hideNoteForm();
                }
            } else if (!canGoBack) {
                // Sinon, confirmer la sortie
                CapApp.exitApp();
            }
        });

        // Listener pour pause/resume de l'app
        CapApp.addListener('appStateChange', ({ isActive }) => {
            console.log('[App] State changed:', isActive ? 'active' : 'inactive');
            if (!isActive) {
                // App en arrière-plan - arrêter GPS
                GPS.stop();
            }
        });

        console.log('[App] Manager initialized');
    }
};

/**
 * Initialisation globale des plugins
 */
export async function initializePlugins() {
    console.log('[Plugins] Initializing...');

    await NetworkManager.init();
    await AppManager.init();

    console.log('[Plugins] Ready');
}

// Export global pour accès depuis le HTML
window.CapacitorPlugins = {
    GPS,
    NetworkManager,
    AppManager,
    initializePlugins
};
