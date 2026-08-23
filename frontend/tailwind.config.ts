import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          "050": "#EEF4FA",
          100: "#DAE5F1",
          200: "#B7C9E1",
          300: "#8CA7C9",
          400: "#5E7FA8",
          500: "#3B5F8B",
          600: "#234971",
          700: "#17365A",
          800: "#142B4C",
          900: "#122548",
        },
        gold: {
          100: "#F5EBD4",
          300: "#E3CEA0",
          500: "#C9A968",
          600: "#B8964E",
          700: "#97793A",
          900: "#6E5524",
        },
        // Signature Cyan — new secondary accent from the civic-skyline pattern
        // library, reserved for its motifs (Colonnade, StepRuler, AxisSeam).
        // Gold remains the institutional accent everywhere else.
        cyan: {
          100: "#DBF6FB",
          300: "#7FE3F7",
          500: "#2FC6EA",
          600: "#0E93B4",
          700: "#0B6B85",
          900: "#062F3A",
        },
        paper: {
          DEFAULT: "#F6F4EE",
          warm: "#EFEBDF",
        },
        ink: "#1A1F2C",
        grey: {
          "050": "#F8F9FB",
          100: "#F1F3F7",
          200: "#E5E8EE",
          300: "#D2D7E0",
          400: "#B0B8C8",
          500: "#8A93A7",
          600: "#6A7388",
          700: "#475063",
          800: "#2E3441",
          900: "#1A1F2C",
        },
        success: "#2E7D5B",
        warning: "#B57B1A",
        danger:  "#B23A3A",
      },
      fontFamily: {
        sans:   ["Manrope", "Tajawal", "system-ui", "sans-serif"],
        arabic: ["Tajawal", "Manrope", "system-ui", "sans-serif"],
        serif:  ["'Cormorant Garamond'", "Georgia", "serif"],
        mono:   ["'JetBrains Mono'", "ui-monospace", "Menlo", "monospace"],
      },
      boxShadow: {
        "1": "0 1px 2px rgba(18,37,72,0.06), 0 1px 1px rgba(18,37,72,0.04)",
        "2": "0 4px 12px rgba(18,37,72,0.08), 0 1px 2px rgba(18,37,72,0.05)",
        "3": "0 12px 32px rgba(18,37,72,0.12), 0 2px 6px rgba(18,37,72,0.06)",
        "4": "0 24px 60px rgba(18,37,72,0.18), 0 4px 12px rgba(18,37,72,0.08)",
        "on-navy": "0 8px 32px rgba(0,0,0,0.35), inset 0 1px 0 rgba(255,255,255,0.08)",
      },
      borderRadius: {
        xs: "4px",
      },
      transitionTimingFunction: {
        "out-soft":   "cubic-bezier(0.22, 0.61, 0.36, 1)",
        "emphasized": "cubic-bezier(0.2, 0, 0, 1)",
      },
      backgroundImage: {
        "dgi-hero":
          "radial-gradient(60% 50% at 70% 40%, #234971 0%, #17365A 60%, #142B4C 100%)",
      },
    },
  },
  plugins: [],
};

export default config;
