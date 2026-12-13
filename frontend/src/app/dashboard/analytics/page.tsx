"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Box from "@mui/material/Box";
import LinearProgress from "@mui/material/LinearProgress";
import MenuItem from "@mui/material/MenuItem";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import PageHeader from "@/components/PageHeader";
import { ErrorAlert, NoAccess, RowsSkeleton } from "@/components/states";
import { ApiError, api } from "@/lib/api";
import { formatDuration } from "@/lib/format";
import type { Analytics } from "@/lib/types";

export default function AnalyticsPage() {
  const [days, setDays] = useState(30);
  const stats = useQuery({
    queryKey: ["analytics", days],
    queryFn: () => api<Analytics>(`/analytics/overview?days=${days}`),
  });

  if (stats.error instanceof ApiError && stats.error.status === 403) return <NoAccess what="Analytics" />;
  const data = stats.data;
  const max = Math.max(1, ...Object.values(data?.calls_by_day ?? {}));

  return (
    <Stack spacing={2} sx={{ maxWidth: 860 }}>
      <PageHeader title="Analytics" subtitle="Figures include test calls until real telephony is connected"
        action={
          <TextField select size="small" label="Period" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {[7, 30, 90].map((d) => <MenuItem key={d} value={d}>{d} days</MenuItem>)}
          </TextField>
        } />
      {stats.isPending && <RowsSkeleton />}
      {stats.isError && <ErrorAlert error={stats.error} onRetry={() => stats.refetch()} />}
      {data && (
        <>
          <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))" }}>
            {[
              ["Total calls", data.total_calls],
              ["Average duration", formatDuration(data.average_duration_seconds)],
              ["Appointments booked", data.appointments_booked],
              ["Leads", data.leads_generated],
              ["Needed a person", data.escalated_calls],
              ["Minutes used", data.usage_minutes],
            ].map(([label, value]) => (
              <Paper key={label} variant="outlined" sx={{ p: 2 }}>
                <Typography variant="body2" color="text.secondary">{label}</Typography>
                <Typography variant="h5" fontWeight={700}>{value}</Typography>
              </Paper>
            ))}
          </Box>
          <Paper variant="outlined" sx={{ p: 2 }}>
            <Typography variant="subtitle2" mb={1}>Calls per day</Typography>
            {Object.entries(data.calls_by_day).map(([day, count]) => (
              <Box key={day} sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                <Typography variant="caption" sx={{ width: 90 }}>{day}</Typography>
                <LinearProgress variant="determinate" value={(count / max) * 100} sx={{ flexGrow: 1, height: 8 }} />
                <Typography variant="caption" sx={{ width: 32 }}>{count}</Typography>
              </Box>
            ))}
          </Paper>
        </>
      )}
    </Stack>
  );
}
