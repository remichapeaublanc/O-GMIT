/**
 * Hook SSE pour O-GMIT Dashboard v11.3
 *
 * Ce hook gère la connexion SSE au serveur pour recevoir les événements en temps réel.
 * Il remplace le polling HTTP toutes les 2s par une connexion SSE persistante.
 *
 * Avantages:
 * - Latence ~50ms au lieu de 2000ms
 * - Moins de requêtes HTTP (économie de bande passante)
 * - Mises à jour instantanées des progressions et statuts
 *
 * SEC D-01: Utilise un token SSE éphémère au lieu du vrai token dans l'URL
 */
import { useEffect, useRef, useCallback, useState } from 'react';
import { getApiToken, getSSEToken } from '../services/api';

// Types d'événements SSE
export type SSEEventType =
  | 'job_created'
  | 'job_updated'
  | 'job_deleted'
  | 'job_progress'
  | 'agent_connected'
  | 'agent_disconnected'
  | 'state_sync'
  | 'ping'
  | 'admin_event';  // BLOC-01: refresh après block/unblock

export interface SSEEvent {
  type: SSEEventType;
  data: Record<string, unknown>;
  timestamp: number;
}

export interface SSEStats {
  connected: boolean;
  reconnectCount: number;
  lastEventAt: Date | null;
  eventsReceived: number;
}

interface UseSSEOptions {
  onJobCreated?: (job: Record<string, unknown>) => void;
  onJobUpdated?: (job: Record<string, unknown>) => void;
  onJobDeleted?: (jobId: string) => void;
  onJobProgress?: (jobId: string, progress: number, speed?: string, eta?: string, transferredSize?: number) => void;
  onAgentConnected?: (agentId: string) => void;
  onAgentDisconnected?: (agentId: string) => void;
  onStateSync?: (state: Record<string, unknown>) => void;
  onConnectionChange?: (connected: boolean) => void;
  onAdminEvent?: (data: Record<string, unknown>) => void;  // BLOC-01: refresh après block/unblock
  enabled?: boolean;
}

const RECONNECT_DELAY_MS = 3000;
const MAX_RECONNECT_DELAY_MS = 30000;

export function useSSE(options: UseSSEOptions = {}) {
  const {
    onJobCreated,
    onJobUpdated,
    onJobDeleted,
    onJobProgress,
    onAgentConnected,
    onAgentDisconnected,
    onStateSync,
    onConnectionChange,
    onAdminEvent,
    enabled = true,
  } = options;

  const [stats, setStats] = useState<SSEStats>({
    connected: false,
    reconnectCount: 0,
    lastEventAt: null,
    eventsReceived: 0,
  });

  const eventSourceRef = useRef<EventSource | null>(null);
  const reconnectTimeoutRef = useRef<number | null>(null);
  const reconnectDelayRef = useRef(RECONNECT_DELAY_MS);
  const mountedRef = useRef(true);

  // Callbacks refs pour éviter les re-renders
  const callbacksRef = useRef({
    onJobCreated,
    onJobUpdated,
    onJobDeleted,
    onJobProgress,
    onAgentConnected,
    onAgentDisconnected,
    onStateSync,
    onConnectionChange,
    onAdminEvent,
  });

  useEffect(() => {
    callbacksRef.current = {
      onJobCreated,
      onJobUpdated,
      onJobDeleted,
      onJobProgress,
      onAgentConnected,
      onAgentDisconnected,
      onStateSync,
      onConnectionChange,
      onAdminEvent,
    };
  });

  const connect = useCallback(async () => {
    if (!mountedRef.current || !enabled) return;

    const token = getApiToken();
    if (!token) {
      console.warn('[SSE] Pas de token, connexion annulée');
      return;
    }

    // Fermer connexion existante
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }

    // SEC D-01: Obtenir un token SSE éphémère (évite d'exposer le vrai token dans l'URL)
    let sseToken: string | null = null;
    try {
      sseToken = await getSSEToken();
    } catch (err) {
      console.warn('[SSE] Erreur obtention token éphémère, fallback sur token réel');
    }

    // Construire l'URL avec le token SSE éphémère (préféré) ou le token réel (fallback)
    let url: string;
    if (sseToken) {
      url = `/api/stream?client_type=dashboard&sse_token=${encodeURIComponent(sseToken)}`;
      console.log('[SSE] Connexion avec token éphémère');
    } else {
      // Fallback: utiliser le vrai token (legacy, moins sécurisé)
      url = `/api/stream?client_type=dashboard&token=${encodeURIComponent(token)}`;
      console.warn('[SSE] Connexion avec token réel (legacy)');
    }

    const eventSource = new EventSource(url);
    eventSourceRef.current = eventSource;

    eventSource.onopen = () => {
      if (!mountedRef.current) return;
      console.log('[SSE] Connexion établie');
      reconnectDelayRef.current = RECONNECT_DELAY_MS; // Reset delay on success
      setStats(prev => ({
        ...prev,
        connected: true,
      }));
      callbacksRef.current.onConnectionChange?.(true);
    };

    eventSource.onerror = (error) => {
      if (!mountedRef.current) return;
      console.error('[SSE] Erreur de connexion', error);
      eventSource.close();

      setStats(prev => ({
        ...prev,
        connected: false,
      }));
      callbacksRef.current.onConnectionChange?.(false);

      // Reconnexion avec backoff exponentiel
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
      }

      reconnectTimeoutRef.current = window.setTimeout(() => {
        if (mountedRef.current && enabled) {
          setStats(prev => ({
            ...prev,
            reconnectCount: prev.reconnectCount + 1,
          }));
          connect();
        }
      }, reconnectDelayRef.current);

      // Augmenter le délai de reconnexion (backoff exponentiel)
      reconnectDelayRef.current = Math.min(
        reconnectDelayRef.current * 1.5,
        MAX_RECONNECT_DELAY_MS
      );
    };

    // Handler générique pour tous les événements nommés
    const handleEvent = (event: MessageEvent) => {
      if (!mountedRef.current) return;

      try {
        const data = JSON.parse(event.data);

        setStats(prev => ({
          ...prev,
          lastEventAt: new Date(),
          eventsReceived: prev.eventsReceived + 1,
        }));

        // Router vers le callback approprié
        const eventType = (event as Event & { type: string }).type;

        switch (eventType) {
          case 'job_created':
            callbacksRef.current.onJobCreated?.(data);
            break;
          case 'job_updated':
            callbacksRef.current.onJobUpdated?.(data);
            break;
          case 'job_deleted':
            callbacksRef.current.onJobDeleted?.(data.job_id);
            break;
          case 'job_progress':
            callbacksRef.current.onJobProgress?.(
              data.job_id,
              data.progress,
              data.speed,
              data.eta,
              data.transferred_size
            );
            break;
          case 'agent_connected':
            callbacksRef.current.onAgentConnected?.(data.agent_id);
            break;
          case 'agent_disconnected':
            callbacksRef.current.onAgentDisconnected?.(data.agent_id);
            break;
          case 'state_sync':
            callbacksRef.current.onStateSync?.(data);
            break;
          case 'ping':
            // Ignorer les pings (juste pour garder la connexion active)
            break;
          case 'admin_event':
            // BLOC-01: Refresh après block/unblock device
            callbacksRef.current.onAdminEvent?.(data);
            break;
          default:
            console.debug('[SSE] Événement non géré:', eventType, data);
        }
      } catch (err) {
        console.error('[SSE] Erreur parsing événement:', err, event.data);
      }
    };

    // Écouter les différents types d'événements
    eventSource.addEventListener('job_created', handleEvent);
    eventSource.addEventListener('job_updated', handleEvent);
    eventSource.addEventListener('job_deleted', handleEvent);
    eventSource.addEventListener('job_progress', handleEvent);
    eventSource.addEventListener('agent_connected', handleEvent);
    eventSource.addEventListener('agent_disconnected', handleEvent);
    eventSource.addEventListener('state_sync', handleEvent);
    eventSource.addEventListener('ping', handleEvent);
    eventSource.addEventListener('admin_event', handleEvent);  // BLOC-01

  }, [enabled]);

  const disconnect = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }
    setStats(prev => ({ ...prev, connected: false }));
  }, []);

  // Connexion au montage
  useEffect(() => {
    mountedRef.current = true;

    if (enabled) {
      connect();
    }

    return () => {
      mountedRef.current = false;
      disconnect();
    };
  }, [enabled, connect, disconnect]);

  return {
    ...stats,
    reconnect: connect,
    disconnect,
  };
}

export default useSSE;
