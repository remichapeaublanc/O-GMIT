import { useState, useEffect } from 'react';
import { Calendar, Folder, Play, Download, CheckCircle, AlertCircle, Loader2 } from 'lucide-react';
import {
  getAvailableDays,
  generateXMLFromDays,
  quickExportXML,
  getDownloadUrl
} from '../services/api';
import type { AvailableDay, XMLGenerationResult, GenerationStatus } from '../types/api';

type Mode = 'days' | 'folder';

export default function XMLGenerator() {
  const [mode, setMode] = useState<Mode>('days');
  const [days, setDays] = useState<AvailableDay[]>([]);
  const [selectedDays, setSelectedDays] = useState<string[]>([]);
  const [folderPath, setFolderPath] = useState('');
  const [projectName, setProjectName] = useState('');
  const [includeMarkers, setIncludeMarkers] = useState(true);
  const [includeProxies, setIncludeProxies] = useState(true);
  const [status, setStatus] = useState<GenerationStatus>('idle');
  const [result, setResult] = useState<XMLGenerationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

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

  const handleGenerate = async () => {
    setStatus('generating');
    setError(null);
    setResult(null);

    try {
      let generationResult: XMLGenerationResult;

      if (mode === 'days') {
        if (selectedDays.length === 0) {
          throw new Error('Sélectionnez au moins un jour');
        }
        generationResult = await generateXMLFromDays(
          selectedDays,
          projectName || `Export_${selectedDays.join('_')}`,
          { include_markers: includeMarkers, include_proxies: includeProxies }
        );
      } else {
        if (!folderPath.trim()) {
          throw new Error('Entrez un chemin de dossier');
        }
        generationResult = await quickExportXML(folderPath, projectName || undefined);
      }

      setResult(generationResult);
      setStatus(generationResult.success ? 'success' : 'error');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur de génération');
      setStatus('error');
    }
  };

  const toggleDay = (day: string) => {
    setSelectedDays(prev =>
      prev.includes(day) ? prev.filter(d => d !== day) : [...prev, day]
    );
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-8 h-8 animate-spin text-ogmit-accent" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold mb-2">Générer un projet XML</h2>
        <p className="text-gray-400">
          Créez un fichier XML FCP7 compatible avec Adobe Premiere Pro
        </p>
      </div>

      {/* Mode Selection */}
      <div className="flex gap-2">
        {[
          { id: 'days' as Mode, label: 'Par jour', icon: <Calendar className="w-4 h-4" /> },
          { id: 'folder' as Mode, label: 'Dossier', icon: <Folder className="w-4 h-4" /> },
        ].map(({ id, label, icon }) => (
          <button
            key={id}
            onClick={() => setMode(id)}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg font-medium transition-colors ${
              mode === id
                ? 'bg-ogmit-accent text-white'
                : 'bg-white/5 text-gray-300 hover:bg-white/10'
            }`}
          >
            {icon}
            {label}
          </button>
        ))}
      </div>

      {/* Selection Panel */}
      <div className="bg-white/5 rounded-xl p-6 space-y-4">
        {mode === 'days' && (
          <>
            <h3 className="font-semibold mb-3">Sélectionner les jours</h3>
            {days.length === 0 ? (
              <p className="text-gray-400">Aucun jour disponible</p>
            ) : (
              <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                {days.map((day) => (
                  <button
                    key={day.day}
                    onClick={() => toggleDay(day.day)}
                    className={`p-3 rounded-lg text-left transition-colors ${
                      selectedDays.includes(day.day)
                        ? 'bg-ogmit-accent/30 border-2 border-ogmit-accent'
                        : 'bg-white/5 border-2 border-transparent hover:bg-white/10'
                    }`}
                  >
                    <div className="font-medium">{day.day}</div>
                    <div className="text-sm text-gray-400">{day.clips_count} clips</div>
                  </button>
                ))}
              </div>
            )}
          </>
        )}

        {mode === 'folder' && (
          <>
            <h3 className="font-semibold mb-3">Chemin du dossier</h3>
            <input
              type="text"
              value={folderPath}
              onChange={(e) => setFolderPath(e.target.value)}
              placeholder="/chemin/vers/rushes"
              className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-ogmit-accent"
            />
            <p className="text-sm text-gray-400">
              Scanne récursivement le dossier pour trouver les fichiers vidéo
            </p>
          </>
        )}
      </div>

      {/* Options */}
      <div className="bg-white/5 rounded-xl p-6 space-y-4">
        <h3 className="font-semibold mb-3">Options</h3>

        <div>
          <label className="block text-sm text-gray-400 mb-1">Nom du projet</label>
          <input
            type="text"
            value={projectName}
            onChange={(e) => setProjectName(e.target.value)}
            placeholder="LRT2026_J01 (optionnel)"
            className="w-full px-4 py-2 bg-white/5 border border-white/10 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-ogmit-accent"
          />
        </div>

        <div className="flex gap-6">
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={includeMarkers}
              onChange={(e) => setIncludeMarkers(e.target.checked)}
              className="w-4 h-4 rounded border-white/20 bg-white/5 text-ogmit-accent focus:ring-ogmit-accent"
            />
            <span className="text-sm">Inclure les marqueurs B3</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={includeProxies}
              onChange={(e) => setIncludeProxies(e.target.checked)}
              className="w-4 h-4 rounded border-white/20 bg-white/5 text-ogmit-accent focus:ring-ogmit-accent"
            />
            <span className="text-sm">Référencer les proxies B2</span>
          </label>
        </div>
      </div>

      {/* Generate Button */}
      <button
        onClick={handleGenerate}
        disabled={status === 'generating'}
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
          </>
        )}
      </button>

      {/* Result */}
      {error && (
        <div className="bg-red-500/20 border border-red-500/50 rounded-xl p-4 flex items-center gap-3">
          <AlertCircle className="w-5 h-5 text-red-400" />
          <span className="text-red-200">{error}</span>
        </div>
      )}

      {result && result.success && (
        <div className="bg-green-500/20 border border-green-500/50 rounded-xl p-6 space-y-4">
          <div className="flex items-center gap-3">
            <CheckCircle className="w-6 h-6 text-green-400" />
            <span className="text-green-200 font-semibold text-lg">Génération réussie!</span>
          </div>

          <div className="grid grid-cols-4 gap-4 text-sm">
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-gray-400">Clips ajoutés</div>
              <div className="text-2xl font-bold">{result.stats.clips_added}</div>
            </div>
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-gray-400">Jours</div>
              <div className="text-2xl font-bold">{result.stats.days_count}</div>
            </div>
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-gray-400">Caméras</div>
              <div className="text-2xl font-bold">{result.stats.cameras_count}</div>
            </div>
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-gray-400">Temps</div>
              <div className="text-2xl font-bold">{result.stats.generation_time_ms}ms</div>
            </div>
          </div>

          <a
            href={getDownloadUrl(result.filename, 'xml')}
            download
            className="flex items-center justify-center gap-2 w-full px-4 py-3 bg-green-600 hover:bg-green-500 rounded-lg font-medium transition-colors"
          >
            <Download className="w-5 h-5" />
            Télécharger {result.filename}
          </a>
        </div>
      )}
    </div>
  );
}
