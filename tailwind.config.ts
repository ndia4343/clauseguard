import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Architectural Light-Mode Color System (Warm Luxury Construction & Real Estate)
        alabaster: "#F7F5F2",
        charcoal: {
          DEFAULT: "#1E2022",
          50: "#F6F6F7",
          100: "#E7E8E9",
          200: "#C6C8CA",
          300: "#9DA1A5",
          400: "#6E7277",
          500: "#494C50",
          600: "#36393C",
          700: "#2B2D30",
          800: "#222426",
          900: "#1E2022",
        },
        stone: {
          border: "#E4DFD8",
          taupe: "#64615C",
          light: "#F0ECE6",
          muted: "#8C8881",
        },
        gold: {
          DEFAULT: "#C69320", // Brushed Metallic Gold (on light surfaces)
          brass: "#DFB13B",   // Luminous Brass Gold (on dark #1E2022 surfaces)
          tint: "#FCF6E3",    // Warm Champagne Gold background fill
          border: "#E5C87A",  // Clean gold border
          hover: "#B08018",
          dark: "#8C6510",
          100: "#FCF6E3",
          200: "#F6ECBF",
          300: "#E5C87A",
          400: "#DFB13B",
          500: "#C69320",
          600: "#B08018",
          800: "#8C6510",
        },
        // Semantic Audit Tokens
        crimson: {
          DEFAULT: "#C83E3B",
          tint: "#FDF2F2",
          border: "#F7D4D3",
          dark: "#992523",
        },
        amber: {
          DEFAULT: "#D9822B",
          tint: "#FEF7EC",
          border: "#FCE7CC",
          dark: "#A35C15",
        },
        sage: {
          DEFAULT: "#2E7D5B",
          tint: "#F1F8F5",
          border: "#D0E9DE",
          dark: "#1E583F",
        },
      },
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          '"Segoe UI"',
          "Roboto",
          "Helvetica",
          "Arial",
          "sans-serif",
        ],
        mono: [
          '"SF Mono"',
          "Menlo",
          "Monaco",
          "Consolas",
          '"Liberation Mono"',
          '"Courier New"',
          "monospace",
        ],
      },
      boxShadow: {
        card: "0 1px 3px rgba(30, 32, 34, 0.04), 0 1px 2px rgba(30, 32, 34, 0.02)",
        drawer: "-4px 0 24px rgba(30, 32, 34, 0.08)",
        modal: "0 10px 30px -5px rgba(30, 32, 34, 0.12), 0 4px 6px -2px rgba(30, 32, 34, 0.04)",
      },
    },
  },
  plugins: [],
};
export default config;
