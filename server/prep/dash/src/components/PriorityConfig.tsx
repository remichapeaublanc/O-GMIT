/**
 * PriorityConfig - Zone de configuration des priorités (v4.1)
 *
 * Zone dépliable permettant de configurer :
 * - Désactivation des proxies invités
 * - Opérateurs prioritaires (+1)
 * - Caméras prioritaires (+1)
 */

import { useState, useEffect } from 'react';
import { ChevronDown, ChevronRight, Settings } from 'lucide-react';
import type { PriorityConfig } from '../types/api';
import {
  getPriorityConfig,
  updatePriorityConfig,
  getAvailableOperators,
  getAvailableCameras,
} from '../services/api';

interface Props {
  onConfigChange?: () => void;
}

export default function PriorityConfigPanel({ onConfigChange }: Props) {
  const [isOpen, setIsOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  // Configuration actuelle
  const [config, setConfig] = useState<PriorityConfig>({
    disable_guest_proxies: false,
    priority_operators: [],
    priority_cameras: [],
  });

  // Listes disponibles
  const [availableOperators, setAvailableOperators] = useState<string[]>([]);
  const [availableCameras, setAvailableCameras] = useState<string[]>([]);

  // Charger la configuration au montage
  useEffect(() => {
    loadConfig();
  }, []);

  const loadConfig = async () => {
    setLoading(true);
    try {
      const [configData, operatorsData, camerasData] = await Promise.all([
        getPriorityConfig(),
        getAvailableOperators(),
        getAvailableCameras(),
      ]);

      setConfig(configData);
      setAvailableOperators(operatorsData.operators || []);
      setAvailableCameras(camerasData.cameras || []);
    } catch (error) {
      console.error('Erreur chargement config priorités:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async (newConfig: Partial<PriorityConfig>) => {
    setSaving(true);
    try {
      const result = await updatePriorityConfig(newConfig);
      setConfig(result.config);
      onConfigChange?.();
    } catch (error) {
      console.error('Erreur sauvegarde config priorités:', error);
    } finally {
      setSaving(false);
    }
  };

  const toggleGuestDisabled = () => {
    handleSave({ disable_guest_proxies: !config.disable_guest_proxies });
  };

  const toggleOperator = (operator: string) => {
    const isSelected = config.priority_operators.includes(operator);
    const newList = isSelected
      ? config.priority_operators.filter(op => op !== operator)
      : [...config.priority_operators, operator];
    handleSave({ priority_operators: newList });
  };

  const toggleCamera = (camera: string) => {
    const isSelected = config.priority_cameras.includes(camera);
    const newList = isSelected
      ? config.priority_cameras.filter(cam => cam !== camera)
      : [...config.priority_cameras, camera];
    handleSave({ priority_cameras: newList });
  };

  return (
    <div className="bg-ogmit-card border border-ogmit-border rounded-lg mb-4">
      {/* Header - toujours visible */}
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="w-full px-4 py-3 flex items-center justify-between text-left hover:bg-ogmit-card-hover transition-colors rounded-lg"
      >
        <div className="flex items-center gap-2">
          {isOpen ? (
            <ChevronDown className="w-5 h-5 text-ogmit-text-muted" />
          ) : (
            <ChevronRight className="w-5 h-5 text-ogmit-text-muted" />
          )}
          <Settings className="w-5 h-5 text-ogmit-accent" />
          <span className="font-medium text-ogmit-text">Configuration priorités</span>
        </div>
        {saving && (
          <span className="text-sm text-ogmit-accent animate-pulse">Sauvegarde...</span>
        )}
      </button>

      {/* Contenu dépliable */}
      {isOpen && (
        <div className="px-4 pb-4 border-t border-ogmit-border">
          {loading ? (
            <div className="py-4 text-center text-ogmit-text-muted">Chargement...</div>
          ) : (
            <div className="space-y-4 pt-4">
              {/* Option désactiver invités */}
              <div className="flex items-center gap-3">
                <input
                  type="checkbox"
                  id="disable-guests"
                  checked={config.disable_guest_proxies}
                  onChange={toggleGuestDisabled}
                  className="w-4 h-4 text-red-500 rounded focus:ring-red-500 bg-ogmit-bg border-ogmit-border"
                />
                <label htmlFor="disable-guests" className="text-sm text-ogmit-text">
                  <span className="font-medium">Désactiver proxies invités</span>
                  <span className="text-ogmit-text-muted ml-2">(priorité 0 = pause)</span>
                </label>
              </div>

              {/* Opérateurs prioritaires */}
              <div>
                <h4 className="text-sm font-medium text-ogmit-text mb-2">
                  Opérateurs prioritaires (+1)
                </h4>
                <div className="flex flex-wrap gap-2">
                  {availableOperators.map(operator => {
                    const isSelected = config.priority_operators.includes(operator);
                    return (
                      <button
                        key={operator}
                        onClick={() => toggleOperator(operator)}
                        className={`px-3 py-1 text-sm rounded-full transition-colors ${
                          isSelected
                            ? 'bg-emerald-500 text-white'
                            : 'bg-ogmit-bg text-ogmit-text-muted border border-ogmit-border hover:border-ogmit-text-muted'
                        }`}
                      >
                        {operator}
                      </button>
                    );
                  })}
                  {availableOperators.length === 0 && (
                    <span className="text-sm text-ogmit-text-muted">Aucun opérateur disponible</span>
                  )}
                </div>
              </div>

              {/* Caméras prioritaires */}
              <div>
                <h4 className="text-sm font-medium text-ogmit-text mb-2">
                  Caméras prioritaires (+1)
                </h4>
                <div className="flex flex-wrap gap-2">
                  {availableCameras.map(camera => {
                    const isSelected = config.priority_cameras.includes(camera);
                    return (
                      <button
                        key={camera}
                        onClick={() => toggleCamera(camera)}
                        className={`px-3 py-1 text-sm rounded-full transition-colors ${
                          isSelected
                            ? 'bg-emerald-500 text-white'
                            : 'bg-ogmit-bg text-ogmit-text-muted border border-ogmit-border hover:border-ogmit-text-muted'
                        }`}
                      >
                        {camera}
                      </button>
                    );
                  })}
                  {availableCameras.length === 0 && (
                    <span className="text-sm text-ogmit-text-muted">Aucune caméra disponible</span>
                  )}
                </div>
              </div>

              {/* Légende */}
              <div className="pt-2 border-t border-ogmit-border text-xs text-ogmit-text-muted">
                <p>Base: 2 | Invité: -1 | Op. prioritaire: +1 | Cam. prioritaire: +1</p>
                <p>Priorité 0 = pause (jamais traité) | 5 = max</p>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
