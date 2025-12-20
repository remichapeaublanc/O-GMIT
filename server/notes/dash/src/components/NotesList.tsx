import { Star, MapPin, Link2, User, Camera, Calendar } from 'lucide-react'
import type { Note } from '../App'

interface NotesListProps {
  notes: Note[]
  selectedNote: Note | null
  onSelect: (note: Note) => void
  onLink: (note: Note) => void
  isLoading: boolean
}

// Icônes pour les tags de lieu
const locationIcons: Record<string, string> = {
  'désert': '🏜️',
  'dunes': '🏝️',
  'piste': '🛤️',
  'route': '🛣️',
  'mer': '🌊',
  'plage': '🏖️',
  'montagne': '🏔️',
  'ville': '🏙️',
  'bivouac': '⛺',
  'forêt': '🌲'
}

// Icônes pour le moment de la journée
const timeIcons: Record<string, string> = {
  'matin': '🌅',
  'midi': '☀️',
  'après-midi': '🌤️',
  'soir': '🌆',
  'lever-soleil': '🌄',
  'coucher-soleil': '🌇'
}

function StarRating({ rating }: { rating: number }) {
  return (
    <div className="flex">
      {[1, 2, 3, 4, 5].map(i => (
        <Star
          key={i}
          className={`w-3.5 h-3.5 ${i <= rating ? 'fill-amber-400 text-amber-400' : 'text-slate-600'}`}
        />
      ))}
    </div>
  )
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
      className={`p-4 rounded-lg border cursor-pointer transition-all ${
        isSelected
          ? 'bg-slate-700 border-amber-500'
          : 'bg-slate-800 border-slate-700 hover:border-slate-600'
      }`}
    >
      {/* Header */}
      <div className="flex items-start justify-between mb-2">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 text-sm">
            <User className="w-4 h-4 text-purple-400" />
            <span className="font-medium text-white">{note.operator || 'Inconnu'}</span>
          </div>
          {note.camera && (
            <div className="flex items-center gap-1 text-sm text-slate-400">
              <Camera className="w-3.5 h-3.5" />
              <span>{note.camera}</span>
            </div>
          )}
        </div>
        <StarRating rating={note.rating} />
      </div>

      {/* Contenu */}
      <p className="text-slate-300 text-sm mb-3 line-clamp-2">
        {note.content || <span className="italic text-slate-500">Pas de description</span>}
      </p>

      {/* Tags */}
      <div className="flex flex-wrap gap-1.5 mb-3">
        {note.time_of_day && (
          <span className="tag-pill tag-time">
            {timeIcons[note.time_of_day] || '⏰'} {note.time_of_day}
          </span>
        )}
        {note.location_tags.map(tag => (
          <span key={tag} className="tag-pill tag-location">
            {locationIcons[tag] || '📍'} {tag}
          </span>
        ))}
        {note.other_operators.map(op => (
          <span key={op} className="tag-pill tag-operator">
            👤 {op}
          </span>
        ))}
      </div>

      {/* Footer */}
      <div className="flex items-center justify-between text-xs text-slate-500">
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1">
            <Calendar className="w-3 h-3" />
            {note.day}
          </span>
          {note.latitude && (
            <span className="flex items-center gap-1 text-emerald-500">
              <MapPin className="w-3 h-3" />
              GPS
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {/* Badge de liaison */}
          {isLinked ? (
            <span className={`px-2 py-0.5 rounded text-xs font-medium ${
              note.match_confidence === 'HIGH' ? 'confidence-high' :
              note.match_confidence === 'MEDIUM' ? 'confidence-medium' :
              'confidence-low'
            }`}>
              <Link2 className="w-3 h-3 inline mr-1" />
              {note.match_confidence || 'MANUAL'}
            </span>
          ) : (
            <button
              onClick={(e) => { e.stopPropagation(); onLink() }}
              className="px-2 py-0.5 bg-slate-700 hover:bg-amber-600 rounded text-xs font-medium text-slate-300 hover:text-white transition flex items-center gap-1"
            >
              <Link2 className="w-3 h-3" />
              Lier
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

export default function NotesList({ notes, selectedNote, onSelect, onLink, isLoading }: NotesListProps) {
  if (isLoading) {
    return (
      <div className="space-y-4">
        {[1, 2, 3].map(i => (
          <div key={i} className="bg-slate-800 rounded-lg p-4 animate-pulse">
            <div className="h-4 bg-slate-700 rounded w-1/3 mb-3"></div>
            <div className="h-3 bg-slate-700 rounded w-full mb-2"></div>
            <div className="h-3 bg-slate-700 rounded w-2/3"></div>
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
        <p className="text-slate-400">
          Les notes apparaîtront ici après synchronisation depuis la PWA
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <div className="text-sm text-slate-400 mb-2">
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
