/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        veritas: {
          950: "#040711",
          900: "#0a1020",
          800: "#111b33",
          700: "#1c2b4f",
          500: "#3b82f6",
          400: "#60a5fa",
        },
      },
      keyframes: {
        fadeSlideUp: {
          "0%": { opacity: "0", transform: "translateY(12px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        fadeIn: {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        flowDash: {
          "0%": { strokeDashoffset: "24" },
          "100%": { strokeDashoffset: "0" },
        },
      },
      animation: {
        fadeSlideUp: "fadeSlideUp 0.3s cubic-bezier(0.16, 1, 0.3, 1) forwards",
        fadeIn: "fadeIn 0.2s ease-out forwards",
        flowDash: "flowDash 1.2s linear infinite",
      },
    },
  },
  plugins: [],
};
