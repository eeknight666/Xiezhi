/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{vue,js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        'xiezhi': {
          'blue': '#3b82f6',
          'purple': '#8b5cf6',
          'red': '#ef4444',
          'green': '#22c55e',
          'amber': '#f59e0b',
        }
      }
    },
  },
  plugins: [],
}
