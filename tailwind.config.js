/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: [
    './src/ui/static/index.html',
    './src/ui/static/js/**/*.js',
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Segoe UI"', '"Segoe UI Variable Text"', 'system-ui', '-apple-system', 'BlinkMacSystemFont', '"Helvetica Neue"', 'Arial', 'sans-serif'],
        mono: ['"Cascadia Mono"', '"Cascadia Code"', 'Consolas', '"JetBrains Mono"', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
};
