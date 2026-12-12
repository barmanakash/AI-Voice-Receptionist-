"use client";

import { notFound, useParams } from "next/navigation";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { NAV_ITEMS } from "@/lib/nav";

/** Placeholder for screens that are not built yet. Honest about it instead of showing fake data. */
export default function SectionPlaceholder() {
  const { section } = useParams<{ section: string }>();
  const item = NAV_ITEMS.find((n) => n.key === section && n.key !== "");
  if (!item) notFound();

  return (
    <Paper variant="outlined" sx={{ p: 4, maxWidth: 640 }}>
      <Typography variant="h6" fontWeight={700} gutterBottom>
        {item.label}
      </Typography>
      <Typography variant="body2" color="text.secondary">
        This screen has not been built yet. It will show your real data once it is.
      </Typography>
    </Paper>
  );
}
