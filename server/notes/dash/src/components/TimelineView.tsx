import React, { useState, useMemo } from 'react'
import { ChevronDown, ChevronRight, RotateCcw, ChevronsUpDown, ChevronsDownUp } from 'lucide-react'
import type { Note } from '../App'
import NoteCard from './NoteCard'

export interface TimelineViewProps {
  notes: Note[]
  selectedNote: Note | null
  onSelect: (note: Note) => void
  onDetail: (note: Note) => void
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

interface DayTimelineProps {
  day: string
  notes: Note[]
  selectedNote: Note | null
  onSelect: (note: Note) => void
  onDetail: (note: Note) => void
  isExpanded: boolean
  onToggle: () => void
}

function DayTimeline({ day, notes, selectedNote, onSelect, onDetail, isExpanded, onToggle }: DayTimelineProps) {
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
      <div
        className={`flex items-center gap-4 p-3 transition-colors rounded-t-lg ${
          !isExpanded ? 'cursor-pointer hover:bg-ogmit-card/30' : ''
        }`}
        onClick={!isExpanded ? onToggle : undefined}
      >
        {/* Zone cliquable pour replier (quand déplié): Chevron + Date + Count */}
        <div
          className={`flex items-center gap-3 ${isExpanded ? 'cursor-pointer hover:opacity-80' : ''} transition`}
          onClick={isExpanded ? onToggle : undefined}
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
        {isExpanded ? (
          <>
            {/* Bouton reset */}
            <button
              onClick={(e) => { e.stopPropagation(); setTimeRange(defaultRange) }}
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

            {/* Slider de plage horaire - ne déclenche pas le toggle */}
            <div className="flex-1" onClick={(e) => e.stopPropagation()}>
              <TimeRangeSlider
                startTime={timeRange.start}
                endTime={timeRange.end}
                onChange={(start, end) => setTimeRange({ start, end })}
              />
            </div>
          </>
        ) : (
          /* Indicateur visuel quand replié */
          <div className="flex-1 flex justify-end">
            <span className="text-xs text-ogmit-text-muted">Cliquer pour déplier</span>
          </div>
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
          <div className="relative px-4 mt-36 mb-32">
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

              {/* Marqueurs avec NoteCard - simple clic ouvre le detail */}
              {sortedNotes.map((note, index) => {
                const position = getNotePosition(note)
                const isAbove = index % 2 === 0

                return (
                  <div
                    key={note.id}
                    className={`absolute transition-all hover:z-20 ${
                      selectedNote?.id === note.id ? 'z-30' : 'z-10'
                    }`}
                    style={{
                      left: `${position}%`,
                      bottom: isAbove ? '20px' : 'auto',
                      top: isAbove ? 'auto' : '20px',
                      transform: 'translateX(-50%)'
                    }}
                  >
                    {/* Ligne verticale vers la timeline */}
                    <div
                      className="absolute left-1/2 w-px bg-ogmit-border h-4"
                      style={{
                        top: isAbove ? '100%' : 'auto',
                        bottom: isAbove ? 'auto' : '100%'
                      }}
                    />
                    {/* NoteCard en mode timeline - clic ouvre detail */}
                    <NoteCard
                      note={note}
                      variant="timeline"
                      isSelected={selectedNote?.id === note.id}
                      onClick={() => onDetail(note)}
                    />
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default function TimelineView({ notes, selectedNote, onSelect, onDetail, isLoading }: TimelineViewProps) {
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

  const expandAll = () => {
    const allExpanded: Record<string, boolean> = {}
    sortedDays.forEach(day => { allExpanded[day] = true })
    setExpandedDays(allExpanded)
  }

  const collapseAll = () => {
    const allCollapsed: Record<string, boolean> = {}
    sortedDays.forEach(day => { allCollapsed[day] = false })
    setExpandedDays(allCollapsed)
  }

  // Compte les jours dépliés
  const expandedCount = Object.values(expandedDays).filter(Boolean).length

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
      {/* Header avec compteur et boutons expand/collapse */}
      <div className="flex items-center justify-between mb-4">
        <div className="text-xs text-ogmit-text-muted">
          {notes.length} note{notes.length > 1 ? 's' : ''} sur {sortedDays.length} jour{sortedDays.length > 1 ? 's' : ''}
        </div>
        {sortedDays.length > 1 && (
          <div className="flex items-center gap-2">
            <button
              onClick={expandAll}
              disabled={expandedCount === sortedDays.length}
              className={`flex items-center gap-1 px-2 py-1 rounded text-xs transition ${
                expandedCount === sortedDays.length
                  ? 'bg-ogmit-border/50 text-ogmit-text-muted cursor-not-allowed'
                  : 'bg-ogmit-border hover:bg-ogmit-card-hover text-ogmit-text-muted hover:text-white'
              }`}
              title="Tout déplier"
            >
              <ChevronsUpDown className="w-3.5 h-3.5" />
              Tout déplier
            </button>
            <button
              onClick={collapseAll}
              disabled={expandedCount === 0}
              className={`flex items-center gap-1 px-2 py-1 rounded text-xs transition ${
                expandedCount === 0
                  ? 'bg-ogmit-border/50 text-ogmit-text-muted cursor-not-allowed'
                  : 'bg-ogmit-border hover:bg-ogmit-card-hover text-ogmit-text-muted hover:text-white'
              }`}
              title="Tout replier"
            >
              <ChevronsDownUp className="w-3.5 h-3.5" />
              Tout replier
            </button>
          </div>
        )}
      </div>

      {sortedDays.map((day, index) => (
        <DayTimeline
          key={day}
          day={day}
          notes={notesByDay[day]}
          selectedNote={selectedNote}
          onSelect={onSelect}
          onDetail={onDetail}
          isExpanded={expandedDays[day] ?? (index === 0)}
          onToggle={() => toggleDay(day)}
        />
      ))}
    </div>
  )
}
