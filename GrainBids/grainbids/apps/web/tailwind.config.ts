import type { Config } from "tailwindcss";

export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#16211a",
        paper: "#f7f1e3",
        cream: "#fffaf0",
        brass: "#b88b2a",
        wheat: "#d9b45d",
        field: {
          50: "#f2f6ef",
          100: "#e2ecdc",
          200: "#c6d9ba",
          600: "#3f6b3a",
          700: "#31562e",
          800: "#244224",
          900: "#18301d",
        },
        slate: "#4a5568",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "ui-sans-system", "system-ui", "sans-serif"],
        serif: ["var(--font-serif)", "Georgia", "serif"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(22,33,26,.06), 0 12px 32px -16px rgba(22,33,26,.25)",
        lift: "0 2px 4px rgba(22,33,26,.08), 0 20px 44px -18px rgba(22,33,26,.35)",
      },
      borderRadius: {
        card: "1.25rem",
      },
    },
  },
  plugins: [],
} satisfies Config;
