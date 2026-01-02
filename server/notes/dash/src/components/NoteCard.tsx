/**
 * NoteCard - Composant partagé pour l'affichage des notes
 *
 * Deux variantes :
 * - 'list' : Affichage riche avec description et boutons d'action
 * - 'timeline' : Affichage compact pour les marqueurs timeline
 */

import { Star, User, Camera, Clock, Flag, Users, Link2, Pencil } from 'lucide-react'
import type { Note } from '../App'

interface NoteCardProps {
  note: Note
  variant: 'list' | 'timeline'
  isSelected?: boolean
  onClick?: () => void
  onLink?: () => void
  onEdit?: () => void
}

// Composant étoiles réutilisable
function StarRating({ rating, size = 'sm' }: { rating: number; size?: 'sm' | 'xs' }) {
  const sizeClass = size === 'sm' ? 'w-3 h-3' : 'w-2.5 h-2.5'
  return (
    <div className="flex">
      {[1, 2, 3, 4, 5].map(i => (
        <Star
          key={i}
          className={`${sizeClass} ${i <= rating ? 'fill-amber-400 text-amber-400' : 'text-ogmit-text-muted'}`}
        />
      ))}
    </div>
  )
}

// Formate une date ISO en JJ/MM
function formatDate(isoDate: string): string {
  const date = new Date(isoDate)
  const day = date.getDate().toString().padStart(2, '0')
  const month = (date.getMonth() + 1).toString().padStart(2, '0')
  return `${day}/${month}`
}

// Badge de confiance pour les notes liées
function ConfidenceBadge({ confidence }: { confidence: string | null }) {
  const displayConfidence = confidence || 'MANUAL'

  const colorClass =
    confidence === 'HIGH' ? 'bg-emerald-900/50 text-emerald-300 border-emerald-700' :
    confidence === 'MEDIUM' ? 'bg-amber-900/50 text-amber-300 border-amber-700' :
    'bg-blue-900/50 text-blue-300 border-blue-700'

  return (
    <span className={`px-2 py-0.5 rounded text-xs font-medium border ${colorClass}`}>
      <Link2 className="w-3 h-3 inline mr-1" />
      {displayConfidence}
    </span>
  )
}

// Variante Liste (riche) - boutons à droite
function NoteCardList({ note, isSelected, onClick, onLink, onEdit }: Omit<NoteCardProps, 'variant'>) {
  const isLinked = note.linked_task_id || note.linked_file_id

  return (
    <div
      onClick={onClick}
      className={`px-3 py-2.5 rounded-lg border cursor-pointer transition-all ${
        isSelected
          ? 'bg-ogmit-border border-ogmit-accent'
          : 'bg-ogmit-card border-ogmit-border hover:bg-ogmit-card-hover hover:border-ogmit-accent'
      }`}
    >
      {/* Ligne 1 : Infos principales + Boutons à droite */}
      <div className="flex items-center gap-2">
        {/* Infos (flex-wrap) */}
        <div className="flex items-center gap-2 flex-wrap flex-1">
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

          {/* Date + Heure */}
          <div className="flex items-center gap-1 text-sm text-ogmit-text-muted">
            <Clock className="w-3.5 h-3.5" />
            <span>{formatDate(note.created_at)}{note.time ? ` ${note.time}` : ''}</span>
          </div>

          {/* Rating */}
          <StarRating rating={note.rating} />

          {/* Pilotes (sans #) */}
          {note.competitors && note.competitors.length > 0 && (
            <div className="flex items-center gap-1">
              <Flag className="w-3.5 h-3.5 text-rose-400" />
              {note.competitors.slice(0, 4).map(pilot => (
                <span key={pilot} className="px-1.5 py-0.5 bg-rose-900/50 text-rose-300 border border-rose-700 rounded text-xs font-medium">
                  {pilot}
                </span>
              ))}
              {note.competitors.length > 4 && (
                <span className="text-rose-400 text-xs">+{note.competitors.length - 4}</span>
              )}
            </div>
          )}

          {/* Autres cadreurs */}
          {note.other_operators && note.other_operators.length > 0 && (
            <div className="flex items-center gap-1">
              <Users className="w-3.5 h-3.5 text-purple-400" />
              {note.other_operators.slice(0, 2).map(op => (
                <span key={op} className="px-1.5 py-0.5 bg-purple-900/50 text-purple-300 border border-purple-700 rounded text-xs">
                  {op}
                </span>
              ))}
              {note.other_operators.length > 2 && (
                <span className="text-purple-400 text-xs">+{note.other_operators.length - 2}</span>
              )}
            </div>
          )}

          {/* Badge confiance si lié */}
          {isLinked && (
            <ConfidenceBadge confidence={note.match_confidence} />
          )}
        </div>

        {/* Boutons à droite */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            onClick={(e) => { e.stopPropagation(); onEdit?.() }}
            className="flex items-center gap-1 px-2 py-1 bg-ogmit-border hover:bg-ogmit-accent rounded text-xs font-medium text-ogmit-text-muted hover:text-white transition"
          >
            <Pencil className="w-3 h-3" />
            Modifier
          </button>
          {!isLinked && (
            <button
              onClick={(e) => { e.stopPropagation(); onLink?.() }}
              className="flex items-center gap-1 px-2 py-1 bg-ogmit-border hover:bg-amber-600 rounded text-xs font-medium text-ogmit-text-muted hover:text-white transition"
            >
              <Link2 className="w-3 h-3" />
              Lier
            </button>
          )}
        </div>
      </div>

      {/* Ligne 2 : Description */}
      {note.content && (
        <p className="text-ogmit-text text-sm mt-1.5 line-clamp-1">
          {note.content}
        </p>
      )}
    </div>
  )
}

// Variante Timeline (compact) - chaque info sur sa propre ligne pour minimiser la largeur
function NoteCardTimeline({ note, isSelected, onClick }: Omit<NoteCardProps, 'variant' | 'onLink' | 'onEdit'>) {
  return (
    <div
      onClick={onClick}
      className={`px-2 py-1.5 rounded-lg border text-xs cursor-pointer transition-colors ${
        isSelected
          ? 'bg-amber-900/80 border-amber-500 shadow-lg shadow-amber-500/20'
          : 'bg-ogmit-border border-ogmit-card hover:bg-ogmit-card-hover hover:border-ogmit-accent'
      }`}
    >
      {/* Opérateur */}
      <div className="flex items-center gap-1">
        <User className="w-3 h-3 text-purple-400" />
        <span className="font-medium text-white">{note.operator || '?'}</span>
      </div>

      {/* Caméra */}
      {note.camera && (
        <div className="flex items-center gap-1 mt-0.5">
          <Camera className="w-3 h-3 text-ogmit-text-muted" />
          <span className="text-ogmit-text-muted">{note.camera}</span>
        </div>
      )}

      {/* Rating */}
      <div className="mt-0.5">
        <StarRating rating={note.rating} size="xs" />
      </div>

      {/* Pilotes (sans #) */}
      {note.competitors && note.competitors.length > 0 && (
        <div className="flex items-center gap-1 mt-1.5 flex-wrap">
          <Flag className="w-3 h-3 text-rose-400" />
          {note.competitors.slice(0, 3).map(pilot => (
            <span
              key={pilot}
              className="px-1 py-0.5 bg-rose-900/50 text-rose-300 border border-rose-700 rounded text-[10px] font-medium"
            >
              {pilot}
            </span>
          ))}
          {note.competitors.length > 3 && (
            <span className="text-rose-400 text-[10px]">+{note.competitors.length - 3}</span>
          )}
        </div>
      )}

      {/* Autres cadreurs */}
      {note.other_operators && note.other_operators.length > 0 && (
        <div className="flex items-center gap-1 mt-0.5 flex-wrap">
          <Users className="w-3 h-3 text-purple-400" />
          {note.other_operators.slice(0, 2).map(op => (
            <span key={op} className="px-1 py-0.5 bg-purple-900/50 text-purple-300 border border-purple-700 rounded text-[10px]">
              {op}
            </span>
          ))}
          {note.other_operators.length > 2 && (
            <span className="text-purple-400 text-[10px]">+{note.other_operators.length - 2}</span>
          )}
        </div>
      )}

      {/* Heure */}
      {note.time && (
        <div className="flex items-center gap-1 mt-0.5">
          <Clock className="w-3 h-3 text-ogmit-text-muted" />
          <span className="text-[10px] text-ogmit-text-muted">{note.time}</span>
        </div>
      )}
    </div>
  )
}

// Export du composant principal
export default function NoteCard(props: NoteCardProps) {
  if (props.variant === 'timeline') {
    return <NoteCardTimeline {...props} />
  }
  return <NoteCardList {...props} />
}

// Export des sous-composants utiles
export { StarRating, ConfidenceBadge, formatDate }
