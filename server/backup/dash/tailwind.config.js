/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // v2.0.0: B1 Backup - Charte graphique unifiée (2025-12-23)
        'ogmit': {
          'bg': '#1E1F1E',           // Fond global vert-noir
          'card': '#1F2E24',         // Cartes vert sombre
          'card-hover': '#243529',   // Cartes hover (+5%)
          'border': '#2A3A30',       // Bordures (+10%)
          'text': '#e2e8f0',
          'text-muted': '#9ca3af',
          'accent': '#1D542F',       // Vert signature B1
          'accent-hover': '#174023', // Accent hover (-15%)
          // Couleurs sémantiques communes
          'success': '#10b981',
          'warning': '#f59e0b',
          'error': '#ef4444',
          'info': '#3b82f6',
        }
      }
    },
  },
  plugins: [],
}
