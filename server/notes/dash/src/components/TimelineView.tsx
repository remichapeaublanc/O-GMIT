import React, { useState, useMemo } from 'react'
import { Star, User, Camera, Flag, ChevronDown, ChevronRight, RotateCcw } from 'lucide-react'
import type { Note } from '../App'
import NoteDetail from './NoteDetail'

interface TimelineViewProps {
  notes: Note[]
  selectedNote: Note | null
  onSelect: (note: Note) => void
  onDeselect: () => void
  onLink: (note: Note) => void
  isLoading: boolean
}

// Convertit une heure HH:MM en minutes depuis minuit
function timeToMinutes(time: string | null, createdAt: string): number {
  let hours = 12
  let minutes = 0

  if (time) {
    const parts = time.split(':')
    hours = parseInt(parts[0], 10) || 12
    minutes = parseInt(parts[1], 10) || 0
  } else {
    const date = new Date(createdAt)
    hours = date.getHours()
    minutes = date.getMinutes()
  }

  return hours * 60 + minutes
}

// Formate des minutes en HH:MM
function minutesToTime(mins: number): string {
  const h = Math.floor(mins / 60)
  const m = mins % 60
  return `${h.toString().padStart(2, '0')}:${m.toString().padStart(2, '0')}`
}

// Formate une date YYYY-MM-DD en JJ/MM/YYYY
function formatDay(day: string): string {
  const parts = day.split('-')
  if (parts.length === 3) {
    return `${parts[2]}/${parts[1]}/${parts[0]}`
  }
  return day
}

// Extrait le jour d'une note
function getNoteDay(note: Note): string {
  if (note.day) return note.day
  return note.created_at.split('T')[0]
}

function StarRating({ rating }: { rating: number }) {
  return (
    <div className="flex">
      {[1, 2, 3, 4, 5].map(i => (
        <Star
          key={i}
          className={`w-2.5 h-2.5 ${i <= rating ? 'fill-amber-400 text-amber-400' : 'text-ogmit-text-muted'}`}
        />
      ))}
    </div>
  )
}

// Double Range Slider - avec evenements souris pour un suivi precis
interface TimeRangeSliderProps {
  startTime: number // en minutes
  endTime: number
  onChange: (start: number, end: number) => void
}

function TimeRangeSlider({ startTime, endTime, onChange }: TimeRangeSliderProps) {
  const trackRef = React.useRef<HTMLDivElement>(null)
  const [dragging, setDragging] = React.useState<'start' | 'end' | null>(null)

  const startPercent = (startTime / 1440) * 100
  const endPercent = (endTime / 1440) * 100

  // Convertit position X en minutes
  const positionToMinutes = (clientX: number): number => {
    if (!trackRef.current) return 0
    const rect = trackRef.current.getBoundingClientRect()
    const percent = Math.max(0, Math.min(100, ((clientX - rect.left) / rect.width) * 100))
    // Arrondir a 15 minutes
    const minutes = Math.round((percent / 100) * 1440 / 15) * 15
    return Math.max(0, Math.min(1440, minutes))
  }

  // Determine quel thumb deplacer selon la position du clic
  const handleMouseDown = (e: React.MouseEvent) => {
    const minutes = positionToMinutes(e.clientX)
    const distToStart = Math.abs(minutes - startTime)
    const distToEnd = Math.abs(minutes - endTime)

    if (distToStart <= distToEnd) {
      setDragging('start')
    } else {
      setDragging('end')
    }
  }

  // Gere le deplacement
  React.useEffect(() => {
    if (!dragging) return

    const handleMouseMove = (e: MouseEvent) => {
      const minutes = positionToMinutes(e.clientX)

      if (dragging === 'start') {
        if (minutes < endTime - 60) {
          onChange(minutes, endTime)
        }
      } else {
        if (minutes > startTime + 60) {
          onChange(startTime, minutes)
        }
      }
    }

    const handleMouseUp = () => {
      setDragging(null)
    }

    document.addEventListener('mousemove', handleMouseMove)
    document.addEventListener('mouseup', handleMouseUp)

    return () => {
      document.removeEventListener('mousemove', handleMouseMove)
      document.removeEventListener('mouseup', handleMouseUp)
    }
  }, [dragging, startTime, endTime, onChange])

  return (
    <div className="flex items-center gap-3 flex-1">
      <span className="text-xs text-amber-400 font-mono w-12">{minutesToTime(startTime)}</span>

      <div
        ref={trackRef}
        className="relative flex-1 h-6 cursor-pointer select-none"
        onMouseDown={handleMouseDown}
      >
        {/* Track background */}
        <div className="absolute top-1/2 -translate-y-1/2 w-full h-1.5 bg-ogmit-border rounded-full" />

        {/* Active range */}
        <div
          className="absolute top-1/2 -translate-y-1/2 h-1.5 bg-amber-500 rounded-full"
          style={{
            left: `${startPercent}%`,
            width: `${endPercent - startPercent}%`
          }}
        />

        {/* Thumb start */}
        <div
          className={`absolute top-1/2 -translate-y-1/2 w-4 h-4 rounded-full border-2 shadow-lg transition-transform ${
            dragging === 'start' ? 'bg-amber-300 border-amber-200 scale-125' : 'bg-amber-400 border-amber-300'
          }`}
          style={{ left: `calc(${startPercent}% - 8px)` }}
        />

        {/* Thumb end */}
        <div
          className={`absolute top-1/2 -translate-y-1/2 w-4 h-4 rounded-full border-2 shadow-lg transition-transform ${
            dragging === 'end' ? 'bg-amber-300 border-amber-200 scale-125' : 'bg-amber-400 border-amber-300'
          }`}
          style={{ left: `calc(${endPercent}% - 8px)` }}
        />
      </div>

      <span className="text-xs text-amber-400 font-mono w-12">{minutesToTime(endTime)}</span>
    </div>
  )
}

interface MarkerProps {
  note: Note
  position: number
  isAbove: boolean
  isSelected: boolean
  onClick: () => void
}

function TimelineMarker({ note, position, isAbove, isSelected, onClick }: MarkerProps) {
  return (
    <div
      className={`absolute cursor-pointer transition-all hover:z-20 ${
        isSelected ? 'z-30' : 'z-10'
      }`}
      style={{
        left: `${position}%`,
        bottom: isAbove ? '17px' : 'auto',
        top: isAbove ? 'auto' : '17px',
        transform: 'translateX(-50%)'
      }}
      onClick={onClick}
    >
      {/* Ligne verticale vers la timeline */}
      <div
        className="absolute left-1/2 w-px bg-ogmit-border h-4"
        style={{
          top: isAbove ? '100%' : 'auto',
          bottom: isAbove ? 'auto' : '100%'
        }}
      />

      {/* Carte marqueur */}
      <div
        className={`px-2 py-1.5 rounded-lg border text-xs whitespace-nowrap transition-colors ${
          isSelected
            ? 'bg-amber-900/80 border-amber-500 shadow-lg shadow-amber-500/20'
            : 'bg-ogmit-border border-ogmit-card hover:bg-ogmit-card-hover hover:border-ogmit-accent'
        }`}
      >
        <div className="flex items-center gap-1.5 mb-1">
          <User className="w-3 h-3 text-purple-400" />
          <span className="font-medium text-white">{note.operator || '?'}</span>
          {note.camera && (
            <>
              <Camera className="w-3 h-3 text-ogmit-text-muted ml-1" />
              <span className="text-ogmit-text-muted">{note.camera}</span>
            </>
          )}
        </div>

        {note.competitors && note.competitors.length > 0 && (
          <div className="flex items-center gap-1 mb-1">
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

        <StarRating rating={note.rating} />

        {note.time && (
          <div className="text-[10px] text-ogmit-text-muted mt-0.5">{note.time}</div>
        )}
      </div>
    </div>
  )
}

interface DayTimelineProps {
  day: string
  notes: Note[]
  selectedNote: Note | null
  onSelect: (note: Note) => void
  onDeselect: () => void
  onLink: (note: Note) => void
  isExpanded: boolean
  onToggle: () => void
  showDetail: boolean // true si la note selectionnee appartient a ce jour
}

function DayTimeline({ day, notes, selectedNote, onSelect, onDeselect, onLink, isExpanded, onToggle, showDetail }: DayTimelineProps) {
  // Calculer les bornes par defaut basees sur les notes
  const defaultRange = useMemo(() => {
    if (notes.length === 0) return { start: 0, end: 1440 }

    const times = notes.map(n => timeToMinutes(n.time, n.created_at))
    const minTime = Math.min(...times)
    const maxTime = Math.max(...times)

    // Ajouter 1h de marge de chaque cote
    const start = Math.max(0, Math.floor((minTime - 60) / 60) * 60)
    const end = Math.min(1440, Math.ceil((maxTime + 60) / 60) * 60)

    return { start, end }
  }, [notes])

  const [timeRange, setTimeRange] = useState(defaultRange)

  // Filtrer les notes dans le range
  const filteredNotes = useMemo(() => {
    return notes.filter(note => {
      const mins = timeToMinutes(note.time, note.created_at)
      return mins >= timeRange.start && mins <= timeRange.end
    })
  }, [notes, timeRange])

  // Trier par heure
  const sortedNotes = useMemo(() => {
    return [...filteredNotes].sort((a, b) => {
      const posA = timeToMinutes(a.time, a.created_at)
      const posB = timeToMinutes(b.time, b.created_at)
      return posA - posB
    })
  }, [filteredNotes])

  // Calculer les marqueurs d'heure a afficher
  const hourMarkers = useMemo(() => {
    const startHour = Math.floor(timeRange.start / 60)
    const endHour = Math.ceil(timeRange.end / 60)
    const markers = []

    // Determiner l'intervalle selon la plage
    const rangeHours = endHour - startHour
    const interval = rangeHours <= 6 ? 1 : rangeHours <= 12 ? 2 : 3

    for (let h = startHour; h <= endHour; h += interval) {
      markers.push(h)
    }
    // Toujours inclure la fin
    if (markers[markers.length - 1] !== endHour) {
      markers.push(endHour)
    }

    return markers
  }, [timeRange])

  // Position d'une note sur la timeline (0-100%)
  const getNotePosition = (note: Note): number => {
    const mins = timeToMinutes(note.time, note.created_at)
    const rangeSize = timeRange.end - timeRange.start
    if (rangeSize === 0) return 50
    return ((mins - timeRange.start) / rangeSize) * 100
  }

  // Verifie si le range est different du defaut
  const isRangeModified = timeRange.start !== defaultRange.start || timeRange.end !== defaultRange.end

  return (
    <div className="mb-4 bg-ogmit-bg rounded-lg border border-ogmit-border">
      {/* Header */}
      <div className="flex items-center gap-4 p-3 hover:bg-ogmit-card/30 transition-colors rounded-t-lg">
        {/* Zone cliquable pour replier: Chevron + Date + Count */}
        <div
          className="flex items-center gap-3 cursor-pointer hover:opacity-80 transition"
          onClick={onToggle}
        >
          {/* Chevron */}
          {isExpanded ? (
            <ChevronDown className="w-5 h-5 text-ogmit-text-muted" />
          ) : (
            <ChevronRight className="w-5 h-5 text-ogmit-text-muted" />
          )}

          {/* Date et count */}
          <h3 className="text-lg font-semibold text-white">{formatDay(day)}</h3>
          <span className="text-sm text-ogmit-text-muted">
            {notes.length} note{notes.length > 1 ? 's' : ''}
          </span>
        </div>

        {/* Bouton reset + Slider (seulement si expande) */}
        {isExpanded && (
          <>
            {/* Bouton reset */}
            <button
              onClick={() => setTimeRange(defaultRange)}
              className={`p-1.5 rounded transition ${
                isRangeModified
                  ? 'bg-emerald-600 hover:bg-emerald-500 text-white'
                  : 'bg-ogmit-border text-ogmit-text-muted cursor-not-allowed'
              }`}
              disabled={!isRangeModified}
              title="Reinitialiser la plage horaire"
            >
              <RotateCcw className="w-4 h-4" />
            </button>

            {/* Slider de plage horaire */}
            <div className="flex-1">
              <TimeRangeSlider
                startTime={timeRange.start}
                endTime={timeRange.end}
                onChange={(start, end) => setTimeRange({ start, end })}
              />
            </div>
          </>
        )}
      </div>

      {/* Contenu repliable */}
      {isExpanded && (
        <div className="px-3 pb-4 overflow-hidden">
          {/* Info filtre */}
          {filteredNotes.length !== notes.length && (
            <div className="text-xs text-amber-400 mb-2">
              {filteredNotes.length} note{filteredNotes.length > 1 ? 's' : ''} affichee{filteredNotes.length > 1 ? 's' : ''} sur {notes.length}
            </div>
          )}

          {/* Container de la timeline avec marges pour les cartes */}
          <div className="relative px-4 mt-28 mb-24">
            {/* Barre de timeline - les marqueurs sont positionnes dedans */}
            <div className="relative h-1 bg-ogmit-border rounded-full">
              {/* Marqueurs d'heure dynamiques */}
              {hourMarkers.map(hour => {
                const position = ((hour * 60 - timeRange.start) / (timeRange.end - timeRange.start)) * 100
                if (position < 0 || position > 100) return null
                return (
                  <div
                    key={hour}
                    className="absolute top-1/2 -translate-y-1/2"
                    style={{ left: `${position}%` }}
                  >
                    <div className="w-2 h-2 bg-ogmit-border rounded-full -translate-x-1/2" />
                    <div className="absolute top-4 left-1/2 -translate-x-1/2 text-xs text-ogmit-text-muted whitespace-nowrap">
                      {hour}h
                    </div>
                  </div>
                )
              })}

              {/* Points sur la timeline */}
              {sortedNotes.map(note => {
                const position = getNotePosition(note)
                return (
                  <div
                    key={note.id}
                    className={`absolute top-1/2 -translate-y-1/2 w-3 h-3 rounded-full border-2 cursor-pointer transition-all ${
                      selectedNote?.id === note.id
                        ? 'bg-amber-400 border-amber-300 scale-125'
                        : 'bg-ogmit-text-muted border-ogmit-text hover:bg-amber-400 hover:border-amber-300'
                    }`}
                    style={{ left: `${position}%`, transform: 'translate(-50%, -50%)' }}
                    onClick={() => onSelect(note)}
                  />
                )
              })}

              {/* Marqueurs avec infos - maintenant enfants de la barre */}
              {sortedNotes.map((note, index) => {
                const position = getNotePosition(note)
                const isAbove = index % 2 === 0

                return (
                  <TimelineMarker
                    key={note.id}
                    note={note}
                    position={position}
                    isAbove={isAbove}
                    isSelected={selectedNote?.id === note.id}
                    onClick={() => onSelect(note)}
                  />
                )
              })}
            </div>
          </div>
        </div>
      )}

      {/* Detail de la note selectionnee - affiche en dessous de cette timeline */}
      {showDetail && selectedNote && (
        <div className="px-3 pb-4">
          <NoteDetail
            note={selectedNote}
            onClose={onDeselect}
            onLink={() => onLink(selectedNote)}
          />
        </div>
      )}
    </div>
  )
}

export default function TimelineView({ notes, selectedNote, onSelect, onDeselect, onLink, isLoading }: TimelineViewProps) {
  // Grouper les notes par jour
  const notesByDay = useMemo(() => {
    return notes.reduce((acc, note) => {
      const day = getNoteDay(note)
      if (!acc[day]) acc[day] = []
      acc[day].push(note)
      return acc
    }, {} as Record<string, Note[]>)
  }, [notes])

  // Trier les jours (plus recent en premier)
  const sortedDays = useMemo(() => {
    return Object.keys(notesByDay).sort().reverse()
  }, [notesByDay])

  // Etat d'expansion par jour (par defaut: seul le premier jour est expande)
  const [expandedDays, setExpandedDays] = useState<Record<string, boolean>>(() => {
    const initial: Record<string, boolean> = {}
    sortedDays.forEach((day, index) => {
      initial[day] = index === 0 // Premier jour (le plus recent) expande
    })
    return initial
  })

  const toggleDay = (day: string) => {
    setExpandedDays(prev => ({
      ...prev,
      [day]: !prev[day]
    }))
  }

  // Determiner a quel jour appartient la note selectionnee
  const selectedNoteDay = selectedNote ? getNoteDay(selectedNote) : null

  if (isLoading) {
    return (
      <div className="space-y-4">
        {[1, 2].map(i => (
          <div key={i} className="animate-pulse bg-ogmit-bg rounded-lg border border-ogmit-border p-4">
            <div className="h-6 bg-ogmit-card rounded w-48 mb-4" />
            <div className="h-1 bg-ogmit-card rounded-full" />
          </div>
        ))}
      </div>
    )
  }

  if (notes.length === 0) {
    return (
      <div className="text-center py-12">
        <div className="text-6xl mb-4">-</div>
        <h3 className="text-lg font-medium text-white mb-2">Aucune note</h3>
        <p className="text-ogmit-text-muted">
          Les notes apparaitront sur la timeline apres synchronisation
        </p>
      </div>
    )
  }

  return (
    <div>
      <div className="text-xs text-ogmit-text-muted mb-4">
        {notes.length} note{notes.length > 1 ? 's' : ''} sur {sortedDays.length} jour{sortedDays.length > 1 ? 's' : ''}
      </div>

      {sortedDays.map(day => (
        <DayTimeline
          key={day}
          day={day}
          notes={notesByDay[day]}
          selectedNote={selectedNote}
          onSelect={onSelect}
          onDeselect={onDeselect}
          onLink={onLink}
          isExpanded={expandedDays[day] ?? false}
          onToggle={() => toggleDay(day)}
          showDetail={selectedNoteDay === day}
        />
      ))}
    </div>
  )
}
