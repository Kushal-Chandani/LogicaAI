import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#121417",
        paper: "#f7f5ef",
        line: "#d8d2c3",
        pine: "#24473f",
        signal: "#b84032",
      },
    },
  },
  plugins: [],
};

export default config;
