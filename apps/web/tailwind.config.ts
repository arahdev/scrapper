import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        border: "hsl(112 14% 84%)",
        input: "hsl(112 14% 84%)",
        ring: "hsl(152 57% 27%)",
        background: "hsl(90 18% 95%)",
        foreground: "hsl(135 15% 11%)",
        primary: {
          DEFAULT: "hsl(152 57% 27%)",
          foreground: "hsl(120 22% 95%)",
        },
        secondary: {
          DEFAULT: "hsl(145 33% 89%)",
          foreground: "hsl(152 57% 18%)",
        },
        muted: {
          DEFAULT: "hsl(96 17% 90%)",
          foreground: "hsl(130 9% 41%)",
        },
        accent: {
          DEFAULT: "hsl(145 33% 89%)",
          foreground: "hsl(152 57% 18%)",
        },
        card: {
          DEFAULT: "hsl(60 33% 99%)",
          foreground: "hsl(135 15% 11%)",
        },
      },
      borderRadius: {
        lg: "1rem",
        md: "0.875rem",
        sm: "0.75rem",
      },
      boxShadow: {
        soft: "0 18px 42px rgba(25, 44, 32, 0.07)",
      },
    },
  },
  plugins: [],
};

export default config;
