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
      <div className="bg-slate-800 rounded-xl w-full max-w-2xl max-h-[80vh] overflow-hidden shadow-2xl border border-slate-700">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-700">
          <div>
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <Link2 className="w-5 h-5 text-amber-400" />
              Lier la note à une tâche
            </h2>
            <p className="text-sm text-slate-400 mt-1">
              Note de <span className="text-purple-400">{note.operator}</span> du {note.day}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-2 hover:bg-slate-700 rounded-lg transition"
          >
            <X className="w-5 h-5 text-slate-400" />
          </button>
        </div>

        {/* Recherche */}
        <div className="px-6 py-4 border-b border-slate-700">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              placeholder="Rechercher une tâche par nom, chemin ou opérateur..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-10 pr-4 py-2.5 bg-slate-900 border border-slate-600 rounded-lg text-white placeholder-slate-400 focus:outline-none focus:border-amber-500"
              autoFocus
            />
          </div>
        </div>

        {/* Liste des tâches */}
        <div className="overflow-y-auto max-h-[400px] p-4">
          {sortedTasks.length === 0 ? (
            <div className="text-center py-8">
              <FolderOpen className="w-12 h-12 text-slate-600 mx-auto mb-3" />
              <p className="text-slate-400">Aucune tâche trouvée</p>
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
                          ? 'bg-slate-700/50 border-slate-600 hover:border-amber-500/50'
                          : 'bg-slate-900/50 border-slate-700 hover:border-slate-600'
                    }`}
                  >
                    <div className="flex items-start justify-between">
                      <div className="flex-1 min-w-0">
                        <div className="font-medium text-white truncate">
                          {task.name}
                        </div>
                        <div className="text-sm text-slate-400 truncate mt-1">
                          {task.source_path}
                        </div>
                        <div className="flex items-center gap-4 mt-2 text-xs text-slate-500">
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
                          'bg-slate-700 text-slate-300'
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
        <div className="flex items-center justify-between px-6 py-4 border-t border-slate-700 bg-slate-800/50">
          <div className="text-sm text-slate-400">
            {sortedTasks.length} tâche{sortedTasks.length > 1 ? 's' : ''} disponible{sortedTasks.length > 1 ? 's' : ''}
          </div>
          <div className="flex gap-3">
            <button
              onClick={onClose}
              className="px-4 py-2 bg-slate-700 hover:bg-slate-600 text-white rounded-lg font-medium transition"
            >
              Annuler
            </button>
            <button
              onClick={handleLink}
              disabled={!selectedTask}
              className="px-4 py-2 bg-amber-600 hover:bg-amber-500 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-lg font-medium transition flex items-center gap-2"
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
