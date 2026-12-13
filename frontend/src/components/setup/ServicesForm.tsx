"use client";

import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useBusinessSave } from "@/lib/hooks";
import { servicesToPayload, validateService, type ServiceDraft } from "@/lib/setupValidation";
import type { Business } from "@/lib/types";

type Props = { business: Business; onSaved?: () => void; submitLabel?: string };

const MAX_SERVICES = 100;

export default function ServicesForm({ business, onSaved, submitLabel = "Save and continue" }: Props) {
  const [rows, setRows] = useState<ServiceDraft[]>(() =>
    business.services.length
      ? business.services.map((s) => ({
          id: s.id,
          name: s.name,
          description: s.description,
          duration: String(s.duration_minutes),
          price: s.price === null ? "" : String(s.price),
        }))
      : [{ name: "", description: "", duration: "30", price: "" }],
  );
  const [showErrors, setShowErrors] = useState(false);
  const save = useBusinessSave<{ services: ReturnType<typeof servicesToPayload> }>(
    "/business/services",
    onSaved,
  );

  const update = (index: number, patch: Partial<ServiceDraft>) =>
    setRows((current) => current.map((r, i) => (i === index ? { ...r, ...patch } : r)));

  const errors = rows.map(validateService);
  const hasErrors = errors.some(Boolean);

  const submit = () => {
    setShowErrors(true);
    if (rows.length === 0 || hasErrors) return;
    save.mutate({ services: servicesToPayload(rows) });
  };

  return (
    <Stack spacing={2}>
      <Typography variant="body2" color="text.secondary">
        List what customers can book or ask about. The receptionist only quotes the prices and durations
        you enter here. Prices are in rupees; leave the price empty if you do not want to share one.
      </Typography>

      {rows.map((row, index) => (
        <Paper key={row.id ?? `new-${index}`} variant="outlined" sx={{ p: 2 }}>
          <Stack spacing={1.5}>
            <Stack direction="row" spacing={1} alignItems="flex-start">
              <TextField
                label="Service name"
                size="small"
                fullWidth
                value={row.name}
                onChange={(e) => update(index, { name: e.target.value })}
                error={showErrors && Boolean(errors[index])}
                helperText={showErrors ? (errors[index] ?? undefined) : undefined}
              />
              <IconButton
                aria-label="Remove service"
                onClick={() => setRows((current) => current.filter((_, i) => i !== index))}
              >
                <Trash2 size={16} />
              </IconButton>
            </Stack>
            <TextField
              label="Description (optional)"
              size="small"
              fullWidth
              value={row.description}
              onChange={(e) => update(index, { description: e.target.value })}
            />
            <Stack direction="row" spacing={1.5}>
              <TextField
                label="Duration (minutes)"
                size="small"
                type="number"
                value={row.duration}
                onChange={(e) => update(index, { duration: e.target.value })}
              />
              <TextField
                label="Price in ₹ (optional)"
                size="small"
                type="number"
                value={row.price}
                onChange={(e) => update(index, { price: e.target.value })}
              />
            </Stack>
          </Stack>
        </Paper>
      ))}

      {rows.length < MAX_SERVICES && (
        <Button
          startIcon={<Plus size={16} />}
          onClick={() => setRows((current) => [...current, { name: "", description: "", duration: "30", price: "" }])}
          sx={{ alignSelf: "flex-start" }}
        >
          Add a service
        </Button>
      )}

      {showErrors && rows.length === 0 && <Alert severity="error">Add at least one service.</Alert>}
      <Button variant="contained" onClick={submit} disabled={save.isPending} sx={{ alignSelf: "flex-start" }}>
        {save.isPending ? "Saving..." : submitLabel}
      </Button>
    </Stack>
  );
}
