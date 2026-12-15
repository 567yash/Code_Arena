/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./templates/**/*.html",
    "./static/js/**/*.js",
    "./frontend/**/*.js"
  ],
  corePlugins: {
    // Keep Tailwind's normalize/reset from changing the existing page layouts.
    preflight: false
  },
  theme: {
    extend: {
      colors: {
        arena: {
          navy: "#080d1b",
          surface: "#11182b",
          purple: "#8b5cf6",
          cyan: "#22d3ee"
        }
      }
    }
  },
  daisyui: {
    themes: [
      {
        codearena: {
          "color-scheme": "dark",
          primary: "#8b5cf6",
          "primary-content": "#ffffff",
          secondary: "#6d28d9",
          "secondary-content": "#ffffff",
          accent: "#22d3ee",
          "accent-content": "#08212a",
          neutral: "#182238",
          "neutral-content": "#dbeafe",
          "base-100": "#080d1b",
          "base-200": "#0d1425",
          "base-300": "#172138",
          "base-content": "#e5e7eb",
          info: "#38bdf8",
          success: "#34d399",
          warning: "#fbbf24",
          error: "#fb7185"
        }
      }
    ],
    logs: false
  },
  plugins: [require("daisyui")]
};
