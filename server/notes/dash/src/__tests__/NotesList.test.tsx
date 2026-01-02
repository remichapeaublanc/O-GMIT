/**
 * Tests pour le composant NotesList
 *
 * NotesList utilise maintenant NoteCard et GroupControls
 */

import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import NotesList from '../components/NotesList'
import type { Note } from '../App'

// Note de test
const createMockNote = (overrides: Partial<Note> = {}): Note => ({
  id: 'note-1',
  content: 'Test note content',
  operator: 'REMI',
  camera: 'A7S3',
  day: '2025-01-02',
  rating: 4,
  time: '14:30',
  time_of_day: 'après-midi',
  other_operators: ['SANDRO'],
  competitors: ['42', '13'],
  location_tags: ['désert'],
  custom_tags: ['moto'],
  latitude: 31.5,
  longitude: -7.2,
  gps_accuracy: 5,
  scene: 'S01',
  shot: 'P01',
  created_at: '2025-01-02T14:30:00Z',
  updated_at: '2025-01-02T14:35:00Z',
  linked_task_id: null,
  linked_file_id: null,
  match_confidence: null,
  device_id: 'device-1',
  ...overrides,
})

describe('NotesList', () => {
  const defaultProps = {
    notes: [] as Note[],
    selectedNote: null,
    onDetail: vi.fn(),
    onLink: vi.fn(),
    onEdit: vi.fn(),
    isLoading: false,
  }

  describe('État de chargement', () => {
    it('affiche un skeleton loader pendant le chargement', () => {
      render(<NotesList {...defaultProps} isLoading={true} />)
      const skeletons = document.querySelectorAll('.animate-pulse')
      expect(skeletons.length).toBeGreaterThan(0)
    })
  })

  describe('Liste vide', () => {
    it('affiche un message quand il n\'y a pas de notes', () => {
      render(<NotesList {...defaultProps} notes={[]} />)
      expect(screen.getByText(/aucune note/i)).toBeInTheDocument()
    })

    it('affiche un message explicatif pour la PWA', () => {
      render(<NotesList {...defaultProps} notes={[]} />)
      expect(screen.getByText(/après synchronisation depuis la pwa/i)).toBeInTheDocument()
    })
  })

  describe('Affichage des notes', () => {
    it('affiche le nombre de notes', () => {
      const notes = [createMockNote(), createMockNote({ id: 'note-2' })]
      render(<NotesList {...defaultProps} notes={notes} />)
      // Le compteur peut afficher "2 notes" plusieurs fois (header + groupe)
      expect(screen.getAllByText(/2 notes/).length).toBeGreaterThan(0)
    })

    it('affiche le singulier pour une seule note', () => {
      render(<NotesList {...defaultProps} notes={[createMockNote()]} />)
      expect(screen.getAllByText(/1 note/).length).toBeGreaterThan(0)
    })

    it('affiche l\'opérateur de la note', () => {
      render(<NotesList {...defaultProps} notes={[createMockNote()]} />)
      expect(screen.getByText('REMI')).toBeInTheDocument()
    })

    it('affiche la caméra de la note', () => {
      render(<NotesList {...defaultProps} notes={[createMockNote()]} />)
      expect(screen.getByText('A7S3')).toBeInTheDocument()
    })

    it('affiche le contenu de la note', () => {
      render(<NotesList {...defaultProps} notes={[createMockNote()]} />)
      expect(screen.getByText('Test note content')).toBeInTheDocument()
    })

    it('affiche les numéros des concurrents', () => {
      render(<NotesList {...defaultProps} notes={[createMockNote()]} />)
      expect(screen.getByText('#42')).toBeInTheDocument()
      expect(screen.getByText('#13')).toBeInTheDocument()
    })

    it('affiche les autres opérateurs', () => {
      render(<NotesList {...defaultProps} notes={[createMockNote()]} />)
      expect(screen.getByText('SANDRO')).toBeInTheDocument()
    })
  })

  describe('Note liée vs non liée', () => {
    it('affiche le bouton Lier pour une note non liée', () => {
      render(<NotesList {...defaultProps} notes={[createMockNote()]} />)
      expect(screen.getByText('Lier')).toBeInTheDocument()
    })

    it('affiche le badge de confiance pour une note liée', () => {
      const linkedNote = createMockNote({
        linked_task_id: 'task-1',
        match_confidence: 'HIGH',
      })
      render(<NotesList {...defaultProps} notes={[linkedNote]} />)
      expect(screen.getByText('HIGH')).toBeInTheDocument()
    })

    it('affiche MANUAL si pas de confidence définie', () => {
      const linkedNote = createMockNote({
        linked_task_id: 'task-1',
        match_confidence: null,
      })
      render(<NotesList {...defaultProps} notes={[linkedNote]} />)
      expect(screen.getByText('MANUAL')).toBeInTheDocument()
    })
  })

  describe('Interactions', () => {
    it('appelle onDetail quand on clique sur une note', () => {
      const onDetail = vi.fn()
      const note = createMockNote()
      render(<NotesList {...defaultProps} notes={[note]} onDetail={onDetail} />)

      fireEvent.click(screen.getByText('Test note content'))
      expect(onDetail).toHaveBeenCalledWith(note)
    })

    it('appelle onLink quand on clique sur le bouton Lier', () => {
      const onLink = vi.fn()
      const note = createMockNote()
      render(<NotesList {...defaultProps} notes={[note]} onLink={onLink} />)

      fireEvent.click(screen.getByText('Lier'))
      expect(onLink).toHaveBeenCalledWith(note)
    })

    it('appelle onEdit quand on clique sur le bouton Modifier', () => {
      const onEdit = vi.fn()
      const note = createMockNote()
      render(<NotesList {...defaultProps} notes={[note]} onEdit={onEdit} />)

      fireEvent.click(screen.getByText('Modifier'))
      expect(onEdit).toHaveBeenCalledWith(note)
    })

    it('ne propage pas le clic du bouton Lier à la note', () => {
      const onDetail = vi.fn()
      const onLink = vi.fn()
      render(
        <NotesList
          {...defaultProps}
          notes={[createMockNote()]}
          onDetail={onDetail}
          onLink={onLink}
        />
      )

      fireEvent.click(screen.getByText('Lier'))
      expect(onLink).toHaveBeenCalled()
      expect(onDetail).not.toHaveBeenCalled()
    })
  })

  describe('Sélection', () => {
    it('applique le style de sélection à la note sélectionnée', () => {
      const note = createMockNote()
      const { container } = render(
        <NotesList {...defaultProps} notes={[note]} selectedNote={note} />
      )

      const selectedCard = container.querySelector('.border-ogmit-accent')
      expect(selectedCard).toBeInTheDocument()
    })
  })

  describe('Étoiles', () => {
    it('affiche les étoiles correspondant au rating', () => {
      const note = createMockNote({ rating: 4 })
      const { container } = render(<NotesList {...defaultProps} notes={[note]} />)

      // 4 étoiles remplies (fill-amber-400)
      const filledStars = container.querySelectorAll('.fill-amber-400')
      expect(filledStars.length).toBe(4)
    })
  })

  describe('GroupControls', () => {
    it('affiche la barre de contrôles de groupement', () => {
      render(<NotesList {...defaultProps} notes={[createMockNote()]} />)
      expect(screen.getByText('Grouper :')).toBeInTheDocument()
      expect(screen.getByText('Trier :')).toBeInTheDocument()
    })

    it('affiche les options de groupement', () => {
      render(<NotesList {...defaultProps} notes={[createMockNote()]} />)
      // Par défaut groupé par jour
      expect(screen.getByDisplayValue(/par jour/i)).toBeInTheDocument()
    })
  })
})
