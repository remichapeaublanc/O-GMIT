import { useState } from 'react'
import { X, Search, Link2, FolderOpen, Calendar, User, Camera } from 'lucide-react'
import type { Note, Task } from '../App'

interface LinkingModalProps {
  note: Note
  tasks: Task[]
  onLink: (noteId: string, taskId: string) => void
  onClose: () => void
}

export default function LinkingModal({ note, tasks, onLink, onClose }: LinkingModalProps) {
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedTask, setSelectedTask] = useState<Task | null>(null)

  // Filtrer les tâches par recherche
  const filteredTasks = tasks.filter(task => {
    if (!searchQuery) return true
    const query = searchQuery.toLowerCase()
    return (
      task.name.toLowerCase().includes(query) ||
      task.source_path.toLowerCase().includes(query) ||
      (task.operator && task.operator.toLowerCase().includes(query))
    )
  })

  // Trier par pertinence (même opérateur, même jour, même caméra)
  const sortedTasks = [...filteredTasks].sort((a, b) => {
    let scoreA = 0
    let scoreB = 0

    // Bonus si même opérateur
    if (a.operator === note.operator) scoreA += 3
    if (b.operator === note.operator) scoreB += 3

    // Bonus si même jour
    if (a.day === note.day) scoreA += 2
    if (b.day === note.day) scoreB += 2

    // Bonus si même caméra
    if (a.camera === note.camera) scoreA += 1
    if (b.camera === note.camera) scoreB += 1

    return scoreB - scoreA
  })

  const handleLink = () => {
    if (selectedTask) {
      onLink(note.id, selectedTask.id)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
      <div className="bg-ogmit-card rounded-xl w-full max-w-2xl max-h-[80vh] overflow-hidden shadow-2xl border border-ogmit-border">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-ogmit-border">
          <div>
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <Link2 className="w-5 h-5 text-amber-400" />
              Lier la note à une tâche
            </h2>
            <p className="text-sm text-ogmit-text-muted mt-1">
              Note de <span className="text-purple-400">{note.operator}</span> du {note.day}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-2 hover:bg-ogmit-border rounded-lg transition"
          >
            <X className="w-5 h-5 text-ogmit-text-muted" />
          </button>
        </div>

        {/* Recherche */}
        <div className="px-6 py-4 border-b border-ogmit-border">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-ogmit-text-muted" />
            <input
              type="text"
              placeholder="Rechercher une tâche par nom, chemin ou opérateur..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-10 pr-4 py-2.5 bg-ogmit-bg border border-ogmit-border rounded-lg text-white placeholder-ogmit-text-muted focus:outline-none focus:border-ogmit-accent"
              autoFocus
            />
          </div>
        </div>

        {/* Liste des tâches */}
        <div className="overflow-y-auto max-h-[400px] p-4">
          {sortedTasks.length === 0 ? (
            <div className="text-center py-8">
              <FolderOpen className="w-12 h-12 text-ogmit-text-muted mx-auto mb-3" />
              <p className="text-ogmit-text-muted">Aucune tâche trouvée</p>
            </div>
          ) : (
            <div className="space-y-2">
              {sortedTasks.map(task => {
                const isMatching = task.operator === note.operator || task.day === note.day
                return (
                  <button
                    key={task.id}
                    onClick={() => setSelectedTask(task)}
                    className={`w-full text-left p-4 rounded-lg border transition ${
                      selectedTask?.id === task.id
                        ? 'bg-amber-600/20 border-amber-500'
                        : isMatching
                          ? 'bg-ogmit-border/50 border-ogmit-border hover:border-ogmit-accent/50'
                          : 'bg-ogmit-bg/50 border-ogmit-border hover:border-ogmit-card-hover'
                    }`}
                  >
                    <div className="flex items-start justify-between">
                      <div className="flex-1 min-w-0">
                        <div className="font-medium text-white truncate">
                          {task.name}
                        </div>
                        <div className="text-sm text-ogmit-text-muted truncate mt-1">
                          {task.source_path}
                        </div>
                        <div className="flex items-center gap-4 mt-2 text-xs text-ogmit-text-muted">
                          {task.operator && (
                            <span className={`flex items-center gap-1 ${task.operator === note.operator ? 'text-purple-400' : ''}`}>
                              <User className="w-3 h-3" />
                              {task.operator}
                            </span>
                          )}
                          {task.camera && (
                            <span className={`flex items-center gap-1 ${task.camera === note.camera ? 'text-blue-400' : ''}`}>
                              <Camera className="w-3 h-3" />
                              {task.camera}
                            </span>
                          )}
                          {task.day && (
                            <span className={`flex items-center gap-1 ${task.day === note.day ? 'text-emerald-400' : ''}`}>
                              <Calendar className="w-3 h-3" />
                              {task.day}
                            </span>
                          )}
                        </div>
                      </div>
                      <div className="ml-4">
                        <span className={`px-2 py-1 rounded text-xs font-medium ${
                          task.status === 'completed' ? 'bg-emerald-900/50 text-emerald-300' :
                          task.status === 'running' ? 'bg-blue-900/50 text-blue-300' :
                          task.status === 'failed' ? 'bg-red-900/50 text-red-300' :
                          'bg-ogmit-border text-ogmit-text'
                        }`}>
                          {task.status}
                        </span>
                      </div>
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between px-6 py-4 border-t border-ogmit-border bg-ogmit-card/50">
          <div className="text-sm text-ogmit-text-muted">
            {sortedTasks.length} tâche{sortedTasks.length > 1 ? 's' : ''} disponible{sortedTasks.length > 1 ? 's' : ''}
          </div>
          <div className="flex gap-3">
            <button
              onClick={onClose}
              className="px-4 py-2 bg-ogmit-border hover:bg-ogmit-card-hover text-white rounded-lg font-medium transition"
            >
              Annuler
            </button>
            <button
              onClick={handleLink}
              disabled={!selectedTask}
              className="px-4 py-2 bg-ogmit-accent hover:bg-ogmit-accent-hover disabled:bg-ogmit-border disabled:text-ogmit-text-muted text-white rounded-lg font-medium transition flex items-center gap-2"
            >
              <Link2 className="w-4 h-4" />
              Lier
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
