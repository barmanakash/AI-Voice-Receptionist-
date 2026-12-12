import type { ReactNode } from "react";
import Box from "@mui/material/Box";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        p: 2,
        bgcolor: "background.default",
      }}
    >
      <Box sx={{ width: "100%", maxWidth: 440 }}>
        <Typography variant="h5" fontWeight={700} textAlign="center" mb={0.5}>
          AI Voice Receptionist
        </Typography>
        <Typography variant="body2" color="text.secondary" textAlign="center" mb={3}>
          An AI assistant that answers your business calls
        </Typography>
        <Paper variant="outlined" sx={{ p: { xs: 2.5, sm: 4 } }}>
          {children}
        </Paper>
      </Box>
    </Box>
  );
}
