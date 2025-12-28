/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // v2.1.1: B3 Notes Dashboard - Bleu (hover plus visible) (2025-12-23)
        'ogmit': {
          'bg': '#1E1E1F',           // Fond global bleu-noir
          'card': '#1F252E',         // Cartes bleu sombre
          'card-hover': '#2C3442',   // Cartes hover (+15% - plus visible)
          'border': '#2A3039',       // Bordures (+10%)
          'text': '#e2e8f0',
          'text-muted': '#9ca3af',
          'accent': '#1C3253',       // Bleu signature B3
          'accent-hover': '#254068', // Accent hover (+20% plus clair)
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
