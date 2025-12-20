import { X, Star, MapPin, Clock, User, Camera, Calendar, Link2, ExternalLink } from 'lucide-react'
import type { Note } from '../App'

interface NoteDetailProps {
  note: Note
  onClose: () => void
  onLink: () => void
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
    <div className="flex gap-1">
      {[1, 2, 3, 4, 5].map(i => (
        <Star
          key={i}
          className={`w-5 h-5 ${i <= rating ? 'fill-amber-400 text-amber-400' : 'text-slate-600'}`}
        />
      ))}
    </div>
  )
}

function InfoRow({ icon: Icon, label, value, className = '' }: {
  icon: typeof User
  label: string
  value: string | React.ReactNode
  className?: string
}) {
  return (
    <div className="flex items-start gap-3">
      <Icon className={`w-4 h-4 mt-0.5 ${className || 'text-slate-400'}`} />
      <div>
        <div className="text-xs text-slate-500">{label}</div>
        <div className="text-sm text-white">{value}</div>
      </div>
    </div>
  )
}

export default function NoteDetail({ note, onClose, onLink }: NoteDetailProps) {
  const isLinked = note.linked_task_id || note.linked_file_id

  return (
    <div className="bg-slate-800 rounded-lg border border-slate-700 overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 bg-slate-700/50 border-b border-slate-700">
        <h3 className="font-medium text-white">Détail de la note</h3>
        <button
          onClick={onClose}
          className="p-1 hover:bg-slate-600 rounded transition"
        >
          <X className="w-4 h-4 text-slate-400" />
        </button>
      </div>

      <div className="p-4 space-y-6">
        {/* Rating */}
        <div className="flex items-center justify-between">
          <span className="text-sm text-slate-400">Importance</span>
          <StarRating rating={note.rating} />
        </div>

        {/* Infos principales */}
        <div className="grid grid-cols-2 gap-4">
          <InfoRow icon={User} label="Opérateur" value={note.operator || '-'} className="text-purple-400" />
          <InfoRow icon={Camera} label="Caméra" value={note.camera || '-'} className="text-blue-400" />
          <InfoRow icon={Calendar} label="Jour" value={note.day} className="text-emerald-400" />
          {note.time_of_day && (
            <InfoRow
              icon={Clock}
              label="Moment"
              value={
                <span className="flex items-center gap-1">
                  {timeIcons[note.time_of_day]} {note.time_of_day}
                </span>
              }
              className="text-amber-400"
            />
          )}
        </div>

        {/* Contenu */}
        <div>
          <div className="text-xs text-slate-500 mb-1">Description</div>
          <p className="text-sm text-slate-300 bg-slate-900/50 rounded-lg p-3">
            {note.content || <span className="italic text-slate-500">Pas de description</span>}
          </p>
        </div>

        {/* Tags de lieu */}
        {note.location_tags.length > 0 && (
          <div>
            <div className="text-xs text-slate-500 mb-2">Lieux</div>
            <div className="flex flex-wrap gap-2">
              {note.location_tags.map(tag => (
                <span key={tag} className="tag-pill tag-location text-sm">
                  {locationIcons[tag] || '📍'} {tag}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Autres opérateurs */}
        {note.other_operators.length > 0 && (
          <div>
            <div className="text-xs text-slate-500 mb-2">Autres cadreurs présents</div>
            <div className="flex flex-wrap gap-2">
              {note.other_operators.map(op => (
                <span key={op} className="tag-pill tag-operator text-sm">
                  👤 {op}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* GPS */}
        {note.latitude && note.longitude && (
          <div>
            <div className="text-xs text-slate-500 mb-2">Position GPS</div>
            <div className="flex items-center gap-2">
              <MapPin className="w-4 h-4 text-emerald-400" />
              <span className="text-sm text-slate-300 font-mono">
                {note.latitude.toFixed(6)}, {note.longitude.toFixed(6)}
              </span>
              {note.gps_accuracy && (
                <span className="text-xs text-slate-500">
                  (±{Math.round(note.gps_accuracy)}m)
                </span>
              )}
              <a
                href={`https://maps.google.com/?q=${note.latitude},${note.longitude}`}
                target="_blank"
                rel="noopener noreferrer"
                className="ml-auto text-blue-400 hover:text-blue-300"
              >
                <ExternalLink className="w-4 h-4" />
              </a>
            </div>
          </div>
        )}

        {/* Liaison */}
        <div className="pt-4 border-t border-slate-700">
          <div className="text-xs text-slate-500 mb-2">Liaison</div>
          {isLinked ? (
            <div className="bg-slate-900/50 rounded-lg p-3">
              <div className="flex items-center gap-2 mb-2">
                <Link2 className="w-4 h-4 text-emerald-400" />
                <span className="text-sm text-white font-medium">
                  {note.linked_task_id ? 'Lié à une tâche' : 'Lié à un fichier'}
                </span>
                <span className={`px-2 py-0.5 rounded text-xs font-medium ${
                  note.match_confidence === 'HIGH' ? 'confidence-high' :
                  note.match_confidence === 'MEDIUM' ? 'confidence-medium' :
                  note.match_confidence === 'MANUAL' ? 'bg-blue-900/50 text-blue-300 border border-blue-700' :
                  'confidence-low'
                }`}>
                  {note.match_confidence || 'MANUAL'}
                </span>
              </div>
              <div className="text-xs text-slate-400 font-mono">
                ID: {note.linked_task_id || note.linked_file_id}
              </div>
            </div>
          ) : (
            <button
              onClick={onLink}
              className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-amber-600 hover:bg-amber-500 text-white rounded-lg font-medium transition"
            >
              <Link2 className="w-4 h-4" />
              Lier à une tâche
            </button>
          )}
        </div>

        {/* Métadonnées */}
        <div className="pt-4 border-t border-slate-700 text-xs text-slate-500 space-y-1">
          <div className="flex justify-between">
            <span>ID</span>
            <span className="font-mono">{note.id.substring(0, 8)}...</span>
          </div>
          <div className="flex justify-between">
            <span>Créée</span>
            <span>{new Date(note.created_at).toLocaleString('fr-FR')}</span>
          </div>
          <div className="flex justify-between">
            <span>Mise à jour</span>
            <span>{new Date(note.updated_at).toLocaleString('fr-FR')}</span>
          </div>
          {note.device_id && (
            <div className="flex justify-between">
              <span>Device</span>
              <span className="font-mono">{note.device_id.substring(0, 8)}...</span>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
