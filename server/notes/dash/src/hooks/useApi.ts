import { useCallback } from 'react'
import type { Note, Task, Stats } from '../App'
import { getToken } from '../services/api'

const API_BASE = '/api'

interface FetchNotesParams {
  filter?: string
  operator?: string
  day?: string
  limit?: number
  offset?: number
}

// Fonction pour obtenir les headers avec le token dynamique
const getHeaders = (): HeadersInit => {
  const token = getToken()
  return {
    'Content-Type': 'application/json',
    ...(token && { 'X-API-Token': token })
  }
}

export function useApi() {

  const fetchNotes = useCallback(async (params: FetchNotesParams = {}): Promise<Note[]> => {
    const queryParams = new URLSearchParams()
    if (params.filter && params.filter !== 'all') queryParams.set('filter', params.filter)
    if (params.operator) queryParams.set('operator', params.operator)
    if (params.day) queryParams.set('day', params.day)
    if (params.limit) queryParams.set('limit', params.limit.toString())
    if (params.offset) queryParams.set('offset', params.offset.toString())

    const url = `${API_BASE}/notes${queryParams.toString() ? '?' + queryParams.toString() : ''}`
    const response = await fetch(url, { headers: getHeaders() })

    if (!response.ok) {
      throw new Error(`Erreur API: ${response.status}`)
    }

    const data = await response.json()
    return data.notes || []
  }, [])

  const fetchStats = useCallback(async (): Promise<Stats> => {
    const response = await fetch(`${API_BASE}/stats`, { headers: getHeaders() })

    if (!response.ok) {
      throw new Error(`Erreur API: ${response.status}`)
    }

    return response.json()
  }, [])

  const fetchTasks = useCallback(async (): Promise<Task[]> => {
    const response = await fetch(`${API_BASE}/tasks`, { headers: getHeaders() })

    if (!response.ok) {
      throw new Error(`Erreur API: ${response.status}`)
    }

    const data = await response.json()
    return data.tasks || []
  }, [])

  const linkNoteToTask = useCallback(async (noteId: string, taskId: string): Promise<void> => {
    const response = await fetch(`${API_BASE}/notes/${noteId}/link`, {
      method: 'POST',
      headers: getHeaders(),
      body: JSON.stringify({ task_id: taskId, link_type: 'task' })
    })

    if (!response.ok) {
      throw new Error(`Erreur liaison: ${response.status}`)
    }
  }, [])

  const unlinkNote = useCallback(async (noteId: string): Promise<void> => {
    const response = await fetch(`${API_BASE}/notes/${noteId}/unlink`, {
      method: 'POST',
      headers: getHeaders()
    })

    if (!response.ok) {
      throw new Error(`Erreur déliaison: ${response.status}`)
    }
  }, [])

  const autoMatch = useCallback(async (): Promise<{ matched: number; failed: number }> => {
    const response = await fetch(`${API_BASE}/notes/auto-match`, {
      method: 'POST',
      headers: getHeaders()
    })

    if (!response.ok) {
      throw new Error(`Erreur auto-match: ${response.status}`)
    }

    return response.json()
  }, [])

  const updateNote = useCallback(async (noteId: string, updates: Partial<Note>): Promise<Note> => {
    const response = await fetch(`${API_BASE}/notes/${noteId}`, {
      method: 'PUT',
      headers: getHeaders(),
      body: JSON.stringify(updates)
    })

    if (!response.ok) {
      throw new Error(`Erreur mise à jour: ${response.status}`)
    }

    return response.json()
  }, [])

  const deleteNote = useCallback(async (noteId: string): Promise<void> => {
    const response = await fetch(`${API_BASE}/notes/${noteId}`, {
      method: 'DELETE',
      headers: getHeaders()
    })

    if (!response.ok) {
      throw new Error(`Erreur suppression: ${response.status}`)
    }
  }, [])

  // v1.1.0: Stats système Unraid
  const fetchSystemStats = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/system/stats`, { headers: getHeaders() })
      if (!response.ok) {
        return null
      }
      return response.json()
    } catch {
      return null
    }
  }, [])

  return {
    fetchNotes,
    fetchStats,
    fetchTasks,
    linkNoteToTask,
    unlinkNote,
    autoMatch,
    updateNote,
    deleteNote,
    fetchSystemStats
  }
}
