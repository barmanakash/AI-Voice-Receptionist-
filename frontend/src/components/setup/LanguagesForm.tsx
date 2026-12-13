"use client";

import { useState } from "react";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import FormLabel from "@mui/material/FormLabel";
import Radio from "@mui/material/Radio";
import RadioGroup from "@mui/material/RadioGroup";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useBusinessSave } from "@/lib/hooks";
import type { Business, Language } from "@/lib/types";

const OPTIONS: { value: Language; label: string }[] = [
  { value: "en", label: "English" },
  { value: "hi", label: "Hindi (हिन्दी)" },
];

type Props = { business: Business; onSaved?: () => void; submitLabel?: string };

export default function LanguagesForm({ business, onSaved, submitLabel = "Save and continue" }: Props) {
  const [languages, setLanguages] = useState<Language[]>(business.languages.length ? business.languages : ["en"]);
  const [primary, setPrimary] = useState<Language>(business.primary_language);
  const save = useBusinessSave<{ languages: Language[]; primary_language: Language }>(
    "/business/languages",
    onSaved,
  );

  const toggle = (value: Language, on: boolean) => {
    const next = on ? [...new Set([...languages, value])] : languages.filter((l) => l !== value);
    setLanguages(next);
    if (!next.includes(primary) && next.length) setPrimary(next[0]);
  };

  return (
    <Stack spacing={2.5}>
      <Typography variant="body2" color="text.secondary">
        Choose the languages your callers speak. With both enabled, the receptionist can answer in either.
      </Typography>

      <Stack>
        <FormLabel>Languages</FormLabel>
        {OPTIONS.map((o) => (
          <FormControlLabel
            key={o.value}
            label={o.label}
            control={
              <Checkbox checked={languages.includes(o.value)} onChange={(e) => toggle(o.value, e.target.checked)} />
            }
          />
        ))}
      </Stack>

      {languages.length > 1 && (
        <Stack>
          <FormLabel>Main language</FormLabel>
          <RadioGroup value={primary} onChange={(e) => setPrimary(e.target.value as Language)}>
            {OPTIONS.filter((o) => languages.includes(o.value)).map((o) => (
              <FormControlLabel key={o.value} value={o.value} control={<Radio />} label={o.label} />
            ))}
          </RadioGroup>
        </Stack>
      )}

      {languages.length === 0 && <Alert severity="error">Choose at least one language.</Alert>}
      <Button
        variant="contained"
        disabled={save.isPending || languages.length === 0}
        onClick={() => save.mutate({ languages, primary_language: primary })}
        sx={{ alignSelf: "flex-start" }}
      >
        {save.isPending ? "Saving..." : submitLabel}
      </Button>
    </Stack>
  );
}
