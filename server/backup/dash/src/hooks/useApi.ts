/**
 * Hook API pour O-GMIT Dashboard v11.3
 *
 * Architecture hybride SSE + HTTP:
 * - SSE: Mises à jour instantanées (job_progress, job_updated, etc.)
 * - HTTP: Synchronisation complète toutes les 10s (fallback/sanity check)
 *
 * Cette architecture garantit:
 * - Latence <100ms pour les commandes (pause, cancel)
 * - État toujours synchronisé même si SSE déconnecté temporairement
 * - Moins de charge serveur (10x moins de requêtes HTTP)
 */
import { useState, useEffect, useCallback, useRef } from 'react';
import type { ApiState, Job, SystemStats, Drive, DashboardSession, PwaClientInfo, PwaSession } from '../types/api';
import { fetchState, fetchSystemStats, AuthError, NetworkError } from '../services/api';
import { useSSE } from './useSSE';

// v11.3: Polling réduit à 10s grâce à SSE pour les updates en temps réel
const POLL_INTERVAL = 10000; // 10 secondes (sync complète)
const STATS_POLL_INTERVAL = 30000; // 30 secondes pour les stats
// Si SSE déconnecté, on repasse en mode polling rapide
const FALLBACK_POLL_INTERVAL = 2000; // 2 secondes (mode dégradé)

interface UseApiReturn {
  // État
  jobs: Job[];
  agents: { id: string; lastHeartbeat: number }[];
  drives: Record<string, Drive[]>;
  heartbeats: Record<string, number>;
  pwaClients: Record<string, PwaClientInfo>;
  pwaSessions: PwaSession[];
  dashboardSessions: DashboardSession[];
  isLoading: boolean;
  error: string | null;
  lastUpdate: Date | null;
  systemStats: SystemStats | null;

  // v11.1.3: Flag pour indiquer une erreur d'authentification
  authError: boolean;

  // v11.3: État SSE
  sseConnected: boolean;
  sseStats: {
    reconnectCount: number;
    eventsReceived: number;
  };

  // Actions
  refresh: () => Promise<void>;
  setPollingEnabled: (enabled: boolean) => void;
}

export function useApi(): UseApiReturn {
  const [state, setState] = useState<ApiState | null>(null);
  const [systemStats, setSystemStats] = useState<SystemStats | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdate, setLastUpdate] = useState<Date | null>(null);
  const [pollingEnabled, setPollingEnabled] = useState(true);
  const [authError, setAuthError] = useState(false);

  // v11.3: État SSE
  const [sseConnected, setSseConnected] = useState(false);
  const [sseStats, setSseStats] = useState({ reconnectCount: 0, eventsReceived: 0 });

  const pollIntervalRef = useRef<number | null>(null);
  const statsIntervalRef = useRef<number | null>(null);
  const failureCountRef = useRef(0);
  const networkFailureCountRef = useRef(0);

  // Fetch état complet (synchronisation)
  const fetchData = useCallback(async () => {
    try {
      const data = await fetchState();
      setState(data);
      setError(null);
      setAuthError(false);
      setLastUpdate(new Date());
      failureCountRef.current = 0;
      networkFailureCountRef.current = 0;
    } catch (err) {
      if (err instanceof AuthError) {
        setAuthError(true);
        setError(err.message);
        setPollingEnabled(false);
      } else if (err instanceof NetworkError) {
        networkFailureCountRef.current += 1;
        if (networkFailureCountRef.current >= 5) {
          setError(err.message);
        }
      } else {
        failureCountRef.current += 1;
        if (failureCountRef.current >= 3) {
          setError(err instanceof Error ? err.message : 'Erreur de connexion');
        }
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Fetch stats système
  const fetchStats = useCallback(async () => {
    try {
      const stats = await fetchSystemStats();
      setSystemStats(stats);
    } catch (err) {
      // v12.4: CORRECTION D-07 - Logger les erreurs stats pour faciliter le debug
      console.error('Erreur récupération stats système:', err);
    }
  }, []);

  // Refresh manuel
  const refresh = useCallback(async () => {
    setIsLoading(true);
    await Promise.all([fetchData(), fetchStats()]);
  }, [fetchData, fetchStats]);

  // v11.3: Handlers SSE pour mises à jour incrémentales
  const handleJobProgress = useCallback((
    jobId: string,
    progress: number,
    speed?: string,
    eta?: string,
    transferredSize?: number
  ) => {
    setState(prev => {
      if (!prev) return prev;
      const jobs = prev.jobs.map(job =>
        job.id === jobId
          ? {
              ...job,
              progress,
              speed: speed || job.speed,
              eta: eta || job.eta,
              transferred_size: transferredSize ?? job.transferred_size,
            }
          : job
      );
      return { ...prev, jobs };
    });
    setLastUpdate(new Date());
  }, []);

  const handleJobUpdated = useCallback((jobData: Record<string, unknown>) => {
    setState(prev => {
      if (!prev) return prev;
      const jobId = jobData.id as string;
      const existingIndex = prev.jobs.findIndex(j => j.id === jobId);

      if (existingIndex >= 0) {
        // Mise à jour d'un job existant
        const jobs = [...prev.jobs];
        jobs[existingIndex] = { ...jobs[existingIndex], ...jobData } as unknown as Job;
        return { ...prev, jobs };
      } else {
        // v13.1.1: Ne PAS créer de job depuis job_updated car les données sont partielles
        // Cela évite les "tâches fantômes" avec "Inconnu", "Projet par défaut", etc.
        // Les nouveaux jobs arrivent via job_created ou le prochain fetch HTTP
        console.log(`[SSE] job_updated ignoré pour job inconnu: ${jobId}`);
        return prev;
      }
    });
    setLastUpdate(new Date());
  }, []);

  const handleJobCreated = useCallback((jobData: Record<string, unknown>) => {
    setState(prev => {
      if (!prev) return prev;
      // Vérifier si le job existe déjà
      const exists = prev.jobs.some(j => j.id === jobData.id);
      if (exists) return prev;
      return { ...prev, jobs: [...prev.jobs, jobData as unknown as Job] };
    });
    setLastUpdate(new Date());
  }, []);

  const handleJobDeleted = useCallback((jobId: string) => {
    setState(prev => {
      if (!prev) return prev;
      return { ...prev, jobs: prev.jobs.filter(j => j.id !== jobId) };
    });
    setLastUpdate(new Date());
  }, []);

  const handleStateSync = useCallback((data: Record<string, unknown>) => {
    // Si le serveur envoie un état complet via SSE (rarement utilisé)
    if (data.jobs) {
      setState(prev => ({
        ...prev,
        jobs: data.jobs as Job[],
        heartbeats: (data.heartbeats as Record<string, number>) || prev?.heartbeats || {},
        drives: (data.drives as Record<string, Drive[]>) || prev?.drives || {},
        pwa_clients: (data.pwa_clients as Record<string, PwaClientInfo>) || prev?.pwa_clients || {},
        pwa_sessions: (data.pwa_sessions as PwaSession[]) || prev?.pwa_sessions || [],
        dashboard_sessions: (data.dashboard_sessions as DashboardSession[]) || prev?.dashboard_sessions || [],
      }));
      setLastUpdate(new Date());
    }
  }, []);

  const handleConnectionChange = useCallback((connected: boolean) => {
    setSseConnected(connected);
    // Si SSE déconnecté, on pourrait forcer un refresh HTTP
    if (!connected) {
      fetchData();
    }
  }, [fetchData]);

  // BLOC-01: Handler pour les événements admin (block/unblock device)
  const handleAdminEvent = useCallback((data: Record<string, unknown>) => {
    console.log('[SSE] Admin event:', data);
    // Refresh les données pour mettre à jour les icônes de devices bloqués
    fetchData();
  }, [fetchData]);

  // v11.3: Connexion SSE
  const { connected, reconnectCount, eventsReceived } = useSSE({
    enabled: pollingEnabled,
    onJobProgress: handleJobProgress,
    onJobUpdated: handleJobUpdated,
    onJobCreated: handleJobCreated,
    onJobDeleted: handleJobDeleted,
    onStateSync: handleStateSync,
    onConnectionChange: handleConnectionChange,
    onAdminEvent: handleAdminEvent,  // BLOC-01
  });

  // Mettre à jour les stats SSE
  useEffect(() => {
    setSseConnected(connected);
    setSseStats({ reconnectCount, eventsReceived });
  }, [connected, reconnectCount, eventsReceived]);

  // Setup polling HTTP (intervalle adaptatif selon état SSE)
  useEffect(() => {
    if (!pollingEnabled) return;

    // Fetch initial
    fetchData();
    fetchStats();

    // Intervalle adaptatif: rapide si SSE déconnecté, lent sinon
    const pollInterval = sseConnected ? POLL_INTERVAL : FALLBACK_POLL_INTERVAL;

    pollIntervalRef.current = window.setInterval(fetchData, pollInterval);
    statsIntervalRef.current = window.setInterval(fetchStats, STATS_POLL_INTERVAL);

    return () => {
      if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
      if (statsIntervalRef.current) clearInterval(statsIntervalRef.current);
    };
  }, [pollingEnabled, sseConnected, fetchData, fetchStats]);

  // Parser les agents depuis les heartbeats
  const agents = state?.heartbeats
    ? Object.entries(state.heartbeats).map(([id, timestamp]) => ({
        id,
        lastHeartbeat: timestamp,
      }))
    : [];

  const jobs = state?.jobs ?? [];
  const drives = state?.drives ?? {};
  const heartbeats = state?.heartbeats ?? {};
  const pwaClients = state?.pwa_clients ?? {};
  const pwaSessions = state?.pwa_sessions ?? [];
  const dashboardSessions = state?.dashboard_sessions ?? [];

  return {
    jobs,
    agents,
    drives,
    heartbeats,
    pwaClients,
    pwaSessions,
    dashboardSessions,
    isLoading,
    error,
    lastUpdate,
    systemStats,
    authError,
    sseConnected,
    sseStats,
    refresh,
    setPollingEnabled,
  };
}
