"use client";

import { useState } from "react";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import Typography from "@mui/material/Typography";
import IntervalEditor from "@/components/setup/IntervalEditor";
import { useBusinessSave } from "@/lib/hooks";
import { DAY_NAMES, normalizeWeek, validateHours } from "@/lib/setupValidation";
import type { Business, DayHours } from "@/lib/types";

type Props = { business: Business; onSaved?: () => void; submitLabel?: string };

export default function HoursForm({ business, onSaved, submitLabel = "Save and continue" }: Props) {
  const [week, setWeek] = useState<DayHours[]>(() => normalizeWeek(business.operating_hours));
  const [problem, setProblem] = useState<string | null>(null);
  const save = useBusinessSave<{ days: DayHours[] }>("/business/hours", onSaved);

  const setDay = (day: number, patch: Partial<DayHours>) =>
    setWeek((current) => current.map((d) => (d.day === day ? { ...d, ...patch } : d)));

  const toggleDay = (day: number, open: boolean) =>
    setDay(day, {
      is_open: open,
      intervals: open && week[day].intervals.length === 0 ? [{ start: "09:00", end: "18:00" }] : week[day].intervals,
    });

  const copyMondayToAll = () =>
    setWeek((current) =>
      current.map((d) => ({
        ...d,
        is_open: current[0].is_open,
        intervals: current[0].intervals.map((i) => ({ ...i })),
      })),
    );

  const submit = () => {
    const error = validateHours(week);
    setProblem(error);
    if (!error) save.mutate({ days: week });
  };

  return (
    <Stack spacing={2}>
      <Box>
        <Button size="small" variant="outlined" onClick={copyMondayToAll}>
          Copy Monday to every day
        </Button>
      </Box>

      {week.map((d) => (
        <Box
          key={d.day}
          sx={{
            display: "flex",
            flexDirection: { xs: "column", sm: "row" },
            gap: 1.5,
            alignItems: { sm: "flex-start" },
            py: 1,
            borderBottom: 1,
            borderColor: "divider",
          }}
        >
          <Box sx={{ width: { sm: 180 }, display: "flex", alignItems: "center", gap: 1 }}>
            <Switch
              checked={d.is_open}
              onChange={(e) => toggleDay(d.day, e.target.checked)}
              slotProps={{ input: { "aria-label": `${DAY_NAMES[d.day]} open` } }}
            />
            <Typography variant="body2" fontWeight={600}>
              {DAY_NAMES[d.day]}
            </Typography>
          </Box>
          <Box sx={{ flexGrow: 1 }}>
            {d.is_open ? (
              <IntervalEditor
                intervals={d.intervals}
                onChange={(intervals) => setDay(d.day, { intervals })}
                max={4}
                addLabel="Add another time range"
              />
            ) : (
              <Typography variant="body2" color="text.secondary" sx={{ pt: 1 }}>
                Closed
              </Typography>
            )}
          </Box>
        </Box>
      ))}

      {problem && <Alert severity="error">{problem}</Alert>}
      <Button variant="contained" onClick={submit} disabled={save.isPending} sx={{ alignSelf: "flex-start" }}>
        {save.isPending ? "Saving..." : submitLabel}
      </Button>
    </Stack>
  );
}
