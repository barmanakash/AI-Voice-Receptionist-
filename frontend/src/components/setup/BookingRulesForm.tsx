"use client";

import { useState } from "react";
import { Plus, X } from "lucide-react";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import IntervalEditor from "@/components/setup/IntervalEditor";
import { useBusinessSave } from "@/lib/hooks";
import {
  validateBookingNumbers,
  validateHolidays,
  validateIntervals,
  type BookingNumbers,
} from "@/lib/setupValidation";
import type { BookingRules, Business, Interval } from "@/lib/types";

type Props = { business: Business; onSaved?: () => void; submitLabel?: string };

export default function BookingRulesForm({ business, onSaved, submitLabel = "Save and continue" }: Props) {
  const rules = business.booking_rules;
  const [numbers, setNumbers] = useState<BookingNumbers>({
    advance_notice_hours: String(rules.advance_notice_hours),
    max_advance_days: String(rules.max_advance_days),
    buffer_minutes: String(rules.buffer_minutes),
    max_bookings_per_slot: String(rules.max_bookings_per_slot),
  });
  const [breaks, setBreaks] = useState<Interval[]>(rules.breaks.map((b) => ({ ...b })));
  const [holidays, setHolidays] = useState<string[]>([...rules.holidays]);
  const [needPhone, setNeedPhone] = useState(rules.require_customer_phone);
  const [needEmail, setNeedEmail] = useState(rules.require_customer_email);
  const [problem, setProblem] = useState<string | null>(null);
  const save = useBusinessSave<BookingRules>("/business/booking-rules", onSaved);

  const setNumber = (key: keyof BookingNumbers, value: string) =>
    setNumbers((current) => ({ ...current, [key]: value }));

  const submit = () => {
    const error =
      validateBookingNumbers(numbers) ?? validateIntervals(breaks, "Break") ?? validateHolidays(holidays);
    setProblem(error);
    if (error) return;
    save.mutate({
      advance_notice_hours: Number(numbers.advance_notice_hours),
      max_advance_days: Number(numbers.max_advance_days),
      buffer_minutes: Number(numbers.buffer_minutes),
      max_bookings_per_slot: Number(numbers.max_bookings_per_slot),
      breaks,
      holidays: [...holidays].sort(),
      require_customer_phone: needPhone,
      require_customer_email: needEmail,
    });
  };

  return (
    <Stack spacing={2.5}>
      <Typography variant="body2" color="text.secondary">
        These rules decide which appointment times the receptionist can offer.
      </Typography>

      <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
        <TextField
          label="Minimum notice (hours)"
          type="number"
          fullWidth
          value={numbers.advance_notice_hours}
          onChange={(e) => setNumber("advance_notice_hours", e.target.value)}
        />
        <TextField
          label="Book up to (days ahead)"
          type="number"
          fullWidth
          value={numbers.max_advance_days}
          onChange={(e) => setNumber("max_advance_days", e.target.value)}
        />
      </Stack>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
        <TextField
          label="Buffer between appointments (minutes)"
          type="number"
          fullWidth
          value={numbers.buffer_minutes}
          onChange={(e) => setNumber("buffer_minutes", e.target.value)}
        />
        <TextField
          label="Bookings per time slot"
          type="number"
          fullWidth
          value={numbers.max_bookings_per_slot}
          onChange={(e) => setNumber("max_bookings_per_slot", e.target.value)}
        />
      </Stack>

      <Stack spacing={1}>
        <Typography variant="subtitle2">Daily breaks (for example lunch)</Typography>
        <IntervalEditor
          intervals={breaks}
          onChange={setBreaks}
          max={5}
          addLabel="Add a break"
          defaultNew={{ start: "13:00", end: "14:00" }}
        />
      </Stack>

      <Stack spacing={1}>
        <Typography variant="subtitle2">Holidays (no bookings on these dates)</Typography>
        {holidays.map((date, index) => (
          <Stack key={index} direction="row" spacing={1} alignItems="center">
            <TextField
              type="date"
              size="small"
              value={date}
              onChange={(e) => setHolidays((cur) => cur.map((d, i) => (i === index ? e.target.value : d)))}
            />
            <IconButton aria-label="Remove holiday" size="small" onClick={() => setHolidays((c) => c.filter((_, i) => i !== index))}>
              <X size={16} />
            </IconButton>
          </Stack>
        ))}
        {holidays.length < 100 && (
          <Button size="small" startIcon={<Plus size={14} />} onClick={() => setHolidays((c) => [...c, ""])} sx={{ alignSelf: "flex-start" }}>
            Add a holiday
          </Button>
        )}
      </Stack>

      <Stack>
        <Typography variant="subtitle2">Details to collect when booking</Typography>
        <FormControlLabel
          label="Customer phone number"
          control={<Switch checked={needPhone} onChange={(e) => setNeedPhone(e.target.checked)} />}
        />
        <FormControlLabel
          label="Customer email address"
          control={<Switch checked={needEmail} onChange={(e) => setNeedEmail(e.target.checked)} />}
        />
      </Stack>

      {problem && <Alert severity="error">{problem}</Alert>}
      <Button variant="contained" onClick={submit} disabled={save.isPending} sx={{ alignSelf: "flex-start" }}>
        {save.isPending ? "Saving..." : submitLabel}
      </Button>
    </Stack>
  );
}
