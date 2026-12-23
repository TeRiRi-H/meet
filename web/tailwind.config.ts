import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#FAF8F5",
        surface: "#FFFFFF",
        ink: "#1F2421",
        muted: "#646C68",
        accent: {
          DEFAULT: "#D95D39",
          hover: "#C14B29",
          soft: "#FDF1EC",
        },
        line: "#E8E2D9",
      },
      boxShadow: {
        card: "0 2px 12px rgba(31, 36, 33, 0.05)",
      },
    },
  },
  plugins: [],
};

export default config;
