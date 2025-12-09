// Dialog de modification des métadonnées d'un job
import { useState, useEffect } from 'react';
import type { Job, ConfigLists } from '../../types/api';
import { displayPath } from '../../types/api';
import { fetchConfigLists, previewMetadataUpdate, executeMetadataUpdate } from '../../services/api';
import { useToast } from '../../contexts/ToastContext';
import { X, Save, User, Camera, Calendar, Folder, AlertCircle, CheckCircle, Plus } from 'lucide-react';

interface EditMetadataDialogProps {
  job: Job;
  onClose: () => void;
  onAction?: () => void;
}

export function EditMetadataDialog({ job, onClose, onAction }: EditMetadataDialogProps) {
  const { showToast } = useToast();
  const [loading, setLoading] = useState(false);
  const [configLists, setConfigLists] = useState<ConfigLists | null>(null);

  // Valeurs du formulaire
  const [cadreur, setCadreur] = useState(job.cadreur);
  const [customCadreur, setCustomCadreur] = useState('');
  const [camera, setCamera] = useState(job.camera);
  const [customCamera, setCustomCamera] = useState('');
  const [shootDate, setShootDate] = useState(job.shoot_date);

  // Prévisualisation
  const [preview, setPreview] = useState<{
    valid: boolean;
    new_path?: string;
    changes?: Record<string, { from: string; to: string }>;
    files_count?: number;
    total_size_human?: string;
    error?: string;
  } | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  // Charger les listes de configuration
  useEffect(() => {
    fetchConfigLists()
      .then(setConfigLists)
      .catch(console.error);
  }, []);

  // Déterminer les valeurs finales
  const finalCadreur = cadreur === '__OTHER__' ? customCadreur.toUpperCase().trim() : cadreur;
  const finalCamera = camera === '__OTHER__' ? customCamera.toUpperCase().trim() : camera;

  // Vérifier les changements
  const cadreurChanged = finalCadreur && finalCadreur !== job.cadreur;
  const cameraChanged = finalCamera && finalCamera !== job.camera;
  const dateChanged = shootDate && shootDate !== job.shoot_date;
  const hasChanges = cadreurChanged || cameraChanged || dateChanged;

  // Attente de saisie libre
  const waitingForInput =
    (cadreur === '__OTHER__' && !customCadreur) ||
    (camera === '__OTHER__' && !customCamera);

  // Prévisualiser les changements
  useEffect(() => {
    if (!hasChanges || waitingForInput) {
      setPreview(null);
      return;
    }

    const timer = setTimeout(async () => {
      setPreviewLoading(true);
      try {
        const data: { cadreur?: string; camera?: string; shoot_date?: string } = {};
        if (cadreurChanged) data.cadreur = finalCadreur;
        if (cameraChanged) data.camera = finalCamera;
        if (dateChanged) data.shoot_date = shootDate;

        const result = await previewMetadataUpdate(job.id, data);
        setPreview(result);
      } catch (error) {
        console.error(error);
        setPreview({ valid: false, error: 'Erreur de connexion' });
      } finally {
        setPreviewLoading(false);
      }
    }, 500);

    return () => clearTimeout(timer);
  }, [finalCadreur, finalCamera, shootDate, job.id, job.cadreur, job.camera, job.shoot_date, hasChanges, waitingForInput, cadreurChanged, cameraChanged, dateChanged]);

  const handleSubmit = async () => {
    if (!hasChanges || !preview?.valid) return;

    setLoading(true);
    try {
      const data: { cadreur?: string; camera?: string; shoot_date?: string } = {};
      if (cadreurChanged) data.cadreur = finalCadreur;
      if (cameraChanged) data.camera = finalCamera;
      if (dateChanged) data.shoot_date = shootDate;

      const result = await executeMetadataUpdate(job.id, data);

      if (result.status === 'success') {
        showToast(
          `Métadonnées mises à jour ! ${result.files_moved || 0} fichiers déplacés.`,
          'success',
          '✅'
        );
        onAction?.();
        onClose();
      } else {
        showToast(result.error || 'Erreur inconnue', 'error');
      }
    } catch (error) {
      console.error(error);
      showToast('Erreur lors de la mise à jour', 'error');
    } finally {
      setLoading(false);
    }
  };

  const operators = configLists?.operators || [];
  const cameras = configLists?.cameras || [];
  const maxDaysPast = configLists?.date_config?.max_days_past || 14;

  const minDate = new Date();
  minDate.setDate(minDate.getDate() - maxDaysPast);
  const minDateStr = minDate.toISOString().split('T')[0];
  const todayStr = new Date().toISOString().split('T')[0];

  // Construire les options pour les selects
  const buildOptions = (list: string[], current: string) => {
    const options = [...list];
    if (!options.includes(current)) {
      options.unshift(current);
    }
    return options;
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-ogmit-card border border-ogmit-border rounded-lg shadow-xl max-w-2xl w-full mx-4 max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-ogmit-border sticky top-0 bg-ogmit-card">
          <h2 className="text-lg font-semibold text-ogmit-text">
            Modifier les métadonnées
          </h2>
          <button onClick={onClose} className="p-1 hover:bg-ogmit-border rounded transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Current path - v12.1: displayPath() masque les préfixes techniques */}
        <div className="p-4 border-b border-ogmit-border">
          <div className="flex items-center gap-2 text-sm text-ogmit-text-muted mb-1">
            <Folder className="w-4 h-4" />
            Chemin actuel
          </div>
          <code className="text-xs bg-ogmit-bg px-2 py-1 rounded block break-all">
            {displayPath(job.final_path || job.destination_path)}
          </code>
        </div>

        {/* Form */}
        <div className="p-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Cadreur */}
            <div>
              <label className="flex items-center gap-2 text-sm text-ogmit-text-muted mb-1.5">
                <User className="w-4 h-4" />
                Cadreur — Actuel: <code className="text-xs bg-ogmit-bg px-1 rounded">{job.cadreur}</code>
              </label>
              <select
                value={cadreur}
                onChange={(e) => setCadreur(e.target.value)}
                className="w-full bg-ogmit-bg border border-ogmit-border rounded-lg px-3 py-2 text-ogmit-text focus:outline-none focus:ring-2 focus:ring-ogmit-accent"
              >
                {buildOptions(operators, job.cadreur).map((op) => (
                  <option key={op} value={op}>{op}</option>
                ))}
                <option value="__OTHER__">➕ Autre (saisie libre)</option>
              </select>
              {cadreur === '__OTHER__' && (
                <div className="mt-2 flex items-center gap-2">
                  <Plus className="w-4 h-4 text-ogmit-text-muted" />
                  <input
                    type="text"
                    value={customCadreur}
                    onChange={(e) => setCustomCadreur(e.target.value)}
                    placeholder="NOUVEAU_CADREUR"
                    className="flex-1 bg-ogmit-bg border border-ogmit-border rounded-lg px-3 py-2 text-ogmit-text focus:outline-none focus:ring-2 focus:ring-ogmit-accent"
                  />
                </div>
              )}
            </div>

            {/* Caméra */}
            <div>
              <label className="flex items-center gap-2 text-sm text-ogmit-text-muted mb-1.5">
                <Camera className="w-4 h-4" />
                Caméra — Actuelle: <code className="text-xs bg-ogmit-bg px-1 rounded">{job.camera}</code>
              </label>
              <select
                value={camera}
                onChange={(e) => setCamera(e.target.value)}
                className="w-full bg-ogmit-bg border border-ogmit-border rounded-lg px-3 py-2 text-ogmit-text focus:outline-none focus:ring-2 focus:ring-ogmit-accent"
              >
                {buildOptions(cameras, job.camera).map((cam) => (
                  <option key={cam} value={cam}>{cam}</option>
                ))}
                <option value="__OTHER__">➕ Autre (saisie libre)</option>
              </select>
              {camera === '__OTHER__' && (
                <div className="mt-2 flex items-center gap-2">
                  <Plus className="w-4 h-4 text-ogmit-text-muted" />
                  <input
                    type="text"
                    value={customCamera}
                    onChange={(e) => setCustomCamera(e.target.value)}
                    placeholder="NOUVELLE_CAM"
                    className="flex-1 bg-ogmit-bg border border-ogmit-border rounded-lg px-3 py-2 text-ogmit-text focus:outline-none focus:ring-2 focus:ring-ogmit-accent"
                  />
                </div>
              )}
            </div>
          </div>

          {/* Date */}
          <div className="mt-4">
            <label className="flex items-center gap-2 text-sm text-ogmit-text-muted mb-1.5">
              <Calendar className="w-4 h-4" />
              Date de tournage — Actuelle: <code className="text-xs bg-ogmit-bg px-1 rounded">{job.shoot_date}</code>
            </label>
            <input
              type="date"
              value={shootDate}
              min={minDateStr}
              max={todayStr}
              onChange={(e) => setShootDate(e.target.value)}
              className="w-full bg-ogmit-bg border border-ogmit-border rounded-lg px-3 py-2 text-ogmit-text focus:outline-none focus:ring-2 focus:ring-ogmit-accent"
            />
          </div>

          {/* Preview */}
          <div className="mt-4">
            {waitingForInput && (
              <div className="bg-blue-500/10 border border-blue-500/30 rounded-lg p-3 text-sm text-blue-400">
                ℹ️ Saisissez le nom dans le champ texte ci-dessus.
              </div>
            )}

            {!waitingForInput && !hasChanges && (
              <div className="bg-ogmit-bg border border-ogmit-border rounded-lg p-3 text-sm text-ogmit-text-muted">
                ℹ️ Modifiez au moins un champ pour voir la prévisualisation.
              </div>
            )}

            {!waitingForInput && hasChanges && previewLoading && (
              <div className="bg-ogmit-bg border border-ogmit-border rounded-lg p-3 text-sm text-ogmit-text-muted">
                Chargement de la prévisualisation...
              </div>
            )}

            {!waitingForInput && hasChanges && preview && !previewLoading && (
              <>
                {preview.valid ? (
                  <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-lg p-3 space-y-2">
                    <div className="flex items-center gap-2 text-sm text-emerald-400">
                      <CheckCircle className="w-4 h-4" />
                      Aperçu du nouveau chemin:
                    </div>
                    <code className="text-xs bg-ogmit-bg px-2 py-1 rounded block break-all text-ogmit-text">
                      {preview.new_path}
                    </code>

                    {preview.changes && Object.keys(preview.changes).length > 0 && (
                      <div className="mt-2 text-sm">
                        <div className="text-ogmit-text-muted mb-1">Modifications:</div>
                        {Object.entries(preview.changes).map(([field, change]) => (
                          <div key={field} className="text-ogmit-text">
                            • <strong>{{cadreur: 'Cadreur', camera: 'Caméra', shoot_date: 'Date'}[field] || field}:</strong>{' '}
                            <code className="text-xs bg-ogmit-bg px-1 rounded">{change.from}</code> →{' '}
                            <code className="text-xs bg-emerald-500/20 px-1 rounded">{change.to}</code>
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="mt-2 text-sm text-yellow-400 flex items-center gap-2">
                      <AlertCircle className="w-4 h-4" />
                      Cette action va déplacer <strong>{preview.files_count || 0} fichiers</strong>
                      {preview.total_size_human && <span>({preview.total_size_human})</span>}
                    </div>
                  </div>
                ) : (
                  <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-3 flex items-center gap-2 text-sm text-red-400">
                    <AlertCircle className="w-4 h-4" />
                    {preview.error || 'Erreur de validation'}
                  </div>
                )}
              </>
            )}
          </div>
        </div>

        {/* Actions */}
        <div className="flex gap-2 p-4 border-t border-ogmit-border sticky bottom-0 bg-ogmit-card">
          <button
            onClick={onClose}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-ogmit-border text-ogmit-text rounded-lg hover:bg-ogmit-border/80 transition-colors"
          >
            <X className="w-4 h-4" />
            Annuler
          </button>
          <button
            onClick={handleSubmit}
            disabled={loading || !hasChanges || waitingForInput || !preview?.valid}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-emerald-500 text-white rounded-lg hover:bg-emerald-600 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Save className="w-4 h-4" />
            {loading ? 'Application...' : 'Appliquer les modifications'}
          </button>
        </div>
      </div>
    </div>
  );
}
