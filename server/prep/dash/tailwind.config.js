/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // O-GMIT brand colors (dark theme)
        'ogmit': {
          'bg': '#0f1419',
          'card': '#1a1f2e',
          'card-hover': '#242b3d',
          'border': '#2d3748',
          'text': '#e2e8f0',
          'text-muted': '#a0aec0',
          'accent': '#10b981',
          'accent-hover': '#059669',
          'warning': '#f59e0b',
          'error': '#ef4444',
          'info': '#3b82f6',
        }
      }
    },
  },
  plugins: [],
}
