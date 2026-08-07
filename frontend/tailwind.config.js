/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: "class",
  content: [
    "./pages/**/*.{js,ts,jsx,tsx}",
    "./components/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: { DEFAULT: "var(--primary)", dark: "#00a88a" },
        secondary: "var(--secondary)",
        dark: { DEFAULT: "var(--bg)", light: "var(--bg-light)", card: "var(--card)" },
      },
      backgroundColor: {
        subtle: "var(--bg-subtle)",
      },
      borderColor: {
        subtle: "var(--border-subtle)",
      },
      textColor: {
        onglass: "var(--text-onglass)",
      },
      fontFamily: {
        mono: ["JetBrains Mono", "Fira Code", "monospace"],
      },
    },
  },
  plugins: [],
};
