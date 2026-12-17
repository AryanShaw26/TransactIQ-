/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        blue: {
          50: "var(--blue-50)",
          100: "var(--blue-100)",
          200: "var(--blue-200)",
          300: "var(--blue-300)",
          400: "var(--blue-400)",
          500: "var(--blue-500)",
          600: "var(--blue-600)",
          700: "var(--blue-700)",
          800: "var(--blue-800)",
        },
        navy: { 900: "var(--navy-900)" },
        sky: { 500: "var(--sky-500)", 600: "var(--sky-600)" },
        cyan: { 400: "var(--cyan-400)" },
        surface: "var(--surface)",
        canvas: "var(--canvas)",
        ink: "var(--ink)",
        "text-secondary": "var(--text-secondary)",
        "text-muted": "var(--text-muted)",
        border: "var(--border)",
        "border-input": "var(--border-input)",
        "disabled-bg": "var(--disabled-bg)",
        "disabled-fg": "var(--disabled-fg)",
        primary: {
          DEFAULT: "var(--primary)",
          hover: "var(--primary-hover)",
          pressed: "var(--primary-pressed)",
          foreground: "var(--primary-foreground)",
        },
        background: "var(--background)",
        foreground: "var(--foreground)",
        card: "var(--card)",
        muted: {
          DEFAULT: "var(--muted)",
          foreground: "var(--muted-foreground)",
        },
        accent: {
          DEFAULT: "var(--accent)",
          foreground: "var(--accent-foreground)",
        },
        approve: {
          fg: "var(--approve-fg)",
          bg: "var(--approve-bg)",
          solid: "var(--approve-solid)",
        },
        review: {
          fg: "var(--review-fg)",
          bg: "var(--review-bg)",
          solid: "var(--review-solid)",
        },
        block: {
          fg: "var(--block-fg)",
          bg: "var(--block-bg)",
          solid: "var(--block-solid)",
        },
        info: {
          fg: "var(--info-fg)",
          bg: "var(--info-bg)",
        },
        ring: "var(--ring)",
        input: "var(--input)",
        destructive: "var(--destructive)",
      },
      borderRadius: {
        sm: "var(--radius-sm)",
        DEFAULT: "var(--radius)",
        md: "var(--radius)",
        lg: "var(--radius-lg)",
      },
      fontFamily: {
        sans: ["var(--font-sans)"],
        mono: ["var(--font-mono)"],
      },
      boxShadow: {
        popover: "var(--shadow-popover)",
        drawer: "var(--shadow-drawer)",
      },
    },
  },
  plugins: [],
};
