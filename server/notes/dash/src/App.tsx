import { useState, useEffect, useCallback } from 'react'
import { RefreshCw, Filter, Search, Link2, FileText, BarChart3 } from 'lucide-react'
import NotesList from './components/NotesList'
import NoteDetail from './components/NoteDetail'
import StatsPanel from './components/StatsPanel'
import LinkingModal from './components/LinkingModal'
import { useApi } from './hooks/useApi'

// Types
export interface Note {
  id: string
  content: string
  operator: string
  camera: string | null
  day: string
  rating: number
  time_of_day: string | null
  other_operators: string[]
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

type View = 'list' | 'stats'
type FilterType = 'all' | 'unlinked' | 'linked' | 'high_rating'

function App() {
  const [view, setView] = useState<View>('list')
  const [notes, setNotes] = useState<Note[]>([])
  const [stats, setStats] = useState<Stats | null>(null)
  const [tasks, setTasks] = useState<Task[]>([])
  const [selectedNote, setSelectedNote] = useState<Note | null>(null)
  const [linkingNote, setLinkingNote] = useState<Note | null>(null)
  const [filter, setFilter] = useState<FilterType>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [operatorFilter, setOperatorFilter] = useState<string>('')
  const [dayFilter, setDayFilter] = useState<string>('')
  const [isLoading, setIsLoading] = useState(true)

  const { fetchNotes, fetchStats, fetchTasks, linkNoteToTask, autoMatch } = useApi()

  // Charger les données
  const loadData = useCallback(async () => {
    setIsLoading(true)
    try {
      const [notesData, statsData, tasksData] = await Promise.all([
        fetchNotes({ filter, operator: operatorFilter, day: dayFilter }),
        fetchStats(),
        fetchTasks()
      ])
      setNotes(notesData)
      setStats(statsData)
      setTasks(tasksData)
    } catch (error) {
      console.error('Erreur chargement données:', error)
    } finally {
      setIsLoading(false)
    }
  }, [filter, operatorFilter, dayFilter, fetchNotes, fetchStats, fetchTasks])

  useEffect(() => {
    loadData()
  }, [loadData])

  // Filtrer les notes par recherche
  const filteredNotes = notes.filter(note => {
    if (!searchQuery) return true
    const query = searchQuery.toLowerCase()
    return (
      note.content.toLowerCase().includes(query) ||
      note.operator.toLowerCase().includes(query) ||
      note.location_tags.some(t => t.toLowerCase().includes(query))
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

  // Obtenir les opérateurs uniques
  const operators = [...new Set(notes.map(n => n.operator))].filter(Boolean).sort()

  // Obtenir les jours uniques
  const days = [...new Set(notes.map(n => n.day))].filter(Boolean).sort().reverse()

  return (
    <div className="min-h-screen bg-slate-900">
      {/* Header */}
      <header className="bg-slate-800 border-b border-slate-700 px-6 py-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <h1 className="text-xl font-bold text-white flex items-center gap-2">
              <FileText className="w-6 h-6 text-amber-400" />
              O-GMIT Notes
            </h1>
            <span className="text-sm text-slate-400">Dashboard Admin</span>
          </div>

          <div className="flex items-center gap-3">
            {/* Boutons de vue */}
            <div className="flex bg-slate-700 rounded-lg p-1">
              <button
                onClick={() => setView('list')}
                className={`px-3 py-1.5 rounded-md text-sm font-medium transition ${
                  view === 'list' ? 'bg-slate-600 text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                <FileText className="w-4 h-4" />
              </button>
              <button
                onClick={() => setView('stats')}
                className={`px-3 py-1.5 rounded-md text-sm font-medium transition ${
                  view === 'stats' ? 'bg-slate-600 text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                <BarChart3 className="w-4 h-4" />
              </button>
            </div>

            {/* Auto-match */}
            <button
              onClick={handleAutoMatch}
              className="flex items-center gap-2 px-4 py-2 bg-amber-600 hover:bg-amber-500 text-white rounded-lg text-sm font-medium transition"
            >
              <Link2 className="w-4 h-4" />
              Auto-Match
            </button>

            {/* Refresh */}
            <button
              onClick={loadData}
              disabled={isLoading}
              className="p-2 bg-slate-700 hover:bg-slate-600 rounded-lg transition disabled:opacity-50"
            >
              <RefreshCw className={`w-5 h-5 text-slate-300 ${isLoading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {/* Filtres */}
        {view === 'list' && (
          <div className="flex items-center gap-4 mt-4">
            {/* Recherche */}
            <div className="relative flex-1 max-w-md">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
              <input
                type="text"
                placeholder="Rechercher dans les notes..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-10 pr-4 py-2 bg-slate-700 border border-slate-600 rounded-lg text-white placeholder-slate-400 focus:outline-none focus:border-amber-500"
              />
            </div>

            {/* Filtre status */}
            <div className="flex items-center gap-2">
              <Filter className="w-4 h-4 text-slate-400" />
              <select
                value={filter}
                onChange={(e) => setFilter(e.target.value as FilterType)}
                className="bg-slate-700 border border-slate-600 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-amber-500"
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
              className="bg-slate-700 border border-slate-600 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-amber-500"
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
              className="bg-slate-700 border border-slate-600 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-amber-500"
            >
              <option value="">Tous les jours</option>
              {days.map(day => (
                <option key={day} value={day}>{day}</option>
              ))}
            </select>
          </div>
        )}
      </header>

      {/* Main Content */}
      <main className="p-6">
        {view === 'list' ? (
          <div className="flex gap-6">
            {/* Liste des notes */}
            <div className={`flex-1 ${selectedNote ? 'max-w-2xl' : ''}`}>
              <NotesList
                notes={filteredNotes}
                selectedNote={selectedNote}
                onSelect={setSelectedNote}
                onLink={setLinkingNote}
                isLoading={isLoading}
              />
            </div>

            {/* Détail de la note */}
            {selectedNote && (
              <div className="w-96">
                <NoteDetail
                  note={selectedNote}
                  onClose={() => setSelectedNote(null)}
                  onLink={() => setLinkingNote(selectedNote)}
                />
              </div>
            )}
          </div>
        ) : (
          <StatsPanel stats={stats} />
        )}
      </main>

      {/* Modal de liaison */}
      {linkingNote && (
        <LinkingModal
          note={linkingNote}
          tasks={tasks}
          onLink={handleLink}
          onClose={() => setLinkingNote(null)}
        />
      )}
    </div>
  )
}

export default App
