/** @type {import('tailwindcss').Config} */
const channel = (name) => `rgb(var(--${name}) / <alpha-value>)`;

module.exports = {
  darkMode: "class",
  content: [
    "./pages/**/*.{js,ts,jsx,tsx}",
    "./components/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Channels, so opacity modifiers such as bg-primary/20 are generated.
        primary: { DEFAULT: channel("primary"), dark: channel("primary-strong") },
        secondary: channel("secondary"),
        dark: { DEFAULT: "var(--bg)", light: "var(--bg-light)", card: "var(--card)" },
        // Every panel writes its text and hairlines with white and gray, so both
        // scales follow the theme and the light theme works without panel edits.
        white: channel("ink"),
        gray: {
          50: channel("gray-50"),
          100: channel("gray-100"),
          200: channel("gray-200"),
          300: channel("gray-300"),
          400: channel("gray-400"),
          500: channel("gray-500"),
          600: channel("gray-600"),
          700: channel("gray-700"),
          800: channel("gray-800"),
          900: channel("gray-900"),
          950: channel("gray-950"),
        },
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
      // One caption step under text-xs: every former 7-11px arbitrary size maps here.
      fontSize: {
        "2xs": ["0.6875rem", { lineHeight: "1rem" }],
      },
      fontFamily: {
        mono: ["JetBrains Mono", "SF Mono", "Fira Code", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};
