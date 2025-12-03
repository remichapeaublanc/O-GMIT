// Formulaire de création de job (Agent macOS)
import { useState, useEffect, useMemo } from 'react';
import type { Job, Drive, ConfigLists, AvailableCard } from '../types/api';
import { createJob, fetchConfigWithProjects, fetchAvailableCards, addOfficialEntry } from '../services/api';
import { useToast } from '../contexts/ToastContext';
import {
  Monitor,
  Disc,
  Calendar,
  User,
  Camera,
  Folder,
  ChevronDown,
  ChevronUp,
  Rocket,
  Plus,
} from 'lucide-react';

interface CreateJobFormProps {
  drives: Record<string, Drive[]>;
  heartbeats: Record<string, number>;
  jobs: Job[];
  onJobCreated?: () => void;
  onResumeDialog?: (job: Job, params: CreateJobParams) => void;
  onDuplicateDialog?: (card: AvailableCard, params: CreateJobParams) => void;
  onDeltaDialog?: (card: AvailableCard, params: CreateJobParams) => void;
}

interface CreateJobParams {
  agent_id: string;
  drive_mountpoint: string;
  project_name: string;
  cadreur: string;
  camera: string;
  shoot_date: string;
}

const AGENT_TIMEOUT_SECONDS = 30;
const BUSY_STATUSES = new Set([
  'PENDING', 'RUNNING', 'PAUSED', 'CANCELLING', 'PAUSING',
  'RESUMING', 'VERIFYING_SERVER', 'DISCONNECTED'
]);

// Helper pour formater le nom de l'agent
function cleanAgentName(raw: string): string {
  if (!raw) return 'Inconnu';
  // Retirer les suffixes hash avec tiret: "-abc123" (4-6 caractères hexa en fin de nom)
  return raw.replace(/-[a-fA-F0-9]{4,6}$/, '').trim() || 'Inconnu';
}

// v11.0.0 DATE02: Helper pour obtenir la date locale au format YYYY-MM-DD
// Évite le problème de toISOString() qui utilise UTC et peut décaler d'un jour
function getLocalDateString(date: Date = new Date()): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

// v11.0.0 DATE01: Valide qu'une date est dans la plage autorisée
function isValidDate(dateStr: string, minDate: string, maxDate: string): boolean {
  if (!dateStr || dateStr.length !== 10) return false;
  // Vérifier le format YYYY-MM-DD
  const regex = /^\d{4}-\d{2}-\d{2}$/;
  if (!regex.test(dateStr)) return false;
  // Vérifier que la date est parseable
  const date = new Date(dateStr);
  if (isNaN(date.getTime())) return false;
  // Vérifier la plage
  return dateStr >= minDate && dateStr <= maxDate;
}

export function CreateJobForm({
  drives,
  heartbeats,
  jobs,
  onJobCreated,
  onResumeDialog,
  onDuplicateDialog,
  onDeltaDialog,
}: CreateJobFormProps) {
  const { showToast } = useToast();
  const [expanded, setExpanded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [configLists, setConfigLists] = useState<ConfigLists | null>(null);

  // Champs du formulaire
  const [selectedDrive, setSelectedDrive] = useState('');
  const [cadreur, setCadreur] = useState('');
  const [customCadreur, setCustomCadreur] = useState('');
  const [camera, setCamera] = useState('');
  const [customCamera, setCustomCamera] = useState('');
  const [shootDate, setShootDate] = useState(() => {
    return getLocalDateString();  // v11.0.0 DATE02: Utiliser date locale
  });
  const [project, setProject] = useState('');

  // Charger les listes de configuration (avec projets depuis /config/client)
  useEffect(() => {
    fetchConfigWithProjects()
      .then(setConfigLists)
      .catch(console.error);
  }, []);

  // Calculer les drives disponibles
  const availableDrives = useMemo(() => {
    const now = Date.now() / 1000;
    const activeAgents = Object.entries(heartbeats)
      .filter(([, ts]) => now - ts < AGENT_TIMEOUT_SECONDS)
      .map(([id]) => id);

    // Drives occupés par des jobs en cours
    const busyDrives = new Set(
      jobs
        .filter((j) => BUSY_STATUSES.has(j.status) && !j.archived)
        .map((j) => `${j.agent_id}|${j.drive_mountpoint}`)
    );

    const result: { label: string; agentId: string; mountpoint: string }[] = [];

    for (const agentId of activeAgents) {
      const agentDrives = drives[agentId] || [];
      for (const d of agentDrives) {
        const key = `${agentId}|${d.mountpoint}`;
        if (!busyDrives.has(key)) {
          const usedStr = d.used_gb < 1 ? d.used_gb.toFixed(2) : d.used_gb.toFixed(0);
          const totalStr = d.size_gb < 1 ? d.size_gb.toFixed(2) : d.size_gb.toFixed(0);
          result.push({
            label: `[${cleanAgentName(agentId)}] ${d.name} (${usedStr}/${totalStr} Go)`,
            agentId,
            mountpoint: d.mountpoint,
          });
        }
      }
    }

    return result;
  }, [drives, heartbeats, jobs]);

  // Initialiser les valeurs par défaut
  useEffect(() => {
    if (configLists) {
      if (!cadreur && configLists.operators?.length) {
        setCadreur(configLists.operators[0]);
      }
      if (!camera && configLists.cameras?.length) {
        setCamera(configLists.cameras[0]);
      }
      // Utiliser default_project ou le premier projet disponible
      if (!project) {
        if (configLists.default_project) {
          setProject(configLists.default_project);
        } else if (configLists.projects?.length) {
          setProject(configLists.projects[0]);
        }
      }
    }
  }, [configLists, cadreur, camera, project]);

  // Trouver un job FAILED pour un drive
  // v10.19.6: RESUME_AVAILABLE/REPAIR_AVAILABLE n'existent plus
  // Les jobs restent FAILED/CORRUPTED avec source_card_available=true
  // v11.1.0: Ignorer uniquement les jobs supprimés (visible=false), pas les archivés
  // L'utilisateur doit supprimer un job pour l'ignorer définitivement lors d'une reprise
  const findFailedJob = (agentId: string, mountpoint: string): Job | undefined => {
    const RESUMABLE_STATUSES = new Set([
      'FAILED', 'TRANSFER_ERROR', 'CORRUPTED', 'CANCELLED'
    ]);
    return [...jobs].reverse().find(
      (j) =>
        j.agent_id === agentId &&
        j.drive_mountpoint === mountpoint &&
        RESUMABLE_STATUSES.has(j.status) &&
        j.visible !== false
    );
  };

  const handleSubmit = async () => {
    if (!selectedDrive) {
      showToast('Veuillez sélectionner une source', 'warning');
      return;
    }

    const drive = availableDrives.find((d) => `${d.agentId}|${d.mountpoint}` === selectedDrive);
    if (!drive) {
      showToast('Source invalide', 'error');
      return;
    }

    // v11.1.0: Vérifier que l'agent est toujours connecté avant de créer le job
    const now = Date.now() / 1000;
    const agentHeartbeat = heartbeats[drive.agentId];
    if (!agentHeartbeat || now - agentHeartbeat > AGENT_TIMEOUT_SECONDS) {
      showToast('Agent déconnecté - veuillez reconnecter l\'agent macOS', 'error');
      return;
    }

    const finalCadreur = cadreur === '__OTHER__' ? customCadreur.toUpperCase().trim() : cadreur;
    const finalCamera = camera === '__OTHER__' ? customCamera.toUpperCase().trim() : camera;

    if (!finalCadreur) {
      showToast('Veuillez entrer un nom de cadreur', 'warning');
      return;
    }
    if (!finalCamera) {
      showToast('Veuillez entrer un nom de caméra', 'warning');
      return;
    }
    // v11.0.0 DATE01: Validation de la date
    if (!isValidDate(shootDate, minDateStr, todayStr)) {
      showToast(`Date invalide (doit être entre ${minDateStr} et ${todayStr})`, 'warning');
      return;
    }

    const params: CreateJobParams = {
      agent_id: drive.agentId,
      drive_mountpoint: drive.mountpoint,
      project_name: project,
      cadreur: finalCadreur,
      camera: finalCamera,
      shoot_date: shootDate,
    };

    // Vérifier s'il y a un job FAILED pour cette carte
    const failedJob = findFailedJob(drive.agentId, drive.mountpoint);
    if (failedJob && onResumeDialog) {
      onResumeDialog(failedJob, params);
      return;
    }

    // Vérifier les cartes disponibles (DUPLICATE, DELTA)
    try {
      const { cards } = await fetchAvailableCards();
      const duplicateCard = cards.find(
        (c) => c.agent_id === drive.agentId && c.mountpoint === drive.mountpoint && c.status === 'DUPLICATE'
      );
      if (duplicateCard && onDuplicateDialog) {
        onDuplicateDialog(duplicateCard, params);
        return;
      }

      const deltaCard = cards.find(
        (c) => c.agent_id === drive.agentId && c.mountpoint === drive.mountpoint && c.status === 'DELTA_AVAILABLE'
      );
      if (deltaCard && onDeltaDialog) {
        onDeltaDialog(deltaCard, params);
        return;
      }
    } catch (error) {
      console.error('Erreur fetch available cards:', error);
    }

    // Créer le job normalement
    setLoading(true);
    try {
      // Ajouter le cadreur/caméra aux listes si nouveau
      if (cadreur === '__OTHER__' && finalCadreur) {
        try {
          await addOfficialEntry('operators', finalCadreur);
          showToast(`Cadreur '${finalCadreur}' ajouté`, 'success', '👤');
        } catch { /* ignore */ }
      }
      if (camera === '__OTHER__' && finalCamera) {
        try {
          await addOfficialEntry('cameras', finalCamera);
          showToast(`Caméra '${finalCamera}' ajoutée`, 'success', '📷');
        } catch { /* ignore */ }
      }

      await createJob({
        ...params,
        prescan_validated: true,
      } as Parameters<typeof createJob>[0]);

      showToast('Ordre de copie envoyé !', 'success', '🚀');
      onJobCreated?.();

      // Reset form
      setSelectedDrive('');
    } catch (error) {
      console.error('Erreur création job:', error);
      showToast('Erreur lors de la création du job', 'error');
    } finally {
      setLoading(false);
    }
  };

  const operators = configLists?.operators || [];
  const cameras = configLists?.cameras || [];
  const projects = configLists?.projects || [];
  const maxDaysPast = configLists?.date_config?.max_days_past || 14;

  // v11.0.0 DATE02: Utiliser date locale pour éviter décalage UTC
  const minDate = new Date();
  minDate.setDate(minDate.getDate() - maxDaysPast);
  const minDateStr = getLocalDateString(minDate);
  const todayStr = getLocalDateString();

  return (
    <div className="bg-ogmit-card rounded-lg border border-ogmit-border">
      {/* Header */}
      <button
        className="w-full p-4 flex items-center justify-between hover:bg-ogmit-card-hover transition-colors"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-center gap-2">
          <Monitor className="w-5 h-5 text-ogmit-accent" />
          <span className="font-medium text-ogmit-text">Agent macOS (classique)</span>
          {availableDrives.length > 0 && (
            <span className="text-xs bg-emerald-500/20 text-emerald-400 px-2 py-0.5 rounded-full">
              {availableDrives.length} carte{availableDrives.length > 1 ? 's' : ''} disponible{availableDrives.length > 1 ? 's' : ''}
            </span>
          )}
        </div>
        {expanded ? <ChevronUp className="w-5 h-5" /> : <ChevronDown className="w-5 h-5" />}
      </button>

      {/* Formulaire */}
      {expanded && (
        <div className="p-4 pt-0 border-t border-ogmit-border">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
            {/* Colonne gauche */}
            <div className="space-y-4">
              {/* Source */}
              <div>
                <label className="flex items-center gap-2 text-sm text-ogmit-text-muted mb-1.5">
                  <Disc className="w-4 h-4" />
                  Sources disponibles
                </label>
                <select
                  value={selectedDrive}
                  onChange={(e) => setSelectedDrive(e.target.value)}
                  className="w-full bg-ogmit-bg border border-ogmit-border rounded-lg px-3 py-2 text-ogmit-text focus:outline-none focus:ring-2 focus:ring-ogmit-accent"
                >
                  <option value="">
                    {availableDrives.length === 0
                      ? '⚠️ Aucune carte détectée...'
                      : 'Sélectionner une source'}
                  </option>
                  {availableDrives.map((d) => (
                    <option key={`${d.agentId}|${d.mountpoint}`} value={`${d.agentId}|${d.mountpoint}`}>
                      {d.label}
                    </option>
                  ))}
                </select>
              </div>

              {/* Date */}
              <div>
                <label className="flex items-center gap-2 text-sm text-ogmit-text-muted mb-1.5">
                  <Calendar className="w-4 h-4" />
                  Date de tournage
                </label>
                <input
                  type="date"
                  value={shootDate}
                  min={minDateStr}
                  max={todayStr}
                  onChange={(e) => setShootDate(e.target.value)}
                  className={`w-full bg-ogmit-bg border rounded-lg px-3 py-2 text-ogmit-text focus:outline-none focus:ring-2 focus:ring-ogmit-accent ${
                    isValidDate(shootDate, minDateStr, todayStr)
                      ? 'border-ogmit-border'
                      : 'border-red-500/50 ring-1 ring-red-500/30'
                  }`}
                />
                {/* v11.0.0 DATE01: Message d'erreur si date invalide */}
                {!isValidDate(shootDate, minDateStr, todayStr) && shootDate && (
                  <p className="text-xs text-red-400 mt-1">
                    Date hors plage ({minDateStr} à {todayStr})
                  </p>
                )}
              </div>

              {/* Projet (si plusieurs) */}
              {projects.length > 1 && (
                <div>
                  <label className="flex items-center gap-2 text-sm text-ogmit-text-muted mb-1.5">
                    <Folder className="w-4 h-4" />
                    Projet
                  </label>
                  <select
                    value={project}
                    onChange={(e) => setProject(e.target.value)}
                    className="w-full bg-ogmit-bg border border-ogmit-border rounded-lg px-3 py-2 text-ogmit-text focus:outline-none focus:ring-2 focus:ring-ogmit-accent"
                  >
                    {projects.map((p) => (
                      <option key={p} value={p}>{p}</option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            {/* Colonne droite */}
            <div className="space-y-4">
              {/* Cadreur */}
              <div>
                <label className="flex items-center gap-2 text-sm text-ogmit-text-muted mb-1.5">
                  <User className="w-4 h-4" />
                  Cadreur
                </label>
                <select
                  value={cadreur}
                  onChange={(e) => setCadreur(e.target.value)}
                  className="w-full bg-ogmit-bg border border-ogmit-border rounded-lg px-3 py-2 text-ogmit-text focus:outline-none focus:ring-2 focus:ring-ogmit-accent"
                >
                  {operators.map((op) => (
                    <option key={op} value={op}>{op}</option>
                  ))}
                  <option value="__OTHER__">➕ Autre...</option>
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
                  Caméra
                </label>
                <select
                  value={camera}
                  onChange={(e) => setCamera(e.target.value)}
                  className="w-full bg-ogmit-bg border border-ogmit-border rounded-lg px-3 py-2 text-ogmit-text focus:outline-none focus:ring-2 focus:ring-ogmit-accent"
                >
                  {cameras.map((cam) => (
                    <option key={cam} value={cam}>{cam}</option>
                  ))}
                  <option value="__OTHER__">➕ Autre...</option>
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
          </div>

          {/* Bouton lancer */}
          <button
            onClick={handleSubmit}
            disabled={loading || availableDrives.length === 0}
            className="mt-4 w-full flex items-center justify-center gap-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-gray-600 disabled:cursor-not-allowed text-white font-medium py-3 px-4 rounded-lg transition-colors"
          >
            <Rocket className="w-5 h-5" />
            {loading ? 'Envoi en cours...' : 'Lancer la sauvegarde'}
          </button>
        </div>
      )}
    </div>
  );
}
