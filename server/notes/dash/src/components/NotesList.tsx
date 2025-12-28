import { Star, User, Camera, Clock, Flag, Users, Link2 } from 'lucide-react'
import type { Note } from '../App'

interface NotesListProps {
  notes: Note[]
  selectedNote: Note | null
  onSelect: (note: Note) => void
  onLink: (note: Note) => void
  isLoading: boolean
}

function StarRating({ rating }: { rating: number }) {
  return (
    <div className="flex">
      {[1, 2, 3, 4, 5].map(i => (
        <Star
          key={i}
          className={`w-3 h-3 ${i <= rating ? 'fill-amber-400 text-amber-400' : 'text-ogmit-text-muted'}`}
        />
      ))}
    </div>
  )
}

// Formate une date ISO en JJ/MM
function formatDate(isoDate: string) {
  const date = new Date(isoDate)
  const day = date.getDate().toString().padStart(2, '0')
  const month = (date.getMonth() + 1).toString().padStart(2, '0')
  return `${day}/${month}`
}

function NoteCard({ note, isSelected, onSelect, onLink }: {
  note: Note
  isSelected: boolean
  onSelect: () => void
  onLink: () => void
}) {
  const isLinked = note.linked_task_id || note.linked_file_id

  return (
    <div
      onClick={onSelect}
      className={`px-3 py-2 rounded-lg border cursor-pointer transition-all ${
        isSelected
          ? 'bg-ogmit-border border-ogmit-accent'
          : 'bg-ogmit-card border-ogmit-border hover:bg-ogmit-card-hover hover:border-ogmit-accent'
      }`}
    >
      {/* Ligne 1 */}
      <div className="flex items-center gap-2 flex-wrap">
        {/* Opérateur */}
        <div className="flex items-center gap-1 text-sm">
          <User className="w-3.5 h-3.5 text-purple-400" />
          <span className="font-medium text-white">{note.operator || '?'}</span>
        </div>

        {/* Caméra */}
        {note.camera && (
          <div className="flex items-center gap-1 text-sm text-ogmit-text-muted">
            <Camera className="w-3.5 h-3.5" />
            <span>{note.camera}</span>
          </div>
        )}

        {/* Date création + heure rush */}
        <div className="flex items-center gap-1 text-sm text-ogmit-text-muted">
          <Clock className="w-3.5 h-3.5" />
          <span>{formatDate(note.created_at)}{note.time ? ` ${note.time}` : ''}</span>
        </div>

        {/* Étoiles */}
        <StarRating rating={note.rating} />

        {/* Numéros participants (max 6, puis "...") */}
        {note.competitors && note.competitors.length > 0 && (
          <div className="flex items-center gap-1">
            <Flag className="w-3.5 h-3.5 text-rose-400" />
            {note.competitors.slice(0, 6).map(pilot => (
              <span key={pilot} className="px-1.5 py-0.5 bg-rose-900/50 text-rose-300 border border-rose-700 rounded text-xs font-medium">
                {pilot}
              </span>
            ))}
            {note.competitors.length > 6 && (
              <span className="text-rose-400 text-xs">(...)</span>
            )}
          </div>
        )}

        {/* Autres cadreurs (max 3, puis "...") */}
        {note.other_operators && note.other_operators.length > 0 && (
          <div className="flex items-center gap-1">
            <Users className="w-3.5 h-3.5 text-purple-400" />
            {note.other_operators.slice(0, 3).map(op => (
              <span key={op} className="px-1.5 py-0.5 bg-purple-900/50 text-purple-300 border border-purple-700 rounded text-xs">
                {op}
              </span>
            ))}
            {note.other_operators.length > 3 && (
              <span className="text-purple-400 text-xs">(...)</span>
            )}
          </div>
        )}

        {/* Spacer + Bouton Lier (à droite) */}
        <div className="flex-1" />
        {isLinked ? (
          <span className={`px-2 py-0.5 rounded text-xs font-medium ${
            note.match_confidence === 'HIGH' ? 'bg-emerald-900/50 text-emerald-300 border border-emerald-700' :
            note.match_confidence === 'MEDIUM' ? 'bg-amber-900/50 text-amber-300 border border-amber-700' :
            'bg-blue-900/50 text-blue-300 border border-blue-700'
          }`}>
            <Link2 className="w-3 h-3 inline mr-1" />
            {note.match_confidence || 'MANUAL'}
          </span>
        ) : (
          <button
            onClick={(e) => { e.stopPropagation(); onLink() }}
            className="px-2 py-0.5 bg-ogmit-border hover:bg-ogmit-accent rounded text-xs font-medium text-ogmit-text-muted hover:text-white transition flex items-center gap-1"
          >
            <Link2 className="w-3 h-3" />
            Lier
          </button>
        )}
      </div>

      {/* Ligne 2: Description */}
      {note.content && (
        <p className="text-ogmit-text text-sm mt-1 line-clamp-1">
          {note.content}
        </p>
      )}
    </div>
  )
}

export default function NotesList({ notes, selectedNote, onSelect, onLink, isLoading }: NotesListProps) {
  if (isLoading) {
    return (
      <div className="space-y-4">
        {[1, 2, 3].map(i => (
          <div key={i} className="bg-ogmit-card rounded-lg p-4 animate-pulse">
            <div className="h-4 bg-ogmit-border rounded w-1/3 mb-3"></div>
            <div className="h-3 bg-ogmit-border rounded w-full mb-2"></div>
            <div className="h-3 bg-ogmit-border rounded w-2/3"></div>
          </div>
        ))}
      </div>
    )
  }

  if (notes.length === 0) {
    return (
      <div className="text-center py-12">
        <div className="text-6xl mb-4">📝</div>
        <h3 className="text-lg font-medium text-white mb-2">Aucune note</h3>
        <p className="text-ogmit-text-muted">
          Les notes apparaîtront ici après synchronisation depuis la PWA
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-2">
      <div className="text-xs text-ogmit-text-muted mb-1">
        {notes.length} note{notes.length > 1 ? 's' : ''}
      </div>
      {notes.map(note => (
        <NoteCard
          key={note.id}
          note={note}
          isSelected={selectedNote?.id === note.id}
          onSelect={() => onSelect(note)}
          onLink={() => onLink(note)}
        />
      ))}
    </div>
  )
}
