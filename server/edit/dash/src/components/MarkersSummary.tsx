import { useState, useEffect } from 'react';
import { Tag, Star, User, Camera, Loader2, RefreshCw, AlertCircle, Info } from 'lucide-react';
import { getMarkersSummary, getMarkersPreview, getAvailableDays, getAvailableCameras } from '../services/api';
import type { MarkersSummary as MarkersSummaryType, Marker, AvailableDay, AvailableCamera } from '../types/api';

export default function MarkersSummary() {
  const [summary, setSummary] = useState<MarkersSummaryType | null>(null);
  const [markers, setMarkers] = useState<Marker[]>([]);
  const [days, setDays] = useState<AvailableDay[]>([]);
  const [cameras, setCameras] = useState<AvailableCamera[]>([]);
  const [selectedDay, setSelectedDay] = useState<string>('');
  const [selectedCamera, setSelectedCamera] = useState<string>('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      setIsLoading(true);
      setError(null);

      // Charger jours/caméras en premier (toujours disponible)
      const [daysData, camerasData] = await Promise.all([
        getAvailableDays(),
        getAvailableCameras()
      ]);
      setDays(daysData);
      setCameras(camerasData);

      // Charger les marqueurs (peut échouer si pas de permission)
      try {
        const [summaryData, previewData] = await Promise.all([
          getMarkersSummary(selectedDay || undefined, selectedCamera || undefined),
          getMarkersPreview(selectedDay || undefined, selectedCamera || undefined, 10)
        ]);
        setSummary(summaryData);
        setMarkers(previewData.markers || []);
      } catch (markersErr: any) {
        // Erreur spécifique aux marqueurs
        if (markersErr.status === 403 || markersErr.status === 401) {
          setError('Permission insuffisante pour voir les marqueurs');
        } else {
          setError('Impossible de charger les marqueurs B3');
        }
        console.error('Failed to load markers:', markersErr);
      }
    } catch (err) {
      setError('Erreur de connexion au serveur');
      console.error('Failed to load data:', err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [selectedDay, selectedCamera]);

  const renderStars = (rating: number) => {
    return '★'.repeat(rating) + '☆'.repeat(5 - rating);
  };

  if (isLoading && !summary) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-8 h-8 animate-spin text-ogmit-accent" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold mb-2">Marqueurs B3</h2>
          <p className="text-gray-400">
            Notes de terrain converties en marqueurs FCP7
          </p>
        </div>
        <button
          onClick={loadData}
          disabled={isLoading}
          className="p-2 text-gray-400 hover:text-white transition-colors"
        >
          <RefreshCw className={`w-5 h-5 ${isLoading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {/* Error message */}
      {error && (
        <div className="bg-red-500/20 border border-red-500/50 rounded-xl p-4 flex items-center gap-3">
          <AlertCircle className="w-5 h-5 text-red-400 flex-shrink-0" />
          <span className="text-red-200">{error}</span>
        </div>
      )}

      {/* Empty state - no B3 notes available */}
      {!error && summary && summary.total === 0 && (
        <div className="bg-ogmit-accent/10 border border-ogmit-accent/30 rounded-xl p-6 text-center">
          <Info className="w-12 h-12 text-ogmit-accent mx-auto mb-4" />
          <h3 className="text-lg font-semibold text-ogmit-text mb-2">Aucun marqueur disponible</h3>
          <p className="text-gray-400">
            Les marqueurs sont générés à partir des notes de terrain B3.<br />
            Créez des notes depuis la PWA Notes pour les voir apparaître ici.
          </p>
        </div>
      )}

      {/* Filters */}
      <div className="flex gap-4">
        <div className="flex-1">
          <label className="block text-sm text-gray-400 mb-1">Filtrer par jour</label>
          <select
            value={selectedDay}
            onChange={(e) => setSelectedDay(e.target.value)}
            className="w-full px-4 py-2 bg-white/5 border border-white/10 rounded-lg text-white focus:outline-none focus:border-ogmit-accent"
          >
            <option value="">Tous les jours</option>
            {days.map((day) => (
              <option key={day.day} value={day.day}>{day.day}</option>
            ))}
          </select>
        </div>
        <div className="flex-1">
          <label className="block text-sm text-gray-400 mb-1">Filtrer par caméra</label>
          <select
            value={selectedCamera}
            onChange={(e) => setSelectedCamera(e.target.value)}
            className="w-full px-4 py-2 bg-white/5 border border-white/10 rounded-lg text-white focus:outline-none focus:border-ogmit-accent"
          >
            <option value="">Toutes les caméras</option>
            {cameras.map((cam) => (
              <option key={cam.camera} value={cam.camera}>{cam.camera}</option>
            ))}
          </select>
        </div>
      </div>

      {summary && summary.total > 0 && (
        <>
          {/* Stats */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="bg-white/5 rounded-xl p-4">
              <div className="flex items-center gap-2 text-gray-400 mb-2">
                <Tag className="w-4 h-4" />
                <span className="text-sm">Total</span>
              </div>
              <div className="text-3xl font-bold">{summary.total}</div>
            </div>

            <div className="bg-green-500/10 rounded-xl p-4">
              <div className="flex items-center gap-2 text-green-400 mb-2">
                <Star className="w-4 h-4" />
                <span className="text-sm">Notes 4-5★</span>
              </div>
              <div className="text-3xl font-bold text-green-400">{summary.good_notes}</div>
            </div>

            <div className="bg-white/5 rounded-xl p-4">
              <div className="flex items-center gap-2 text-gray-400 mb-2">
                <User className="w-4 h-4" />
                <span className="text-sm">Opérateurs</span>
              </div>
              <div className="text-3xl font-bold">{Object.keys(summary.by_operator).length}</div>
            </div>

            <div className="bg-white/5 rounded-xl p-4">
              <div className="flex items-center gap-2 text-gray-400 mb-2">
                <Camera className="w-4 h-4" />
                <span className="text-sm">Caméras</span>
              </div>
              <div className="text-3xl font-bold">{Object.keys(summary.by_camera).length}</div>
            </div>
          </div>

          {/* Rating Distribution */}
          <div className="bg-white/5 rounded-xl p-6">
            <h3 className="font-semibold mb-4">Distribution par rating</h3>
            <div className="space-y-2">
              {[5, 4, 3, 2, 1, 0].map((rating) => {
                const count = summary.by_rating[rating] || 0;
                const percentage = summary.total > 0 ? (count / summary.total) * 100 : 0;
                return (
                  <div key={rating} className="flex items-center gap-3">
                    <span className="w-24 text-sm text-yellow-400">{renderStars(rating)}</span>
                    <div className="flex-1 bg-white/10 rounded-full h-4 overflow-hidden">
                      <div
                        className="h-full bg-ogmit-accent transition-all"
                        style={{ width: `${percentage}%` }}
                      />
                    </div>
                    <span className="w-12 text-sm text-right">{count}</span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* By Operator */}
          {Object.keys(summary.by_operator).length > 0 && (
            <div className="bg-white/5 rounded-xl p-6">
              <h3 className="font-semibold mb-4">Par opérateur</h3>
              <div className="flex flex-wrap gap-2">
                {Object.entries(summary.by_operator).map(([operator, count]) => (
                  <span
                    key={operator}
                    className="px-3 py-1 bg-ogmit-blue/50 rounded-full text-sm"
                  >
                    {operator}: {count}
                  </span>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {/* Preview */}
      {markers.length > 0 && (
        <div className="bg-white/5 rounded-xl p-6">
          <h3 className="font-semibold mb-4">Aperçu des marqueurs</h3>
          <div className="space-y-2">
            {markers.map((marker, idx) => (
              <div
                key={idx}
                className="bg-white/5 rounded-lg p-3 flex items-start gap-3"
              >
                <span className="text-yellow-400 text-sm">{renderStars(marker.rating)}</span>
                <div className="flex-1 min-w-0">
                  <div className="font-medium text-sm truncate">{marker.name}</div>
                  {marker.operator && (
                    <div className="text-xs text-gray-400">{marker.operator}</div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
