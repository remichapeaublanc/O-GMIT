/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        'ogmit': {
          // B4 Edit - Palette Violet
          'bg': '#1E1E2E',           // Fond global violet-noir
          'dark': '#1E1E2E',         // Alias pour compatibilité
          'darker': '#16162A',       // Fond plus sombre
          'card': '#252535',         // Cartes violet sombre
          'card-hover': '#2E2E40',   // Cartes hover
          'border': '#3A3A4D',       // Bordures
          'text': '#e2e8f0',         // Texte principal
          'text-muted': '#9ca3af',   // Texte atténué
          'accent': '#8B5CF6',       // VIOLET signature B4
          'accent-hover': '#7C3AED', // Violet hover
          'success': '#10b981',      // Vert
          'warning': '#f59e0b',      // Orange
          'error': '#ef4444',        // Rouge
          'info': '#3b82f6',         // Bleu
        }
      }
    },
  },
  plugins: [],
}
