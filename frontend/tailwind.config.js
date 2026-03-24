/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./src/**/*.{js,jsx,ts,tsx}",
  ],
  darkMode: "class",
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
      },
      colors: {
        surface: {
          primary: "#0a0a0f",
          secondary: "#12121a",
          card: "#1a1a26",
          elevated: "#22222e",
        },
        accent: {
          DEFAULT: "#6366f1",
          hover: "#818cf8",
          glow: "rgba(99, 102, 241, 0.25)",
        },
        muted: "#5a5a6e",
        border: "#2a2a3a",
        zone: {
          quiet: "#22c55e",
          moderate: "#f59e0b",
          loud: "#ef4444",
          filtered: "#3a3a4a",
        },
      },
      boxShadow: {
        card: "0 4px 24px rgba(0, 0, 0, 0.3)",
        glow: "0 0 40px rgba(99, 102, 241, 0.25)",
      },
    },
  },
  plugins: [],
};
