import type { Config } from "tailwindcss";

// Use Tailwind 3 default mobile-first screens and spacing. Keep legacy breakpoints local.
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "var(--background)", surface: "var(--surface)", foreground: "var(--foreground)",
        muted: "var(--foreground-muted)", primary: "var(--primary)", brand: "var(--brand)",
        success: "var(--success)", warning: "var(--warning)", error: "var(--error)", info: "var(--info)",
      },
      fontFamily: { sans: ["var(--font-sans)"] },
      borderRadius: { control: "var(--radius-md)", panel: "var(--radius-lg)" },
      boxShadow: { panel: "var(--elevation-1)", popover: "var(--elevation-2)" },
    },
  },
} satisfies Config;
