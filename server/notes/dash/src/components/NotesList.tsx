/**
 * NotesList - Vue liste des notes avec groupement et filtres
 *
 * Utilise les composants partagés NoteCard et GroupControls
 * Inspiré du HistoryPanel de B1 Backup
 */

import { useState, useMemo, useEffect } from 'react'
import { ChevronDown, ChevronRight, ChevronsUpDown, ChevronsDownUp } from 'lucide-react'
import type { Note } from '../App'
import NoteCard from './NoteCard'
import GroupControls, {
  type GroupBy,
  type SortBy,
  type SortOrder,
  groupNotes,
  sortNotes,
  getGroupLabel,
  getGroupIcon
} from './GroupControls'

export interface NotesListProps {
  notes: Note[]
  selectedNote: Note | null
  onDetail: (note: Note) => void
  onLink: (note: Note) => void
  onEdit: (note: Note) => void
  isLoading: boolean
}

export default function NotesList({
  notes,
  selectedNote,
  onDetail,
  onLink,
  onEdit,
  isLoading
}: NotesListProps) {
  // State pour groupement et tri
  const [groupBy, setGroupBy] = useState<GroupBy>('day')
  const [sortBy, setSortBy] = useState<SortBy>('time')
  const [sortOrder, setSortOrder] = useState<SortOrder>('desc')

  // State pour filtres locaux
  const [filterOperators, setFilterOperators] = useState<Set<string>>(new Set())
  const [filterCameras, setFilterCameras] = useState<Set<string>>(new Set())
  const [filterLinked, setFilterLinked] = useState<'all' | 'linked' | 'unlinked'>('all')

  // State pour groupes dépliés (le premier groupe sera auto-expandu)
  const [expandedGroups, setExpandedGroups] = useState<Set<string>>(new Set())

  // Appliquer les filtres locaux
  const filteredNotes = useMemo(() => {
    return notes.filter(note => {
      // Filtre opérateur
      if (filterOperators.size > 0 && !filterOperators.has(note.operator)) {
        return false
      }
      // Filtre caméra
      if (filterCameras.size > 0 && (!note.camera || !filterCameras.has(note.camera))) {
        return false
      }
      // Filtre liaison
      if (filterLinked === 'linked' && !note.linked_task_id && !note.linked_file_id) {
        return false
      }
      if (filterLinked === 'unlinked' && (note.linked_task_id || note.linked_file_id)) {
        return false
      }
      return true
    })
  }, [notes, filterOperators, filterCameras, filterLinked])

  // Grouper et trier les notes
  const groupedNotes = useMemo(() => {
    const groups = groupNotes(filteredNotes, groupBy)
    // Trier chaque groupe
    groups.forEach((groupNotes, key) => {
      groups.set(key, sortNotes(groupNotes, sortBy, sortOrder))
    })
    // Trier les clés des groupes (dates décroissantes, autres alphabétiques)
    const sortedKeys = [...groups.keys()].sort((a, b) => {
      if (groupBy === 'day') {
        return sortOrder === 'desc' ? b.localeCompare(a) : a.localeCompare(b)
      }
      return a.localeCompare(b)
    })
    const sortedGroups = new Map<string, Note[]>()
    sortedKeys.forEach(key => {
      sortedGroups.set(key, groups.get(key)!)
    })
    return sortedGroups
  }, [filteredNotes, groupBy, sortBy, sortOrder])

  // Auto-expand le premier groupe quand les donnees changent
  useEffect(() => {
    const firstKey = [...groupedNotes.keys()][0]
    if (firstKey) {
      setExpandedGroups(new Set([firstKey]))
    }
  }, [groupedNotes.size, groupBy])

  // Toggle groupe
  const toggleGroup = (key: string) => {
    const newExpanded = new Set(expandedGroups)
    if (newExpanded.has(key)) {
      newExpanded.delete(key)
    } else {
      newExpanded.add(key)
    }
    setExpandedGroups(newExpanded)
  }

  // Tout déplier
  const expandAll = () => {
    setExpandedGroups(new Set(groupedNotes.keys()))
  }

  // Tout replier
  const collapseAll = () => {
    setExpandedGroups(new Set())
  }

  // Nombre de groupes
  const groupCount = groupedNotes.size

  if (isLoading) {
    return (
      <div className="space-y-4">
        <div className="bg-ogmit-card rounded-lg border border-ogmit-border p-2 animate-pulse">
          <div className="h-8 bg-ogmit-border rounded"></div>
        </div>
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

  const GroupIcon = getGroupIcon(groupBy)

  return (
    <div className="space-y-4">
      {/* Barre de contrôles */}
      <GroupControls
        notes={notes}
        groupBy={groupBy}
        onGroupByChange={setGroupBy}
        sortBy={sortBy}
        onSortByChange={setSortBy}
        sortOrder={sortOrder}
        onSortOrderChange={setSortOrder}
        filterOperators={filterOperators}
        onFilterOperatorsChange={setFilterOperators}
        filterCameras={filterCameras}
        onFilterCamerasChange={setFilterCameras}
        filterLinked={filterLinked}
        onFilterLinkedChange={setFilterLinked}
      />

      {/* Compteur + boutons expand/collapse */}
      <div className="flex items-center justify-between">
        <div className="text-xs text-ogmit-text-muted">
          {filteredNotes.length} note{filteredNotes.length > 1 ? 's' : ''}
          {filteredNotes.length !== notes.length && ` (sur ${notes.length})`}
        </div>
        {groupBy !== 'none' && groupCount > 1 && (
          <div className="flex items-center gap-2">
            <button
              onClick={expandAll}
              disabled={expandedGroups.size === groupCount}
              className={`flex items-center gap-1 px-2 py-1 rounded text-xs transition ${
                expandedGroups.size === groupCount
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
              disabled={expandedGroups.size === 0}
              className={`flex items-center gap-1 px-2 py-1 rounded text-xs transition ${
                expandedGroups.size === 0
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

      {/* Groupes */}
      {groupBy === 'none' ? (
        // Liste plate
        <div className="space-y-2">
          {sortNotes(filteredNotes, sortBy, sortOrder).map(note => (
            <NoteCard
              key={note.id}
              note={note}
              variant="list"
              isSelected={selectedNote?.id === note.id}
              onClick={() => onDetail(note)}
              onLink={() => onLink(note)}
              onEdit={() => onEdit(note)}
            />
          ))}
        </div>
      ) : (
        // Groupes avec accordéon
        <div className="space-y-3">
          {[...groupedNotes.entries()].map(([key, groupNotesList]) => {
            const isExpanded = expandedGroups.has(key)
            return (
              <div key={key} className="bg-ogmit-card rounded-lg border border-ogmit-border overflow-hidden">
                {/* Header du groupe */}
                <button
                  onClick={() => toggleGroup(key)}
                  className="w-full flex items-center gap-3 px-4 py-3 hover:bg-ogmit-card-hover transition-colors"
                >
                  {isExpanded ? (
                    <ChevronDown className="w-4 h-4 text-ogmit-text-muted" />
                  ) : (
                    <ChevronRight className="w-4 h-4 text-ogmit-text-muted" />
                  )}
                  <GroupIcon className="w-4 h-4 text-ogmit-accent" />
                  <span className="font-medium text-white">
                    {getGroupLabel(key, groupBy)}
                  </span>
                  <span className="text-xs text-ogmit-text-muted">
                    ({groupNotesList.length} note{groupNotesList.length > 1 ? 's' : ''})
                  </span>
                </button>

                {/* Contenu du groupe */}
                {isExpanded && (
                  <div className="px-4 pb-4 space-y-2">
                    {groupNotesList.map(note => (
                      <NoteCard
                        key={note.id}
                        note={note}
                        variant="list"
                        isSelected={selectedNote?.id === note.id}
                        onClick={() => onDetail(note)}
                        onLink={() => onLink(note)}
                        onEdit={() => onEdit(note)}
                      />
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
