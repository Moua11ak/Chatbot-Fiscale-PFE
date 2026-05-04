import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        /* Jibaya institutional blue */
        jibaya: {
          50:  "#EEF4FD",
          100: "#D5E5F9",
          200: "#AECBF3",
          300: "#7AAAE8",
          400: "#4A87DA",
          500: "#1A66CC",
          600: "#1554AB",
          700: "#103F82",
          800: "#0B2B5A",
          900: "#071A38",
        },
        /* Keep navy for internal/admin use */
        navy: {
          50:  "#eef2f9",
          100: "#d5e0f0",
          200: "#adc1e1",
          300: "#7a9bcc",
          400: "#4e77b5",
          500: "#2f5a9e",
          600: "#1B3A6B",
          700: "#162f56",
          800: "#102242",
          900: "#0a1629",
        },
        gold: {
          50:  "#fdf8ec",
          100: "#f9edcc",
          200: "#f2d88a",
          300: "#ebbe48",
          400: "#C8960C",
          500: "#a87a08",
          600: "#7f5c06",
          700: "#5c4104",
          800: "#3d2b03",
          900: "#1f1601",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
