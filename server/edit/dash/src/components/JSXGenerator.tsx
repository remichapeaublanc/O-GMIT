import { useState, useEffect } from 'react';
import { FileCode, Download, CheckCircle, AlertCircle, Loader2, Palette } from 'lucide-react';
import { getColorProfiles, generateMasterJSX, getDownloadUrl, getAvailableDays } from '../services/api';
import type { ColorProfile, JSXGenerationResult, AvailableDay, GenerationStatus } from '../types/api';

export default function JSXGenerator() {
  const [colorProfiles, setColorProfiles] = useState<ColorProfile[]>([]);
  const [days, setDays] = useState<AvailableDay[]>([]);
  const [projectName, setProjectName] = useState('');
  const [selectedDay, setSelectedDay] = useState<string>('');
  const [status, setStatus] = useState<GenerationStatus>('idle');
  const [result, setResult] = useState<JSXGenerationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const loadData = async () => {
      try {
        setIsLoading(true);
        const [profilesData, daysData] = await Promise.all([
          getColorProfiles(),
          getAvailableDays()
        ]);
        setColorProfiles(profilesData);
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
    if (!projectName.trim()) {
      setError('Entrez un nom de projet');
      return;
    }

    setStatus('generating');
    setError(null);
    setResult(null);

    try {
      const generationResult = await generateMasterJSX(
        projectName,
        selectedDay || undefined
      );
      setResult(generationResult);
      setStatus(generationResult.success ? 'success' : 'error');
      if (!generationResult.success && generationResult.errors?.length) {
        setError(generationResult.errors.join(', '));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur de génération');
      setStatus('error');
    }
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
        <h2 className="text-2xl font-bold mb-2">Générer un script JSX</h2>
        <p className="text-gray-400">
          Créez un script ExtendScript pour les opérations post-import dans Premiere Pro
        </p>
      </div>

      {/* Color Profiles Info */}
      <div className="bg-white/5 rounded-xl p-6">
        <div className="flex items-center gap-2 mb-4">
          <Palette className="w-5 h-5 text-ogmit-accent" />
          <h3 className="font-semibold">Profils colorimétriques disponibles</h3>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {colorProfiles.map((profile) => (
            <div
              key={profile.bin_name}
              className="bg-white/5 rounded-lg p-3"
            >
              <div className="font-medium text-sm">{profile.bin_name}</div>
              <div className="text-xs text-gray-400">{profile.color_space}</div>
              {profile.preset_name && (
                <div className="text-xs text-ogmit-accent mt-1">{profile.preset_name}</div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Generation Options */}
      <div className="bg-white/5 rounded-xl p-6 space-y-4">
        <h3 className="font-semibold mb-3">Configuration du script</h3>

        <div>
          <label className="block text-sm text-gray-400 mb-1">
            Nom du projet <span className="text-red-400">*</span>
          </label>
          <input
            type="text"
            value={projectName}
            onChange={(e) => setProjectName(e.target.value)}
            placeholder="LRT2026_J01"
            className="w-full px-4 py-2 bg-white/5 border border-white/10 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:border-ogmit-accent"
          />
        </div>

        <div>
          <label className="block text-sm text-gray-400 mb-1">
            Jour de tournage (optionnel)
          </label>
          <select
            value={selectedDay}
            onChange={(e) => setSelectedDay(e.target.value)}
            className="w-full px-4 py-2 bg-white/5 border border-white/10 rounded-lg text-white focus:outline-none focus:border-ogmit-accent"
          >
            <option value="">Tous les jours</option>
            {days.map((day) => (
              <option key={day.day} value={day.day}>
                {day.day} ({day.clips_count} clips)
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* What the script does */}
      <div className="bg-blue-500/10 border border-blue-500/30 rounded-xl p-6">
        <h3 className="font-semibold mb-3 text-blue-200">Le script effectuera :</h3>
        <ul className="space-y-2 text-sm text-gray-300">
          <li className="flex items-center gap-2">
            <CheckCircle className="w-4 h-4 text-blue-400" />
            Attachement automatique des proxies aux originaux
          </li>
          <li className="flex items-center gap-2">
            <CheckCircle className="w-4 h-4 text-blue-400" />
            Identification des pistes audio LTC à muter
          </li>
          <li className="flex items-center gap-2">
            <CheckCircle className="w-4 h-4 text-blue-400" />
            Instructions pour application des LUTs par bin
          </li>
        </ul>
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
            <FileCode className="w-5 h-5" />
            Générer le script JSX
          </>
        )}
      </button>

      {/* Error */}
      {error && (
        <div className="bg-red-500/20 border border-red-500/50 rounded-xl p-4 flex items-center gap-3">
          <AlertCircle className="w-5 h-5 text-red-400" />
          <span className="text-red-200">{error}</span>
        </div>
      )}

      {/* Result */}
      {result && result.success && (
        <div className="bg-green-500/20 border border-green-500/50 rounded-xl p-6 space-y-4">
          <div className="flex items-center gap-3">
            <CheckCircle className="w-6 h-6 text-green-400" />
            <span className="text-green-200 font-semibold text-lg">Script généré!</span>
          </div>

          <div className="grid grid-cols-3 gap-4 text-sm">
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-gray-400">Proxies</div>
              <div className="text-2xl font-bold">{result.proxy_count}</div>
            </div>
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-gray-400">LTC clips</div>
              <div className="text-2xl font-bold">{result.ltc_clips_count}</div>
            </div>
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-gray-400">Profils couleur</div>
              <div className="text-2xl font-bold">{result.color_profiles_count}</div>
            </div>
          </div>

          <a
            href={getDownloadUrl(result.filename, 'jsx')}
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
