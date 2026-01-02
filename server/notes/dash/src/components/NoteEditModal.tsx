/**
 * NoteEditModal - Modal d'edition d'une note
 *
 * Formulaire aligne sur la PWA B3 :
 * - Operateur, Camera, Jour, Heure
 * - Rating (etoiles)
 * - Pilotes/Concurrents
 * - Autres cadreurs
 * - Description
 */

import { useState, useEffect, useCallback } from 'react'
import { X, Star, User, Camera, Calendar, Clock, Users, Flag, Save, Loader2 } from 'lucide-react'
import type { Note } from '../App'

interface NoteEditModalProps {
  note: Note
  isOpen: boolean
  onClose: () => void
  onSave: (noteId: string, updates: Partial<Note>) => Promise<void>
}

// Liste des operateurs (comme dans la PWA)
const OPERATORS = ['REMI', 'SANDRO', 'JULES', 'ABDELGHANI', 'JAVIER', 'TOM', 'SYLVAIN', 'ETIENNE', 'SEB', 'BENOIT']

// Liste des cameras (comme dans la PWA)
const CAMERAS = ['FX3', 'FX6', 'A7S3', 'Ronin4D', 'A7M4', 'A7M3', 'A6700', 'OsmoAction5', 'OsmoAction4', 'OsmoAction3', 'Mavic3Pro', 'Mavic2Pro']

// Composant etoiles cliquables
function EditableStarRating({ rating, onChange }: { rating: number; onChange: (r: number) => void }) {
  const [hovered, setHovered] = useState<number | null>(null)

  return (
    <div className="flex gap-1">
      {[1, 2, 3, 4, 5].map(i => (
        <button
          key={i}
          type="button"
          onMouseEnter={() => setHovered(i)}
          onMouseLeave={() => setHovered(null)}
          onClick={() => onChange(i)}
          className="p-0.5 hover:scale-110 transition-transform"
        >
          <Star
            className={`w-6 h-6 ${
              i <= (hovered ?? rating)
                ? 'fill-amber-400 text-amber-400'
                : 'text-ogmit-text-muted hover:text-amber-300'
            }`}
          />
        </button>
      ))}
    </div>
  )
}

// Composant pour les tags de pilotes (numeros)
function CompetitorTagsInput({
  value,
  onChange
}: {
  value: string[]
  onChange: (v: string[]) => void
}) {
  const [inputValue, setInputValue] = useState('')

  const handleInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    let val = e.target.value.replace(/\D/g, '') // Garder que les chiffres

    // Auto-tag quand 2 chiffres (comme la PWA)
    if (val.length >= 2) {
      const number = val.substring(0, 2)
      if (!value.includes(number)) {
        onChange([...value, number])
      }
      setInputValue('')
    } else {
      setInputValue(val)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && inputValue) {
      e.preventDefault()
      if (!value.includes(inputValue)) {
        onChange([...value, inputValue])
      }
      setInputValue('')
    } else if (e.key === 'Backspace' && !inputValue && value.length > 0) {
      onChange(value.slice(0, -1))
    }
  }

  const removeTag = (index: number) => {
    onChange(value.filter((_, i) => i !== index))
  }

  return (
    <div className="flex flex-wrap gap-1.5 p-2 bg-ogmit-bg border border-ogmit-border rounded-lg min-h-[42px]">
      {value.map((tag, index) => (
        <span
          key={index}
          className="flex items-center gap-1 px-2 py-1 bg-rose-900/50 text-rose-300 border border-rose-700 text-sm rounded"
        >
          #{tag}
          <button
            type="button"
            onClick={() => removeTag(index)}
            className="text-rose-400 hover:text-white"
          >
            <X className="w-3 h-3" />
          </button>
        </span>
      ))}
      <input
        type="text"
        inputMode="numeric"
        value={inputValue}
        onChange={handleInput}
        onKeyDown={handleKeyDown}
        placeholder={value.length === 0 ? 'Numero pilote (2 chiffres)' : ''}
        className="flex-1 min-w-[80px] bg-transparent text-white text-sm outline-none placeholder-ogmit-text-muted"
      />
    </div>
  )
}

// Composant boutons toggle pour autres operateurs (comme la PWA)
function OtherOperatorsToggle({
  selected,
  onChange,
  excludeOperator
}: {
  selected: string[]
  onChange: (v: string[]) => void
  excludeOperator: string
}) {
  const availableOperators = OPERATORS.filter(op => op !== excludeOperator)

  const toggle = (op: string) => {
    if (selected.includes(op)) {
      onChange(selected.filter(o => o !== op))
    } else {
      onChange([...selected, op])
    }
  }

  return (
    <div className="flex flex-wrap gap-2">
      {availableOperators.map(op => (
        <button
          key={op}
          type="button"
          onClick={() => toggle(op)}
          className={`px-3 py-1.5 rounded-lg text-sm font-medium transition ${
            selected.includes(op)
              ? 'bg-purple-600 text-white border border-purple-500'
              : 'bg-ogmit-bg text-ogmit-text-muted border border-ogmit-border hover:border-purple-500 hover:text-purple-300'
          }`}
        >
          {op}
        </button>
      ))}
    </div>
  )
}

export default function NoteEditModal({ note, isOpen, onClose, onSave }: NoteEditModalProps) {
  // State du formulaire
  const [formData, setFormData] = useState({
    operator: note.operator || '',
    camera: note.camera || '',
    day: note.day || '',
    time: note.time || '',
    rating: note.rating || 3,
    competitors: note.competitors || [],
    other_operators: note.other_operators || [],
    content: note.content || ''
  })

  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Reset form when note changes
  useEffect(() => {
    setFormData({
      operator: note.operator || '',
      camera: note.camera || '',
      day: note.day || '',
      time: note.time || '',
      rating: note.rating || 3,
      competitors: note.competitors || [],
      other_operators: note.other_operators || [],
      content: note.content || ''
    })
    setError(null)
  }, [note])

  // Fermer avec Escape
  const handleKeyDown = useCallback((e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      onClose()
    }
  }, [onClose])

  useEffect(() => {
    if (isOpen) {
      document.addEventListener('keydown', handleKeyDown)
      document.body.style.overflow = 'hidden'
    }
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      document.body.style.overflow = ''
    }
  }, [isOpen, handleKeyDown])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsSaving(true)
    setError(null)

    try {
      const updates: Partial<Note> = {
        operator: formData.operator,
        camera: formData.camera || null,
        day: formData.day,
        time: formData.time || null,
        rating: formData.rating,
        competitors: formData.competitors,
        other_operators: formData.other_operators,
        content: formData.content
      }

      await onSave(note.id, updates)
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur lors de la sauvegarde')
    } finally {
      setIsSaving(false)
    }
  }

  if (!isOpen) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      {/* Overlay */}
      <div
        className="absolute inset-0 bg-black/70 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Modal */}
      <div className="relative bg-ogmit-card rounded-xl border border-ogmit-border shadow-2xl max-w-lg w-full max-h-[90vh] overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 bg-ogmit-border/50 border-b border-ogmit-border">
          <h3 className="font-semibold text-white flex items-center gap-2">
            <Save className="w-5 h-5 text-amber-400" />
            Modifier la note
          </h3>
          <button
            onClick={onClose}
            className="p-1.5 hover:bg-ogmit-card-hover rounded-lg transition"
          >
            <X className="w-5 h-5 text-ogmit-text-muted hover:text-white" />
          </button>
        </div>

        {/* Formulaire scrollable */}
        <form onSubmit={handleSubmit}>
          <div className="p-5 space-y-5 overflow-y-auto max-h-[calc(90vh-180px)]">
            {/* Erreur */}
            {error && (
              <div className="p-3 bg-red-900/30 border border-red-700 rounded-lg text-red-300 text-sm">
                {error}
              </div>
            )}

            {/* Operateur */}
            <div>
              <label className="flex items-center gap-2 text-xs text-ogmit-text-muted mb-1.5">
                <User className="w-3.5 h-3.5" />
                Operateur
              </label>
              <select
                value={formData.operator}
                onChange={(e) => setFormData(prev => ({ ...prev, operator: e.target.value }))}
                className="w-full px-3 py-2 bg-ogmit-bg border border-ogmit-border rounded-lg text-white focus:outline-none focus:border-ogmit-accent"
              >
                <option value="">Selectionner...</option>
                {OPERATORS.map(op => (
                  <option key={op} value={op}>{op}</option>
                ))}
              </select>
            </div>

            {/* Camera */}
            <div>
              <label className="flex items-center gap-2 text-xs text-ogmit-text-muted mb-1.5">
                <Camera className="w-3.5 h-3.5" />
                Camera
              </label>
              <select
                value={formData.camera}
                onChange={(e) => setFormData(prev => ({ ...prev, camera: e.target.value }))}
                className="w-full px-3 py-2 bg-ogmit-bg border border-ogmit-border rounded-lg text-white focus:outline-none focus:border-ogmit-accent"
              >
                <option value="">Selectionner...</option>
                {CAMERAS.map(cam => (
                  <option key={cam} value={cam}>{cam}</option>
                ))}
              </select>
            </div>

            {/* Jour + Heure sur la meme ligne */}
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="flex items-center gap-2 text-xs text-ogmit-text-muted mb-1.5">
                  <Calendar className="w-3.5 h-3.5" />
                  Jour
                </label>
                <input
                  type="date"
                  value={formData.day}
                  onChange={(e) => setFormData(prev => ({ ...prev, day: e.target.value }))}
                  className="w-full px-3 py-2 bg-ogmit-bg border border-ogmit-border rounded-lg text-white focus:outline-none focus:border-ogmit-accent"
                />
              </div>

              <div>
                <label className="flex items-center gap-2 text-xs text-ogmit-text-muted mb-1.5">
                  <Clock className="w-3.5 h-3.5" />
                  Heure
                </label>
                <input
                  type="time"
                  value={formData.time}
                  onChange={(e) => setFormData(prev => ({ ...prev, time: e.target.value }))}
                  className="w-full px-3 py-2 bg-ogmit-bg border border-ogmit-border rounded-lg text-white focus:outline-none focus:border-ogmit-accent"
                />
              </div>
            </div>

            {/* Rating */}
            <div className="flex items-center justify-between">
              <span className="text-sm text-ogmit-text-muted">Importance</span>
              <EditableStarRating
                rating={formData.rating}
                onChange={(r) => setFormData(prev => ({ ...prev, rating: r }))}
              />
            </div>

            {/* Pilotes / Concurrents */}
            <div>
              <label className="flex items-center gap-2 text-xs text-ogmit-text-muted mb-1.5">
                <Flag className="w-3.5 h-3.5" />
                Pilotes / Concurrents
              </label>
              <CompetitorTagsInput
                value={formData.competitors}
                onChange={(v) => setFormData(prev => ({ ...prev, competitors: v }))}
              />
            </div>

            {/* Autres cadreurs */}
            <div>
              <label className="flex items-center gap-2 text-xs text-ogmit-text-muted mb-1.5">
                <Users className="w-3.5 h-3.5" />
                Autres cadreurs presents
              </label>
              <OtherOperatorsToggle
                selected={formData.other_operators}
                onChange={(v) => setFormData(prev => ({ ...prev, other_operators: v }))}
                excludeOperator={formData.operator}
              />
            </div>

            {/* Description */}
            <div>
              <label className="text-xs text-ogmit-text-muted mb-1.5 block">
                Description
              </label>
              <textarea
                value={formData.content}
                onChange={(e) => setFormData(prev => ({ ...prev, content: e.target.value }))}
                rows={3}
                className="w-full px-3 py-2 bg-ogmit-bg border border-ogmit-border rounded-lg text-white placeholder-ogmit-text-muted focus:outline-none focus:border-ogmit-accent resize-none"
                placeholder="Description de la note..."
              />
            </div>

            {/* Metadonnees (readonly) */}
            <div className="pt-4 border-t border-ogmit-border text-xs text-ogmit-text-muted space-y-1">
              <div className="flex justify-between">
                <span>ID</span>
                <span className="font-mono">{note.id.substring(0, 12)}...</span>
              </div>
              <div className="flex justify-between">
                <span>Creee</span>
                <span>{new Date(note.created_at).toLocaleString('fr-FR')}</span>
              </div>
            </div>
          </div>

          {/* Footer avec boutons */}
          <div className="flex items-center gap-3 px-5 py-4 bg-ogmit-border/30 border-t border-ogmit-border">
            <button
              type="button"
              onClick={onClose}
              disabled={isSaving}
              className="flex-1 px-4 py-2.5 bg-ogmit-border hover:bg-ogmit-card-hover text-white rounded-lg font-medium transition disabled:opacity-50"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={isSaving}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 bg-ogmit-accent hover:bg-ogmit-accent-hover text-white rounded-lg font-medium transition disabled:opacity-50"
            >
              {isSaving ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Enregistrement...
                </>
              ) : (
                <>
                  <Save className="w-4 h-4" />
                  Enregistrer
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
