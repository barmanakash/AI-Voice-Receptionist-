"use client";

import { Plus, X } from "lucide-react";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import type { Interval } from "@/lib/types";

type Props = {
  intervals: Interval[];
  onChange: (next: Interval[]) => void;
  max: number;
  addLabel?: string;
  defaultNew?: Interval;
};

/** Edit a list of "from - to" time ranges (24-hour times). */
export default function IntervalEditor({
  intervals,
  onChange,
  max,
  addLabel = "Add time range",
  defaultNew = { start: "09:00", end: "17:00" },
}: Props) {
  const update = (index: number, patch: Partial<Interval>) =>
    onChange(intervals.map((item, i) => (i === index ? { ...item, ...patch } : item)));

  return (
    <Stack spacing={1}>
      {intervals.map((item, index) => (
        <Stack key={index} direction="row" spacing={1} alignItems="center">
          <TextField
            type="time"
            size="small"
            label="From"
            value={item.start}
            onChange={(e) => update(index, { start: e.target.value })}
            slotProps={{ inputLabel: { shrink: true } }}
          />
          <TextField
            type="time"
            size="small"
            label="To"
            value={item.end}
            onChange={(e) => update(index, { end: e.target.value })}
            slotProps={{ inputLabel: { shrink: true } }}
          />
          <IconButton
            aria-label="Remove time range"
            size="small"
            onClick={() => onChange(intervals.filter((_, i) => i !== index))}
          >
            <X size={16} />
          </IconButton>
        </Stack>
      ))}
      {intervals.length < max && (
        <Button
          size="small"
          startIcon={<Plus size={14} />}
          onClick={() => onChange([...intervals, { ...defaultNew }])}
          sx={{ alignSelf: "flex-start" }}
        >
          {addLabel}
        </Button>
      )}
    </Stack>
  );
}
