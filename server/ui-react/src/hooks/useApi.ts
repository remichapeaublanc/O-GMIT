// Hook personnalisé pour la gestion de l'état API avec polling
import { useState, useEffect, useCallback, useRef } from 'react';
import type { ApiState, Job, SystemStats, Drive } from '../types/api';
import { fetchState, fetchSystemStats } from '../services/api';

const POLL_INTERVAL = 2000; // 2 secondes (plus réactif que Streamlit)
const STATS_POLL_INTERVAL = 30000; // 30 secondes pour les stats

interface PwaClient {
  name: string;
  last_seen: number;
}

interface UseApiReturn {
  // État
  jobs: Job[];
  agents: { id: string; lastHeartbeat: number }[];
  drives: Record<string, Drive[]>;
  heartbeats: Record<string, number>;
  pwaClients: Record<string, PwaClient>;
  isLoading: boolean;
  error: string | null;
  lastUpdate: Date | null;
  systemStats: SystemStats | null;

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

  const pollIntervalRef = useRef<number | null>(null);
  const statsIntervalRef = useRef<number | null>(null);
  const failureCountRef = useRef(0);

  // Fetch état principal
  const fetchData = useCallback(async () => {
    try {
      const data = await fetchState();
      setState(data);
      setError(null);
      setLastUpdate(new Date());
      failureCountRef.current = 0;
    } catch (err) {
      failureCountRef.current += 1;
      if (failureCountRef.current >= 3) {
        setError(err instanceof Error ? err.message : 'Erreur de connexion');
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

  // Drives, heartbeats et pwa_clients bruts
  const drives = state?.drives ?? {};
  const heartbeats = state?.heartbeats ?? {};
  const pwaClients = state?.pwa_clients ?? {};

  return {
    jobs,
    agents,
    drives,
    heartbeats,
    pwaClients,
    isLoading,
    error,
    lastUpdate,
    systemStats,
    refresh,
    setPollingEnabled,
  };
}

// Hook pour les actions sur un job
export function useJobActions() {
  const [loading, setLoading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const executeAction = useCallback(async (
    jobId: string,
    action: () => Promise<unknown>,
    actionName: string
  ) => {
    setLoading(jobId);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(`Erreur ${actionName}: ${err instanceof Error ? err.message : 'Erreur inconnue'}`);
    } finally {
      setLoading(null);
    }
  }, []);

  return { loading, error, executeAction, clearError: () => setError(null) };
}
