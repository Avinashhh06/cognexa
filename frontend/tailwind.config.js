/** @type {import('tailwindcss').Config} */
// Dark theme: the existing `slate` scale is inverted so every page that already
// uses slate-* classes automatically becomes dark (slate-900 = brightest text).
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#1d1f4d",
          100: "#2a2d6b",
          400: "#a99dff",
          500: "#8b7bff",
          600: "#7461f7",
          700: "#c9c2ff",
          900: "#13235c",
        },
        accent: { DEFAULT: "#4fd8e8", warm: "#ffb86b" },
        slate: {
          50: "#0d1026",
          100: "#151936",
          200: "#262b57",
          300: "#363d73",
          400: "#7d86b8",
          500: "#98a1cf",
          600: "#b4bbe0",
          700: "#cbd0ee",
          800: "#e0e3f7",
          900: "#f3f4ff",
        },
        emerald: { 50: "#0f2c2a", 200: "#1d5a52", 500: "#34d3a1", 700: "#6ee7bf" },
        amber: { 50: "#2e2410", 200: "#6b5320", 500: "#ffb86b", 800: "#ffd08f", 900: "#ffe0b3" },
        rose: { 50: "#341424", 200: "#7a2a46", 600: "#fb7192", 700: "#ff9db4", 800: "#ffc0cf" },
        surface: { DEFAULT: "#080a1c", card: "#11142d", muted: "#151936" },
      },
      fontFamily: {
        sans: ["Manrope", "system-ui", "-apple-system", "sans-serif"],
        display: ["Sora", "Manrope", "system-ui", "sans-serif"],
      },
      boxShadow: {
        glow: "0 0 0 1px rgba(139,123,255,.35), 0 10px 40px -10px rgba(116,97,247,.55)",
      },
    },
  },
  plugins: [],
};
