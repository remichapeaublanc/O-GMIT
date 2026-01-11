import { useState, useEffect, useCallback } from 'react'
import { RefreshCw, Filter, Search, Link2, FileText, Clock, LogOut, Cpu, Monitor, Thermometer, ArrowDownToLine, ArrowUpFromLine } from 'lucide-react'
import NotesList from './components/NotesList'
import NoteDetailModal from './components/NoteDetailModal'
import NoteEditModal from './components/NoteEditModal'
import TimelineView from './components/TimelineView'
import LinkingModal from './components/LinkingModal'
import { LoginForm } from './components/LoginForm'
import { useApi } from './hooks/useApi'
import { isAuthenticated, logout, getUserName, setUserName, getUserRole, setUserRole, validateToken, getToken } from './services/api'

// Types
export interface Note {
  id: string
  content: string
  operator: string
  camera: string | null
  day: string
  rating: number
  time: string | null
  time_of_day: string | null
  other_operators: string[]
  competitors: string[]
  location_tags: string[]
  custom_tags: string[]
  latitude: number | null
  longitude: number | null
  gps_accuracy: number | null
  scene: string | null
  shot: string | null
  created_at: string
  updated_at: string
  linked_task_id: string | null
  linked_file_id: string | null
  match_confidence: string | null
  device_id: string | null
}

export interface Task {
  id: string
  name: string
  source_path: string
  status: string
  operator: string | null
  camera: string | null
  day: string | null
}

export interface Stats {
  total_notes: number
  unlinked_notes: number
  linked_notes: number
  notes_by_operator: Record<string, number>
  notes_by_day: Record<string, number>
  notes_by_confidence: Record<string, number>
  recent_syncs: number
}

// v1.1.0: Stats système Unraid
interface SystemStats {
  status: string
  cpu_percent: number
  gpu_percent: number
  temp_cpu: number | null
  temp_mb: number | null
  temp_nvme: number | null
  net_rx_speed: number
  net_tx_speed: number
  disk_used_bytes: number
  disk_total_bytes: number
  timestamp?: string
  error?: string
}

// Formater les bytes/s en format lisible
function formatSpeed(bytesPerSecond: number): string {
  if (bytesPerSecond < 1024) return `${bytesPerSecond}o/s`
  if (bytesPerSecond < 1024 * 1024) return `${(bytesPerSecond / 1024).toFixed(0)}K/s`
  if (bytesPerSecond < 1024 * 1024 * 1024) return `${(bytesPerSecond / (1024 * 1024)).toFixed(1)}M/s`
  return `${(bytesPerSecond / (1024 * 1024 * 1024)).toFixed(2)}G/s`
}

// Couleur réseau selon le débit
function getNetworkColor(bytesPerSecond: number): string {
  const MB = 1024 * 1024
  if (bytesPerSecond < 100 * MB) return 'text-emerald-400'
  if (bytesPerSecond < 800 * MB) return 'text-orange-400'
  return 'text-red-400'
}

// Barre de charge horizontale
function LoadBar({ value, label, icon: Icon }: {
  value: number | null
  label: string
  icon: React.ComponentType<{ className?: string }>
}) {
  if (value === null) return null

  const getColor = (v: number) => {
    if (v < 50) return 'bg-emerald-500'
    if (v < 80) return 'bg-orange-500'
    return 'bg-red-500'
  }

  const getTextColor = (v: number) => {
    if (v < 50) return 'text-emerald-400'
    if (v < 80) return 'text-orange-400'
    return 'text-red-400'
  }

  return (
    <div className="flex items-center gap-1" title={`${label}: ${value.toFixed(0)}%`}>
      <Icon className={`w-3 h-3 ${getTextColor(value)}`} />
      <div className="relative w-12 h-4 bg-gray-700 rounded-sm overflow-hidden">
        <div
          className={`h-full transition-all duration-300 ${getColor(value)}`}
          style={{ width: `${Math.min(100, value)}%` }}
        />
        <span className="absolute inset-0 flex items-center justify-center text-[9px] font-bold text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.8)]">
          {value.toFixed(0)}%
        </span>
      </div>
    </div>
  )
}

type View = 'list' | 'timeline'
type FilterType = 'all' | 'unlinked' | 'linked' | 'high_rating'

function App() {
  // Auth state - SSO: récupérer le nom et rôle depuis les cookies partagés
  const [authenticated, setAuthenticated] = useState(isAuthenticated())
  const [userName, setUserNameState] = useState(getUserName() || '')
  const [userRole, setUserRoleState] = useState(getUserRole() || '')

  // v13.0: Revalidation auto-login si cookies manquants (accès IP)
  useEffect(() => {
    const revalidateAuth = async () => {
      if (!authenticated) return;

      const savedName = getUserName();
      const savedRole = getUserRole();

      // Si nom OU rôle manquant, revalider via API
      if (!savedName || !savedRole) {
        const token = getToken();
        if (token) {
          try {
            const result = await validateToken(token);
            if (result.valid && result.name) {
              setUserName(result.name);
              setUserNameState(result.name);
              if (result.role) {
                setUserRole(result.role);
                setUserRoleState(result.role);
              }
            }
          } catch (err) {
            console.error('[SSO/B3] Revalidation error:', err);
          }
        }
      }
    };

    revalidateAuth();
  }, [authenticated]);

  // Dashboard state
  const [view, setView] = useState<View>('timeline')
  const [notes, setNotes] = useState<Note[]>([])
  const [stats, setStats] = useState<Stats | null>(null)
  const [tasks, setTasks] = useState<Task[]>([])
  const [selectedNote, setSelectedNote] = useState<Note | null>(null)
  const [detailNote, setDetailNote] = useState<Note | null>(null)
  const [editingNote, setEditingNote] = useState<Note | null>(null)
  const [linkingNote, setLinkingNote] = useState<Note | null>(null)
  const [filter, setFilter] = useState<FilterType>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [operatorFilter, setOperatorFilter] = useState<string>('')
  const [dayFilter, setDayFilter] = useState<string>('')
  const [isLoading, setIsLoading] = useState(true)
  const [systemStats, setSystemStats] = useState<SystemStats | null>(null)

  const { fetchNotes, fetchStats, fetchTasks, linkNoteToTask, autoMatch, updateNote, fetchSystemStats } = useApi()

  // Login handler - SSO: stocker le nom et rôle dans les cookies partagés
  const handleLoginSuccess = (name: string, role?: string) => {
    setUserName(name)  // Cookie SSO
    setUserNameState(name)  // State local
    if (role) {
      setUserRole(role)  // Cookie SSO
      setUserRoleState(role)  // State local
    }
    setAuthenticated(true)
  }

  // Logout handler - SSO: supprime les cookies partagés
  const handleLogout = () => {
    logout()  // Supprime cookies SSO
    setAuthenticated(false)
    setUserNameState('')
    setUserRoleState('')
  }

  // Si non authentifié, afficher le formulaire de connexion
  if (!authenticated) {
    return <LoginForm onLoginSuccess={handleLoginSuccess} />
  }

  // Charger les données
  const loadData = useCallback(async () => {
    setIsLoading(true)
    try {
      const [notesData, statsData, tasksData, sysStats] = await Promise.all([
        fetchNotes({ filter, operator: operatorFilter, day: dayFilter }),
        fetchStats(),
        fetchTasks(),
        fetchSystemStats()
      ])
      setNotes(notesData)
      setStats(statsData)
      setTasks(tasksData)
      setSystemStats(sysStats)
    } catch (error) {
      console.error('Erreur chargement données:', error)
    } finally {
      setIsLoading(false)
    }
  }, [filter, operatorFilter, dayFilter, fetchNotes, fetchStats, fetchTasks, fetchSystemStats])

  useEffect(() => {
    loadData()
  }, [loadData])

  // Filtrer les notes par recherche (tous les champs)
  const filteredNotes = notes.filter(note => {
    if (!searchQuery) return true
    const query = searchQuery.toLowerCase()
    return (
      // Description
      note.content.toLowerCase().includes(query) ||
      // Opérateur
      note.operator.toLowerCase().includes(query) ||
      // Caméra
      (note.camera && note.camera.toLowerCase().includes(query)) ||
      // Heure
      (note.time && note.time.includes(query)) ||
      // Numéros participants
      note.competitors.some(c => c.toLowerCase().includes(query)) ||
      // Autres cadreurs
      note.other_operators.some(op => op.toLowerCase().includes(query)) ||
      // Tags de lieu
      note.location_tags.some(t => t.toLowerCase().includes(query)) ||
      // Tags personnalisés
      note.custom_tags.some(t => t.toLowerCase().includes(query))
    )
  })

  // Gérer le lien manuel
  const handleLink = async (noteId: string, taskId: string) => {
    try {
      await linkNoteToTask(noteId, taskId)
      setLinkingNote(null)
      loadData()
    } catch (error) {
      console.error('Erreur liaison:', error)
    }
  }

  // Lancer l'auto-match
  const handleAutoMatch = async () => {
    try {
      setIsLoading(true)
      await autoMatch()
      loadData()
    } catch (error) {
      console.error('Erreur auto-match:', error)
    }
  }

  // Mettre a jour une note
  const handleUpdateNote = async (noteId: string, updates: Partial<Note>) => {
    await updateNote(noteId, updates)
    setEditingNote(null)
    loadData()
  }

  // Obtenir les opérateurs uniques
  const operators = [...new Set(notes.map(n => n.operator))].filter(Boolean).sort()

  // Obtenir les jours uniques
  const days = [...new Set(notes.map(n => n.day))].filter(Boolean).sort().reverse()

  return (
    <div className="h-screen bg-ogmit-bg flex flex-col overflow-hidden">
      {/* Header (fixe) */}
      <header className="flex-shrink-0 bg-ogmit-card/95 backdrop-blur border-b border-ogmit-border px-6 py-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <h1 className="text-xl font-bold text-white flex items-center gap-2">
              <span className="text-2xl">📝</span>
              Notes Dashboard
            </h1>
          </div>

          <div className="flex items-center gap-3">
            {/* Stats système Unraid */}
            {systemStats && systemStats.status === 'ok' && (
              <div className="hidden md:flex items-center gap-3">
                <LoadBar value={systemStats.cpu_percent} label="CPU" icon={Cpu} />
                <LoadBar value={systemStats.gpu_percent} label="GPU" icon={Monitor} />
                {systemStats.temp_cpu !== null && (
                  <div className="flex items-center gap-1" title={`CPU: ${systemStats.temp_cpu}°C`}>
                    <Thermometer className={`w-3 h-3 ${
                      systemStats.temp_cpu < 65 ? 'text-emerald-400' :
                      systemStats.temp_cpu < 80 ? 'text-orange-400' : 'text-red-400'
                    }`} />
                    <span className={`text-xs font-medium ${
                      systemStats.temp_cpu < 65 ? 'text-emerald-400' :
                      systemStats.temp_cpu < 80 ? 'text-orange-400' : 'text-red-400'
                    }`}>{systemStats.temp_cpu}°</span>
                  </div>
                )}
                <div className="flex items-center gap-2 text-xs">
                  <div className={`flex items-center gap-0.5 ${getNetworkColor(systemStats.net_rx_speed)}`}>
                    <ArrowDownToLine className="w-3 h-3" />
                    <span className="font-medium">{formatSpeed(systemStats.net_rx_speed)}</span>
                  </div>
                  <div className={`flex items-center gap-0.5 ${getNetworkColor(systemStats.net_tx_speed)}`}>
                    <ArrowUpFromLine className="w-3 h-3" />
                    <span className="font-medium">{formatSpeed(systemStats.net_tx_speed)}</span>
                  </div>
                </div>
                <span className="text-ogmit-border">|</span>
              </div>
            )}

            {/* Stats rapides dans le header */}
            {stats && (
              <div className="flex items-center gap-3 text-sm">
                <span className="text-ogmit-text-muted">
                  <span className="font-medium text-white">{stats.total_notes}</span> notes
                </span>
                <span className="text-emerald-400">
                  <span className="font-medium">{stats.linked_notes}</span> liées
                </span>
                <span className="text-amber-400">
                  <span className="font-medium">{stats.unlinked_notes}</span> à lier
                </span>
              </div>
            )}

            {/* Boutons de vue */}
            <div className="flex bg-ogmit-border rounded-lg p-1">
              <button
                onClick={() => setView('timeline')}
                className={`px-3 py-1.5 rounded-md text-sm font-medium transition ${
                  view === 'timeline' ? 'bg-ogmit-accent text-white' : 'text-ogmit-text-muted hover:text-white'
                }`}
                title="Timeline"
              >
                <Clock className="w-4 h-4" />
              </button>
              <button
                onClick={() => setView('list')}
                className={`px-3 py-1.5 rounded-md text-sm font-medium transition ${
                  view === 'list' ? 'bg-ogmit-accent text-white' : 'text-ogmit-text-muted hover:text-white'
                }`}
                title="Liste"
              >
                <FileText className="w-4 h-4" />
              </button>
            </div>

            {/* Auto-match */}
            <button
              onClick={handleAutoMatch}
              className="flex items-center gap-2 px-4 py-2 bg-ogmit-accent hover:bg-ogmit-accent-hover text-white rounded-lg text-sm font-medium transition"
            >
              <Link2 className="w-4 h-4" />
              Auto-Match
            </button>

            {/* Refresh */}
            <button
              onClick={loadData}
              disabled={isLoading}
              className="p-2 bg-ogmit-border hover:bg-ogmit-card-hover rounded-lg transition disabled:opacity-50"
            >
              <RefreshCw className={`w-5 h-5 text-ogmit-text-muted ${isLoading ? 'animate-spin' : ''}`} />
            </button>

            {/* User & Logout */}
            <div className="flex items-center gap-2 ml-2 pl-2 border-l border-ogmit-border">
              <span className="text-sm text-ogmit-text-muted">
                {userName || 'Utilisateur'}
                {userRole && <span className="text-ogmit-text-muted/70"> ({userRole})</span>}
              </span>
              <button
                onClick={handleLogout}
                className="p-2 bg-ogmit-border hover:bg-red-500/20 rounded-lg transition"
                title="Déconnexion"
              >
                <LogOut className="w-4 h-4 text-ogmit-text-muted hover:text-red-400" />
              </button>
            </div>
          </div>
        </div>

        {/* Filtres */}
        {(view === 'list' || view === 'timeline') && (
          <div className="flex items-center gap-4 mt-4">
            {/* Recherche */}
            <div className="relative flex-1 max-w-md">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-ogmit-text-muted" />
              <input
                type="text"
                placeholder="Rechercher dans les notes..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-10 pr-4 py-2 bg-ogmit-border border border-ogmit-border rounded-lg text-white placeholder-ogmit-text-muted focus:outline-none focus:border-ogmit-accent"
              />
            </div>

            {/* Filtre status */}
            <div className="flex items-center gap-2">
              <Filter className="w-4 h-4 text-ogmit-text-muted" />
              <select
                value={filter}
                onChange={(e) => setFilter(e.target.value as FilterType)}
                className="bg-ogmit-border border border-ogmit-border rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-ogmit-accent"
              >
                <option value="all">Toutes</option>
                <option value="unlinked">Non liées</option>
                <option value="linked">Liées</option>
                <option value="high_rating">Important (4-5★)</option>
              </select>
            </div>

            {/* Filtre opérateur */}
            <select
              value={operatorFilter}
              onChange={(e) => setOperatorFilter(e.target.value)}
              className="bg-ogmit-border border border-ogmit-border rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-ogmit-accent"
            >
              <option value="">Tous opérateurs</option>
              {operators.map(op => (
                <option key={op} value={op}>{op}</option>
              ))}
            </select>

            {/* Filtre jour */}
            <select
              value={dayFilter}
              onChange={(e) => setDayFilter(e.target.value)}
              className="bg-ogmit-border border border-ogmit-border rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-ogmit-accent"
            >
              <option value="">Tous les jours</option>
              {days.map(day => (
                <option key={day} value={day}>{day}</option>
              ))}
            </select>
          </div>
        )}
      </header>

      {/* Main Content (scrollable) */}
      <main className="flex-1 overflow-auto p-6">
        {view === 'list' && (
          <NotesList
            notes={filteredNotes}
            selectedNote={selectedNote}
            onDetail={setDetailNote}
            onLink={setLinkingNote}
            onEdit={setEditingNote}
            isLoading={isLoading}
          />
        )}

        {view === 'timeline' && (
          <TimelineView
            notes={filteredNotes}
            selectedNote={selectedNote}
            onSelect={setSelectedNote}
            onDetail={setDetailNote}
            isLoading={isLoading}
          />
        )}
      </main>

      {/* Modal de détail */}
      {detailNote && (
        <NoteDetailModal
          note={detailNote}
          isOpen={true}
          onClose={() => setDetailNote(null)}
          onLink={() => {
            setDetailNote(null)
            setLinkingNote(detailNote)
          }}
          onEdit={() => {
            setDetailNote(null)
            setEditingNote(detailNote)
          }}
        />
      )}

      {/* Modal de liaison */}
      {linkingNote && (
        <LinkingModal
          note={linkingNote}
          tasks={tasks}
          onLink={handleLink}
          onClose={() => setLinkingNote(null)}
        />
      )}

      {/* Modal d'edition */}
      {editingNote && (
        <NoteEditModal
          note={editingNote}
          isOpen={true}
          onClose={() => setEditingNote(null)}
          onSave={handleUpdateNote}
        />
      )}
    </div>
  )
}

export default App
