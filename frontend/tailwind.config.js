/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,jsx}",
    "./components/**/*.{js,jsx}",
    "./lib/**/*.{js,jsx}",
  ],
  theme: {
    extend: {
      colors: {
        ink: "#0F1D18",
        muted: "#52635C",
        forest: {
          DEFAULT: "#114B3A",
          dark: "#0A3327",
          light: "#1E6B54",
          soft: "#E9F5F0",
        },
        paper: "#F7F8F6",
        sand: "#ECEFE9",
        amberbrand: "#B45309",
        danger: "#B91C1C",
      },
      boxShadow: {
        card: "0 1px 2px rgba(15, 29, 24, 0.035), 0 6px 20px rgba(15, 29, 24, 0.03)",
        elevated: "0 4px 12px rgba(15, 29, 24, 0.06), 0 18px 40px rgba(15, 29, 24, 0.06)",
        soft: "0 12px 36px rgba(15, 29, 24, 0.08)",
      },
    },
  },
  plugins: [],
};
