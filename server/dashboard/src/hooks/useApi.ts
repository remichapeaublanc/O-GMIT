// Hook personnalisé pour la gestion de l'état API avec polling - v11.1.3
import { useState, useEffect, useCallback, useRef } from 'react';
import type { ApiState, Job, SystemStats, Drive, DashboardSession, PwaClientInfo, PwaSession } from '../types/api';
import { fetchState, fetchSystemStats, AuthError, NetworkError } from '../services/api';

const POLL_INTERVAL = 2000; // 2 secondes (plus réactif que Streamlit)
const STATS_POLL_INTERVAL = 30000; // 30 secondes pour les stats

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

  // v11.1.3: Flag pour indiquer une erreur d'authentification (doit rediriger vers login)
  authError: boolean;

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
  // v11.1.3: Flag pour erreur d'authentification
  const [authError, setAuthError] = useState(false);

  const pollIntervalRef = useRef<number | null>(null);
  const statsIntervalRef = useRef<number | null>(null);
  const failureCountRef = useRef(0);
  // v11.1.3: Compteur séparé pour les erreurs réseau (ne pas confondre avec auth)
  const networkFailureCountRef = useRef(0);

  // Fetch état principal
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
      // v11.1.3: Distinguer erreur auth vs réseau
      if (err instanceof AuthError) {
        // Erreur d'authentification : arrêter le polling et signaler
        setAuthError(true);
        setError(err.message);
        setPollingEnabled(false); // Arrêter le polling
      } else if (err instanceof NetworkError) {
        // Erreur réseau : tolérer quelques échecs avant d'afficher
        networkFailureCountRef.current += 1;
        if (networkFailureCountRef.current >= 5) {
          setError(err.message);
        }
        // Ne pas arrêter le polling, le réseau peut revenir
      } else {
        // Autre erreur
        failureCountRef.current += 1;
        if (failureCountRef.current >= 3) {
          setError(err instanceof Error ? err.message : 'Erreur de connexion');
        }
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Fetch stats système (moins fréquent)
  const fetchStats = useCallback(async () => {
    try {
      const stats = await fetchSystemStats();
      setSystemStats(stats);
    } catch {
      // Silencieux pour les stats
    }
  }, []);

  // Refresh manuel
  const refresh = useCallback(async () => {
    setIsLoading(true);
    await Promise.all([fetchData(), fetchStats()]);
  }, [fetchData, fetchStats]);

  // Setup polling
  useEffect(() => {
    if (pollingEnabled) {
      // Fetch initial
      fetchData();
      fetchStats();

      // Setup intervals
      pollIntervalRef.current = window.setInterval(fetchData, POLL_INTERVAL);
      statsIntervalRef.current = window.setInterval(fetchStats, STATS_POLL_INTERVAL);
    }

    return () => {
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
      }
      if (statsIntervalRef.current) {
        clearInterval(statsIntervalRef.current);
      }
    };
  }, [pollingEnabled, fetchData, fetchStats]);

  // Parser les agents depuis les heartbeats
  const agents = state?.heartbeats
    ? Object.entries(state.heartbeats).map(([id, timestamp]) => ({
        id,
        lastHeartbeat: timestamp,
      }))
    : [];

  // Retourner tous les jobs (le filtrage se fait dans JobsList)
  const jobs = state?.jobs ?? [];

  // Drives, heartbeats, pwa_clients, pwa_sessions et dashboard_sessions bruts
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
    authError, // v11.1.3
    refresh,
    setPollingEnabled,
  };
}

