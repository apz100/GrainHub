import type { Config } from "tailwindcss";

export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      // Colour standard: docs/design-colours.md (repo root).
      // No pure white/black anywhere — cream is warm, darkest is field-900/ink.
      colors: {
        ink: "#16211a",
        paper: "#f4f6f4",
        cream: "#fbf7ef",
        brass: "#c79a00",
        wheat: "#f5c518",
        field: {
          50: "#f2f6ef",
          100: "#e2ecdc",
          200: "#c6d9ba",
          600: "#2e7d46",
          700: "#256b3a",
          800: "#1d5c33",
          900: "#123524",
        },
        slate: "#4a5568",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "ui-sans-system", "system-ui", "sans-serif"],
        serif: ["var(--font-serif)", "Georgia", "serif"],
      },
      boxShadow: {
        card: "0 2px 10px rgba(18,53,36,.10), 0 12px 32px -16px rgba(18,53,36,.22)",
        lift: "0 2px 4px rgba(22,33,26,.08), 0 20px 44px -18px rgba(22,33,26,.35)",
      },
      borderRadius: {
        card: "1.25rem",
      },
    },
  },
  plugins: [],
} satisfies Config;
