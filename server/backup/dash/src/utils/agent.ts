/**
 * Utilitaires pour les agents O-GMIT
 * v12.4: Extraction de la logique dupliquée
 */

import type { Job } from '../types/api';

/**
 * Nettoie le nom d'un agent en retirant le suffixe hash.
 * Exemple: "MacBook-Pro-de-Remi-ab12cd" → "MacBook-Pro-de-Remi"
 *
 * @param raw - Identifiant brut de l'agent
 * @returns Nom nettoyé ou "Inconnu" si vide
 */
export function cleanAgentName(raw: string): string {
  if (!raw) return 'Inconnu';
  // Retirer les suffixes hash avec tiret: "-abc123" (4-6 caractères hexa en fin de nom)
  return raw.replace(/-[a-fA-F0-9]{4,6}$/, '').trim() || 'Inconnu';
}

/**
 * Détermine si un job provient d'un agent web (PWA).
 *
 * @param job - Job à vérifier
 * @returns true si le job provient d'un agent web
 */
export function isWebAgent(job: Job): boolean {
  return job.source === 'Agent Web' || job.drive_mountpoint === 'Agent Web';
}
