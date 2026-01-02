/**
 * Tests pour le composant LoginForm
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { LoginForm } from '../components/LoginForm'
import * as api from '../services/api'

// Mock du module api
vi.mock('../services/api', () => ({
  login: vi.fn(),
}))

describe('LoginForm', () => {
  const mockOnLoginSuccess = vi.fn()

  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('Affichage', () => {
    it('affiche le titre du dashboard', () => {
      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)
      expect(screen.getByText('Notes Dashboard')).toBeInTheDocument()
    })

    it('affiche le champ de saisie du token', () => {
      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)
      expect(screen.getByLabelText(/token d'accès/i)).toBeInTheDocument()
    })

    it('affiche le bouton de connexion', () => {
      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)
      expect(screen.getByRole('button', { name: /se connecter/i })).toBeInTheDocument()
    })

    it('affiche la version du dashboard', () => {
      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)
      expect(screen.getByText(/Notes Dashboard v1.0/i)).toBeInTheDocument()
    })
  })

  describe('Validation', () => {
    it('affiche une erreur si le token est vide', async () => {
      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)

      const submitButton = screen.getByRole('button', { name: /se connecter/i })
      fireEvent.click(submitButton)

      await waitFor(() => {
        expect(screen.getByText(/veuillez entrer un token/i)).toBeInTheDocument()
      })
    })

    it('ne soumet pas le formulaire avec un token vide', async () => {
      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)

      fireEvent.click(screen.getByRole('button', { name: /se connecter/i }))

      expect(api.login).not.toHaveBeenCalled()
    })
  })

  describe('Soumission', () => {
    it('appelle login avec le token saisi', async () => {
      vi.mocked(api.login).mockResolvedValue({ valid: true, name: 'Test User' })

      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)

      const input = screen.getByLabelText(/token d'accès/i)
      fireEvent.change(input, { target: { value: 'my-test-token' } })

      const submitButton = screen.getByRole('button', { name: /se connecter/i })
      fireEvent.click(submitButton)

      await waitFor(() => {
        expect(api.login).toHaveBeenCalledWith('my-test-token')
      })
    })

    it('appelle onLoginSuccess avec le nom utilisateur après succès', async () => {
      vi.mocked(api.login).mockResolvedValue({ valid: true, name: 'Jean Dupont' })

      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)

      fireEvent.change(screen.getByLabelText(/token d'accès/i), {
        target: { value: 'valid-token' },
      })
      fireEvent.click(screen.getByRole('button', { name: /se connecter/i }))

      await waitFor(() => {
        expect(mockOnLoginSuccess).toHaveBeenCalledWith('Jean Dupont')
      })
    })

    it('affiche une erreur si le token est invalide', async () => {
      vi.mocked(api.login).mockResolvedValue({ valid: false, message: 'Token invalide' })

      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)

      fireEvent.change(screen.getByLabelText(/token d'accès/i), {
        target: { value: 'invalid-token' },
      })
      fireEvent.click(screen.getByRole('button', { name: /se connecter/i }))

      await waitFor(() => {
        expect(screen.getByText(/token invalide/i)).toBeInTheDocument()
      })
      expect(mockOnLoginSuccess).not.toHaveBeenCalled()
    })

    it('affiche une erreur en cas d\'échec réseau', async () => {
      vi.mocked(api.login).mockRejectedValue(new Error('Network error'))

      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)

      fireEvent.change(screen.getByLabelText(/token d'accès/i), {
        target: { value: 'some-token' },
      })
      fireEvent.click(screen.getByRole('button', { name: /se connecter/i }))

      await waitFor(() => {
        expect(screen.getByText(/network error/i)).toBeInTheDocument()
      })
    })
  })

  describe('État de chargement', () => {
    it('désactive le bouton pendant le chargement', async () => {
      let resolveLogin: (value: any) => void
      vi.mocked(api.login).mockImplementation(
        () => new Promise((resolve) => { resolveLogin = resolve })
      )

      render(<LoginForm onLoginSuccess={mockOnLoginSuccess} />)

      fireEvent.change(screen.getByLabelText(/token d'accès/i), {
        target: { value: 'test-token' },
      })
      fireEvent.click(screen.getByRole('button', { name: /se connecter/i }))

      await waitFor(() => {
        expect(screen.getByRole('button')).toBeDisabled()
        expect(screen.getByText(/connexion/i)).toBeInTheDocument()
      })

      // Résoudre pour cleanup
      resolveLogin!({ valid: true, name: 'User' })
    })
  })
})
