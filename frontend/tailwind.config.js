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
        ink: "#13201B",
        muted: "#52605A",
        forest: {
          DEFAULT: "#1F513F",
          dark: "#173E30",
          light: "#2B6E56",
          soft: "#EAF3EE",
        },
        paper: "#F6F7F4",
        sand: "#ECEFE9",
        amberbrand: "#B45309",
        danger: "#B91C1C",
      },
      boxShadow: {
        card: "0 1px 2px rgba(19, 32, 27, 0.04), 0 4px 12px rgba(19, 32, 27, 0.03)",
        soft: "0 8px 30px rgba(19, 32, 27, 0.07)",
      },
    },
  },
  plugins: [],
};
