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
          'dark': '#1a1a2e',
          'darker': '#16213e',
          'accent': '#e94560',
          'success': '#4ade80',
          'warning': '#fbbf24',
        }
      }
    },
  },
  plugins: [],
}
