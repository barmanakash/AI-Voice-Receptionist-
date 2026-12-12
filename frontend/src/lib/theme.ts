"use client";

import { createTheme } from "@mui/material/styles";

/** Light and dark themes via CSS variables; the user's choice is remembered by MUI. */
export const theme = createTheme({
  cssVariables: { colorSchemeSelector: "class" },
  colorSchemes: {
    light: {
      palette: { primary: { main: "#4f46e5" }, background: { default: "#f6f7fb" } },
    },
    dark: {
      palette: { primary: { main: "#818cf8" }, background: { default: "#0f1117", paper: "#171a23" } },
    },
  },
  shape: { borderRadius: 10 },
  typography: {
    fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
    button: { textTransform: "none", fontWeight: 600 },
  },
});
