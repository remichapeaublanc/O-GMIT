/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // v2.1.0: B2 Prep - Jaune/Or (inversé avec B3) (2025-12-23)
        'ogmit': {
          'bg': '#1F1F1E',           // Fond global jaune-noir
          'card': '#2E2D1F',         // Cartes jaune sombre
          'card-hover': '#333224',   // Cartes hover (+5%)
          'border': '#3A392A',       // Bordures (+10%)
          'text': '#e2e8f0',
          'text-muted': '#9ca3af',
          'accent': '#54511D',       // Jaune/Or signature B2
          'accent-hover': '#423F17', // Accent hover (-15%)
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
