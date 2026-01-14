/**
 * XMLGenerator v3.2.1
 * ===================
 * Générateur de projet XML FCP7 pour Adobe Premiere Pro.
 *
 * Changelog v3.2.1:
 * - FIX: Comptage clips cohérent (toujours utiliser clips_by_operator)
 * - Affichage notes B3 dans les boutons jour et génération
 * - Icônes pour clips, notes, opérateurs
 *
 * Changelog v3.2.0:
 * - Sélecteurs résolution (4K DCI, 4K UHD, 1080p, 720p) et FPS (24-60)
 * - Valeurs par défaut chargées depuis config (4K UHD @ 25fps)
 *
 * Changelog v3.1.0:
 * - Single day selection (plus de multi-select)
 * - Sélecteur d'opérateurs (cadreurs) multi-select
 * - Projet name devient préfixe persistant
 * - Nouvelles options: durée notes, coloration clips/markers
 * - Suppression option proxies (non implémentée)
 * - Désactivation mode "Dossier" (grisé)
 */

import { useState, useEffect, useMemo } from 'react';
import { Calendar, Folder, Play, Download, AlertCircle, Loader2, Users, Monitor, Timer, Film, StickyNote } from 'lucide-react';
import {
  getAvailableDays,
  generateXMLFromDays,
  getDownloadUrl
} from '../services/api';
import type { AvailableDay, XMLGenerationResult, GenerationStatus } from '../types/api';
import { RESOLUTION_OPTIONS, FPS_OPTIONS } from '../types/api';

export default function XMLGenerator() {
  // Données
  const [days, setDays] = useState<AvailableDay[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  // Sélection jour unique
  const [selectedDay, setSelectedDay] = useState<string | null>(null);

  // Sélection opérateurs (tous sélectionnés par défaut)
  const [selectedOperators, setSelectedOperators] = useState<string[]>([]);

  // Options
  const [projectPrefix, setProjectPrefix] = useState(() => {
    // v3.1.0: Charger depuis localStorage pour persistence
    return localStorage.getItem('ogmit-b4-project-prefix') || '';
  });
  // v3.2.3: Persistence localStorage pour les options
  const [includeNotes, setIncludeNotes] = useState(() => {
    const saved = localStorage.getItem('ogmit-b4-include-notes');
    return saved !== null ? saved === 'true' : true;
  });
  const [noteDuration, setNoteDuration] = useState<string>(''); // vide = utiliser config
  const [colorClipsByTimecode, setColorClipsByTimecode] = useState(() => {
    const saved = localStorage.getItem('ogmit-b4-color-clips');
    return saved !== null ? saved === 'true' : true;
  });
  const [colorMarkersGradient, setColorMarkersGradient] = useState(() => {
    const saved = localStorage.getItem('ogmit-b4-color-markers');
    return saved !== null ? saved === 'true' : true;
  });
  // v3.2.2: Timeline compacte - séquence commence au premier élément (cochée par défaut)
  const [compactTimeline, setCompactTimeline] = useState(() => {
    const saved = localStorage.getItem('ogmit-b4-compact-timeline');
    return saved !== null ? saved === 'true' : true;
  });

  // v3.2.0: Résolution et FPS séquence (défauts: 4K UHD @ 25fps depuis config)
  const [selectedResolution, setSelectedResolution] = useState('4K UHD');
  const [selectedFps, setSelectedFps] = useState(25);

  // État génération
  const [status, setStatus] = useState<GenerationStatus>('idle');
  const [result, setResult] = useState<XMLGenerationResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Charger les jours disponibles
  useEffect(() => {
    const loadData = async () => {
      try {
        setIsLoading(true);
        const daysData = await getAvailableDays();
        setDays(daysData);
      } catch (err) {
        console.error('Failed to load data:', err);
      } finally {
        setIsLoading(false);
      }
    };
    loadData();
  }, []);

  // Sauvegarder le préfixe projet dans localStorage
  useEffect(() => {
    if (projectPrefix) {
      localStorage.setItem('ogmit-b4-project-prefix', projectPrefix);
    }
  }, [projectPrefix]);

  // v3.2.3: Sauvegarder les options dans localStorage
  useEffect(() => {
    localStorage.setItem('ogmit-b4-include-notes', String(includeNotes));
  }, [includeNotes]);

  useEffect(() => {
    localStorage.setItem('ogmit-b4-color-clips', String(colorClipsByTimecode));
  }, [colorClipsByTimecode]);

  useEffect(() => {
    localStorage.setItem('ogmit-b4-color-markers', String(colorMarkersGradient));
  }, [colorMarkersGradient]);

  useEffect(() => {
    localStorage.setItem('ogmit-b4-compact-timeline', String(compactTimeline));
  }, [compactTimeline]);

  // Opérateurs du jour sélectionné
  const availableOperators = useMemo(() => {
    if (!selectedDay) return [];
    const day = days.find(d => d.day === selectedDay);
    return day?.operators || [];
  }, [selectedDay, days]);

  // Quand on change de jour, sélectionner tous les opérateurs par défaut
  useEffect(() => {
    setSelectedOperators(availableOperators);
  }, [availableOperators]);

  // Sélectionner un jour (single select)
  const handleSelectDay = (day: string) => {
    setSelectedDay(prev => prev === day ? null : day);
    setResult(null);
    setError(null);
  };

  // Toggle un opérateur
  const toggleOperator = (operator: string) => {
    setSelectedOperators(prev =>
      prev.includes(operator)
        ? prev.filter(o => o !== operator)
        : [...prev, operator]
    );
  };

  // Sélectionner/désélectionner tous les opérateurs
  const toggleAllOperators = () => {
    if (selectedOperators.length === availableOperators.length) {
      setSelectedOperators([]);
    } else {
      setSelectedOperators([...availableOperators]);
    }
  };

  // Générer le nom de fichier (sans timestamp - le backend l'ajoute)
  const generateProjectName = () => {
    if (!selectedDay) return '';
    if (projectPrefix.trim()) {
      return `${projectPrefix.trim()}_${selectedDay}`;
    }
    return `Export_${selectedDay}`;
  };

  // Génération du XML
  const handleGenerate = async () => {
    if (!selectedDay) {
      setError('Sélectionnez un jour');
      return;
    }

    if (selectedOperators.length === 0 && availableOperators.length > 0) {
      setError('Sélectionnez au moins un opérateur');
      return;
    }

    setStatus('generating');
    setError(null);
    setResult(null);

    try {
      const projectName = generateProjectName();

      // Parser la durée des notes (vide = undefined = utiliser config)
      const durationValue = noteDuration.trim() ? parseFloat(noteDuration) : undefined;

      // v3.2.0: Récupérer les dimensions de la résolution sélectionnée
      const resOption = RESOLUTION_OPTIONS.find(r => r.label === selectedResolution);

      const generationResult = await generateXMLFromDays(
        [selectedDay],
        projectName,
        {
          include_markers: includeNotes,
          marker_duration_minutes: durationValue,
          color_clips_by_timecode: colorClipsByTimecode,
          color_markers_gradient: colorMarkersGradient,
          // Filtrer par opérateurs seulement si pas tous sélectionnés
          filter_operators: selectedOperators.length < availableOperators.length
            ? selectedOperators
            : undefined,
          // v3.2.0: Résolution et FPS séquence
          sequence_width: resOption?.width,
          sequence_height: resOption?.height,
          sequence_timebase: selectedFps,
          // v3.2.2: Timeline compacte
          compact_timeline: compactTimeline,
        }
      );

      setResult(generationResult);
      setStatus(generationResult.success ? 'success' : 'error');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur de génération');
      setStatus('error');
    }
  };

  // Infos du jour sélectionné
  const selectedDayInfo = useMemo(() => {
    if (!selectedDay) return null;
    return days.find(d => d.day === selectedDay) || null;
  }, [selectedDay, days]);

  // v3.2.1: Calcul du numéro de jour (J 1 = date de référence fixe)
  // TODO: Rendre configurable via settings.yaml ou UI
  const J1_REFERENCE_DATE = '2026-02-01'; // Date du J 1 du projet

  const dayNumbers = useMemo(() => {
    if (days.length === 0) return {};

    const referenceDate = new Date(J1_REFERENCE_DATE);

    // Calculer le numéro de jour par rapport à J 1
    const numbers: Record<string, number> = {};
    for (const day of days) {
      const currentDate = new Date(day.day);
      const diffTime = currentDate.getTime() - referenceDate.getTime();
      const diffDays = Math.round(diffTime / (1000 * 60 * 60 * 24));
      // J 1 = référence, avant = J 0, J -1..., après = J 2, J 3...
      numbers[day.day] = diffDays + 1;
    }
    return numbers;
  }, [days]);

  // v3.2.1: Nombre de clips filtré selon opérateurs sélectionnés
  // FIX: Toujours utiliser clips_by_operator pour cohérence (même quand tous sélectionnés)
  const filteredClipsCount = useMemo(() => {
    if (!selectedDayInfo) return 0;

    // Si pas de clips_by_operator, retourner le total
    if (!selectedDayInfo.clips_by_operator || Object.keys(selectedDayInfo.clips_by_operator).length === 0) {
      return selectedDayInfo.clips_count;
    }

    // Sommer les clips des opérateurs sélectionnés (ou tous si aucun filtre)
    const operatorsToCount = selectedOperators.length > 0 ? selectedOperators : availableOperators;
    return operatorsToCount.reduce((total, op) => {
      return total + (selectedDayInfo.clips_by_operator?.[op] || 0);
    }, 0);
  }, [selectedDayInfo, selectedOperators, availableOperators]);

  // v3.2.1: Nombre de notes filtré selon opérateurs sélectionnés
  const filteredNotesCount = useMemo(() => {
    if (!selectedDayInfo) return 0;

    // Si pas de notes_by_operator, retourner le total
    if (!selectedDayInfo.notes_by_operator || Object.keys(selectedDayInfo.notes_by_operator).length === 0) {
      return selectedDayInfo.notes_count || 0;
    }

    // Sommer les notes des opérateurs sélectionnés (ou tous si aucun filtre)
    const operatorsToCount = selectedOperators.length > 0 ? selectedOperators : availableOperators;
    return operatorsToCount.reduce((total, op) => {
      return total + (selectedDayInfo.notes_by_operator?.[op] || 0);
    }, 0);
  }, [selectedDayInfo, selectedOperators, availableOperators]);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-8 h-8 animate-spin text-ogmit-accent" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Mode Selection + Résolution + FPS */}
      <div className="flex flex-wrap items-center gap-2">
        <button
          className="flex items-center gap-2 px-4 py-2 rounded-lg font-medium transition-colors bg-ogmit-accent text-white"
        >
          <Calendar className="w-4 h-4" />
          Par jour
        </button>
        <button
          disabled
          title="Mode dossier non disponible"
          className="flex items-center gap-2 px-4 py-2 rounded-lg font-medium bg-white/5 text-gray-500 cursor-not-allowed opacity-50"
        >
          <Folder className="w-4 h-4" />
          Dossier
        </button>

        {/* Séparateur */}
        <div className="w-px h-8 bg-white/20 mx-2 hidden md:block" />

        {/* v3.2.0: Sélecteur Résolution */}
        <div className="flex items-center gap-2">
          <Monitor className="w-4 h-4 text-gray-400" />
          <select
            value={selectedResolution}
            onChange={(e) => setSelectedResolution(e.target.value)}
            className="px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white text-sm focus:outline-none focus:border-ogmit-accent cursor-pointer"
          >
            {RESOLUTION_OPTIONS.map((res) => (
              <option key={res.label} value={res.label} className="bg-gray-800">
                {res.label}
              </option>
            ))}
          </select>
        </div>

        {/* v3.2.0: Sélecteur FPS */}
        <div className="flex items-center gap-2">
          <Timer className="w-4 h-4 text-gray-400" />
          <select
            value={selectedFps}
            onChange={(e) => setSelectedFps(Number(e.target.value))}
            className="px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white text-sm focus:outline-none focus:border-ogmit-accent cursor-pointer"
          >
            {FPS_OPTIONS.map((fps) => (
              <option key={fps} value={fps} className="bg-gray-800">
                {fps} fps
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Sélection du jour (single select) */}
      <div className="bg-white/5 rounded-xl p-6 space-y-4">
        <h3 className="font-semibold mb-3">Sélectionner un jour</h3>
        {days.length === 0 ? (
          <p className="text-gray-400">Aucun jour disponible</p>
        ) : (
          <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
            {days.map((day) => (
              <button
                key={day.day}
                onClick={() => handleSelectDay(day.day)}
                className={`p-2 rounded-lg text-left transition-colors ${
                  selectedDay === day.day
                    ? 'bg-ogmit-accent/30 border-2 border-ogmit-accent'
                    : 'bg-white/5 border-2 border-transparent hover:bg-white/10'
                }`}
              >
                {/* v3.2.1: Numéro de jour + date */}
                <div className="font-medium text-sm">
                  <span className="text-ogmit-accent">(J {dayNumbers[day.day] || '?'})</span> {day.day}
                </div>
                {/* v3.2.1: Icônes pour clips, notes, opérateurs */}
                <div className="flex flex-wrap items-center gap-2 text-xs text-gray-400 mt-1">
                  <span className="flex items-center gap-1" title="Clips">
                    <Film className="w-3 h-3" />
                    {day.clips_count}
                  </span>
                  {(day.notes_count ?? 0) > 0 && (
                    <span className="flex items-center gap-1" title="Notes">
                      <StickyNote className="w-3 h-3" />
                      {day.notes_count}
                    </span>
                  )}
                  {day.operators?.length > 0 && (
                    <span className="flex items-center gap-1" title="Opérateurs">
                      <Users className="w-3 h-3" />
                      {day.operators.length}
                    </span>
                  )}
                </div>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Sélection des opérateurs (si jour sélectionné) */}
      {selectedDay && availableOperators.length > 0 && (
        <div className="bg-white/5 rounded-xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold flex items-center gap-2">
              <Users className="w-4 h-4" />
              Opérateurs ({selectedOperators.length}/{availableOperators.length})
            </h3>
            <button
              onClick={toggleAllOperators}
              className="text-sm text-ogmit-accent hover:text-ogmit-accent/80"
            >
              {selectedOperators.length === availableOperators.length ? 'Tout désélectionner' : 'Tout sélectionner'}
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {availableOperators.map((operator) => (
              <button
                key={operator}
                onClick={() => toggleOperator(operator)}
                className={`px-4 py-2 rounded-lg font-medium transition-colors ${
                  selectedOperators.includes(operator)
                    ? 'bg-ogmit-accent text-white'
                    : 'bg-white/10 text-gray-300 hover:bg-white/20'
                }`}
              >
                {operator}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Options - Compact */}
      <div className="bg-white/5 rounded-xl p-4 space-y-3">
        {/* Préfixe + Durée notes sur la même ligne */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Préfixe projet */}
          <div>
            <label className="block text-sm text-gray-400 mb-1">Préfixe projet</label>
            <input
              type="text"
              value={projectPrefix}
              onChange={(e) => setProjectPrefix(e.target.value)}
              placeholder="Ex: LRT"
              className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-ogmit-accent text-sm"
            />
          </div>

          {/* Durée des notes */}
          <div className={includeNotes ? '' : 'opacity-50'}>
            <label className="block text-sm text-gray-400 mb-1">Durée notes (min)</label>
            <input
              type="number"
              value={noteDuration}
              onChange={(e) => setNoteDuration(e.target.value)}
              placeholder="5"
              min="1"
              max="60"
              step="1"
              disabled={!includeNotes}
              className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-ogmit-accent text-sm disabled:cursor-not-allowed"
            />
          </div>
        </div>

        {/* Checkboxes en ligne */}
        <div className="flex flex-wrap gap-x-6 gap-y-2">
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={includeNotes}
              onChange={(e) => setIncludeNotes(e.target.checked)}
              className="w-4 h-4 rounded border-white/20 bg-white/5 text-ogmit-accent focus:ring-ogmit-accent"
            />
            <span className="text-sm">Inclure les notes (B3)</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={colorClipsByTimecode}
              onChange={(e) => setColorClipsByTimecode(e.target.checked)}
              className="w-4 h-4 rounded border-white/20 bg-white/5 text-ogmit-accent focus:ring-ogmit-accent"
            />
            <span className="text-sm">Colorer les clips (type de syncro)</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={colorMarkersGradient}
              onChange={(e) => setColorMarkersGradient(e.target.checked)}
              className="w-4 h-4 rounded border-white/20 bg-white/5 text-ogmit-accent focus:ring-ogmit-accent"
            />
            <span className="text-sm">Colorer les notes (nb d'étoiles)</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer" title="Si coché, la séquence commence directement au premier élément (clip ou marker) au lieu de 00:00:00:00">
            <input
              type="checkbox"
              checked={compactTimeline}
              onChange={(e) => setCompactTimeline(e.target.checked)}
              className="w-4 h-4 rounded border-white/20 bg-white/5 text-ogmit-accent focus:ring-ogmit-accent"
            />
            <span className="text-sm">Ne pas commencer seq. à 00:00</span>
          </label>
        </div>
      </div>

      {/* Generate Button */}
      <button
        onClick={handleGenerate}
        disabled={status === 'generating' || !selectedDay}
        className="w-full flex items-center justify-center gap-2 px-6 py-4 bg-ogmit-accent hover:bg-ogmit-accent/80 disabled:bg-gray-600 disabled:cursor-not-allowed rounded-xl font-semibold text-lg transition-colors"
      >
        {status === 'generating' ? (
          <>
            <Loader2 className="w-5 h-5 animate-spin" />
            Génération en cours...
          </>
        ) : (
          <>
            <Play className="w-5 h-5" />
            Générer le XML
            {/* v3.2.1: Affichage clips & notes filtrés */}
            {selectedDayInfo && (
              <span className="flex items-center gap-2 ml-1">
                <span className="flex items-center gap-1">
                  <Film className="w-4 h-4" />
                  {filteredClipsCount}
                </span>
                {filteredNotesCount > 0 && (
                  <span className="flex items-center gap-1">
                    <StickyNote className="w-4 h-4" />
                    {filteredNotesCount}
                  </span>
                )}
              </span>
            )}
          </>
        )}
      </button>

      {/* Error */}
      {error && (
        <div className="bg-red-500/20 border border-red-500/50 rounded-xl p-4 flex items-center gap-3">
          <AlertCircle className="w-5 h-5 text-red-400 flex-shrink-0" />
          <span className="text-red-200">{error}</span>
        </div>
      )}

      {/* Success Result - Compact */}
      {result && result.success && (
        <div className="bg-green-500/20 border border-green-500/50 rounded-xl p-4 space-y-3">
          <a
            href={getDownloadUrl(result.filename, 'xml')}
            download
            className="flex items-center justify-center gap-2 w-full px-4 py-3 bg-green-600 hover:bg-green-500 rounded-lg font-medium transition-colors"
          >
            <Download className="w-5 h-5" />
            Télécharger {result.filename}
          </a>

          <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-sm text-gray-400">
            <span>Jours : <span className="text-white">{result.stats.days_count}</span></span>
            <span>Clips : <span className="text-white">{result.stats.clips_added}</span></span>
            <span>Caméras : <span className="text-white">{result.stats.cameras_count}</span></span>
            {/* v3.2.0: Affichage détaillé des notes B3 */}
            <span>Notes : <span className="text-white">
              {result.stats.notes_total ?? 0}
              {(result.stats.notes_total ?? 0) > 0 && (
                <span className="text-gray-500 text-xs ml-1">
                  ({result.stats.notes_matched ?? 0} liées, {(result.stats.notes_orphan_time ?? 0) + (result.stats.notes_orphan_camera ?? 0)} orphelines)
                </span>
              )}
            </span></span>
            <span>Temps : <span className="text-white">{result.stats.generation_time_ms}ms</span></span>
          </div>
        </div>
      )}
    </div>
  );
}
