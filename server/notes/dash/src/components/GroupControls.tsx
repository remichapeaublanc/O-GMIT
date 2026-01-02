/**
 * GroupControls - Barre de contrôle pour groupement et filtres
 *
 * Inspiré du HistoryPanel de B1 Backup
 * Permet de grouper les notes par : Jour, Opérateur, Caméra
 * Et de filtrer par : Opérateur, Caméra, Status de liaison
 */

import { useState } from 'react'
import { Calendar, User, Camera, ChevronDown, RotateCcw, ArrowUpDown } from 'lucide-react'
import type { Note } from '../App'

// Types de groupement
export type GroupBy = 'day' | 'operator' | 'camera' | 'none'

// Types de tri
export type SortBy = 'time' | 'rating'
export type SortOrder = 'asc' | 'desc'

interface GroupControlsProps {
  notes: Note[]
  groupBy: GroupBy
  onGroupByChange: (groupBy: GroupBy) => void
  sortBy: SortBy
  onSortByChange: (sortBy: SortBy) => void
  sortOrder: SortOrder
  onSortOrderChange: (order: SortOrder) => void
  // Filtres
  filterOperators: Set<string>
  onFilterOperatorsChange: (operators: Set<string>) => void
  filterCameras: Set<string>
  onFilterCamerasChange: (cameras: Set<string>) => void
  filterLinked: 'all' | 'linked' | 'unlinked'
  onFilterLinkedChange: (linked: 'all' | 'linked' | 'unlinked') => void
}

// Dropdown multi-sélection pour filtres
function FilterDropdown({
  label,
  icon: Icon,
  options,
  selected,
  onChange,
}: {
  label: string
  icon: React.ComponentType<{ className?: string }>
  options: string[]
  selected: Set<string>
  onChange: (selected: Set<string>) => void
}) {
  const [isOpen, setIsOpen] = useState(false)

  const toggleOption = (option: string) => {
    const newSelected = new Set(selected)
    if (newSelected.has(option)) {
      newSelected.delete(option)
    } else {
      newSelected.add(option)
    }
    onChange(newSelected)
  }

  const clearAll = () => {
    onChange(new Set())
    setIsOpen(false)
  }

  if (options.length === 0) return null

  return (
    <div className="relative">
      <button
        onClick={() => setIsOpen(!isOpen)}
        className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg border transition-colors text-sm ${
          selected.size > 0
            ? 'bg-ogmit-accent/20 border-ogmit-accent text-ogmit-accent'
            : 'bg-ogmit-card border-ogmit-border text-ogmit-text-muted hover:border-ogmit-text-muted'
        }`}
      >
        <Icon className="w-4 h-4" />
        <span>{label}</span>
        {selected.size > 0 && (
          <span className="ml-1 px-1.5 py-0.5 text-xs rounded-full bg-ogmit-accent text-white">
            {selected.size}
          </span>
        )}
        <ChevronDown className="w-3 h-3 ml-1" />
      </button>

      {isOpen && (
        <>
          <div
            className="fixed inset-0 z-10"
            onClick={() => setIsOpen(false)}
          />
          <div className="absolute top-full left-0 mt-1 z-20 min-w-[180px] max-h-[300px] overflow-y-auto bg-ogmit-card border border-ogmit-border rounded-lg shadow-xl">
            {selected.size > 0 && (
              <button
                onClick={clearAll}
                className="w-full px-3 py-2 text-left text-xs text-red-400 hover:bg-red-500/10 border-b border-ogmit-border"
              >
                ✕ Effacer la sélection
              </button>
            )}
            {options.map((option) => (
              <button
                key={option}
                onClick={() => toggleOption(option)}
                className={`w-full px-3 py-2 text-left text-sm hover:bg-ogmit-card-hover transition-colors flex items-center justify-between ${
                  selected.has(option) ? 'text-ogmit-accent' : 'text-ogmit-text'
                }`}
              >
                <span>{option}</span>
                {selected.has(option) && <span>✓</span>}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  )
}

export default function GroupControls({
  notes,
  groupBy,
  onGroupByChange,
  sortBy,
  onSortByChange,
  sortOrder,
  onSortOrderChange,
  filterOperators,
  onFilterOperatorsChange,
  filterCameras,
  onFilterCamerasChange,
  filterLinked,
  onFilterLinkedChange,
}: GroupControlsProps) {
  // Extraire les options de filtres depuis les notes
  const operators = [...new Set(notes.map(n => n.operator))].filter(Boolean).sort()
  const cameras = [...new Set(notes.map(n => n.camera).filter(Boolean) as string[])].sort()

  // Compter les filtres actifs
  const activeFiltersCount = filterOperators.size + filterCameras.size + (filterLinked !== 'all' ? 1 : 0)

  // Reset tous les filtres
  const clearAllFilters = () => {
    onFilterOperatorsChange(new Set())
    onFilterCamerasChange(new Set())
    onFilterLinkedChange('all')
  }

  return (
    <div className="bg-ogmit-card rounded-lg border border-ogmit-border p-2">
      <div className="flex flex-wrap items-center gap-2">
        {/* Sélecteur "Grouper par" */}
        <div className="flex items-center gap-1.5">
          <span className="text-xs text-ogmit-text-muted whitespace-nowrap">Grouper :</span>
          <select
            value={groupBy}
            onChange={(e) => onGroupByChange(e.target.value as GroupBy)}
            className="bg-ogmit-bg border border-ogmit-border rounded px-2 py-1 text-xs text-ogmit-text focus:outline-none focus:ring-1 focus:ring-ogmit-accent"
          >
            <option value="day">📅 Par jour</option>
            <option value="operator">👤 Par opérateur</option>
            <option value="camera">🎥 Par caméra</option>
            <option value="none">📋 Liste plate</option>
          </select>
        </div>

        {/* Sélecteur "Trier par" */}
        <div className="flex items-center gap-1.5">
          <span className="text-xs text-ogmit-text-muted whitespace-nowrap">Trier :</span>
          <select
            value={sortBy}
            onChange={(e) => onSortByChange(e.target.value as SortBy)}
            className="bg-ogmit-bg border border-ogmit-border rounded px-2 py-1 text-xs text-ogmit-text focus:outline-none focus:ring-1 focus:ring-ogmit-accent"
          >
            <option value="time">🕐 Par heure</option>
            <option value="rating">⭐ Par note</option>
          </select>
          <button
            onClick={() => onSortOrderChange(sortOrder === 'asc' ? 'desc' : 'asc')}
            className={`p-1 rounded hover:bg-ogmit-bg transition-colors ${
              sortOrder === 'desc' ? 'text-ogmit-accent' : 'text-ogmit-text-muted'
            }`}
            title={sortOrder === 'desc' ? 'Décroissant' : 'Croissant'}
          >
            <ArrowUpDown className="w-4 h-4" />
          </button>
        </div>

        {/* Séparateur */}
        <div className="w-px h-5 bg-ogmit-border hidden sm:block" />

        {/* Filtres */}
        <FilterDropdown
          label="Opérateur"
          icon={User}
          options={operators}
          selected={filterOperators}
          onChange={onFilterOperatorsChange}
        />
        <FilterDropdown
          label="Caméra"
          icon={Camera}
          options={cameras}
          selected={filterCameras}
          onChange={onFilterCamerasChange}
        />

        {/* Filtre liaison */}
        <select
          value={filterLinked}
          onChange={(e) => onFilterLinkedChange(e.target.value as 'all' | 'linked' | 'unlinked')}
          className={`bg-ogmit-bg border rounded px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-ogmit-accent ${
            filterLinked !== 'all'
              ? 'border-ogmit-accent text-ogmit-accent'
              : 'border-ogmit-border text-ogmit-text'
          }`}
        >
          <option value="all">🔗 Toutes</option>
          <option value="linked">✓ Liées</option>
          <option value="unlinked">✕ Non liées</option>
        </select>

        {/* Spacer */}
        <div className="flex-1" />

        {/* Bouton reset filtres */}
        {activeFiltersCount > 0 && (
          <button
            onClick={clearAllFilters}
            className="p-1.5 rounded hover:bg-red-500/10 text-red-400 hover:text-red-300 transition-colors"
            title="Réinitialiser les filtres"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
        )}
      </div>
    </div>
  )
}

// Helper pour grouper les notes
export function groupNotes(notes: Note[], groupBy: GroupBy): Map<string, Note[]> {
  const groups = new Map<string, Note[]>()

  if (groupBy === 'none') {
    groups.set('all', notes)
    return groups
  }

  notes.forEach(note => {
    let key: string
    switch (groupBy) {
      case 'day':
        key = note.day || new Date(note.created_at).toISOString().split('T')[0]
        break
      case 'operator':
        key = note.operator || 'Non défini'
        break
      case 'camera':
        key = note.camera || 'Non définie'
        break
      default:
        key = 'unknown'
    }

    if (!groups.has(key)) {
      groups.set(key, [])
    }
    groups.get(key)!.push(note)
  })

  return groups
}

// Helper pour trier les notes
export function sortNotes(notes: Note[], sortBy: SortBy, sortOrder: SortOrder): Note[] {
  return [...notes].sort((a, b) => {
    let comparison = 0

    if (sortBy === 'time') {
      const timeA = a.time || '00:00'
      const timeB = b.time || '00:00'
      comparison = timeA.localeCompare(timeB)
    } else if (sortBy === 'rating') {
      comparison = a.rating - b.rating
    }

    return sortOrder === 'desc' ? -comparison : comparison
  })
}

// Helper pour obtenir le label d'un groupe
export function getGroupLabel(key: string, groupBy: GroupBy): string {
  if (groupBy === 'none') return 'Toutes les notes'
  if (groupBy === 'day') {
    const date = new Date(key)
    return date.toLocaleDateString('fr-FR', {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    })
  }
  return key
}

// Helper pour obtenir l'icône d'un groupe
export function getGroupIcon(groupBy: GroupBy) {
  switch (groupBy) {
    case 'day': return Calendar
    case 'operator': return User
    case 'camera': return Camera
    default: return Calendar
  }
}
