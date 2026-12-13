"use client";

import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import FaqEditor, { validateFaqs } from "@/components/receptionist/FaqEditor";
import FormTextField from "@/components/FormTextField";
import { useToast } from "@/components/ToastProvider";
import { api } from "@/lib/api";
import { receptionistSchema, type ReceptionistValues } from "@/lib/profileSchema";
import { toE164 } from "@/lib/setupValidation";
import type { Business, Faq, Preset, Receptionist } from "@/lib/types";

type Props = {
  receptionist: Receptionist;
  business: Business;
  presets: Preset[];
  suggestedTopics: string[];
};

const LANGUAGE_LABELS = { auto: "Detect the caller's language", en: "English", hi: "Hindi" } as const;

export default function ReceptionistForm({ receptionist, business, presets, suggestedTopics }: Props) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [faqs, setFaqs] = useState<Faq[]>(receptionist.faqs.map((f) => ({ ...f })));
  const [faqProblem, setFaqProblem] = useState<string | null>(null);

  const {
    register,
    control,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm<ReceptionistValues>({
    resolver: zodResolver(receptionistSchema),
    defaultValues: {
      name: receptionist.name,
      language: receptionist.language,
      personality: receptionist.personality,
      speaking_style: receptionist.speaking_style,
      welcome_message: receptionist.welcome_message,
      escalation_instructions: receptionist.escalation_instructions,
      fallback_response: receptionist.fallback_response,
      max_minutes: String(Math.max(1, Math.round(receptionist.max_call_duration_seconds / 60))),
      transfer_phone: receptionist.transfer_phone ?? "",
    },
  });

  const save = useMutation({
    mutationFn: (body: unknown) => api<Receptionist>("/receptionist", { method: "PUT", json: body }),
    onSuccess: (data) => {
      queryClient.setQueryData(["receptionist"], data);
      queryClient.invalidateQueries({ queryKey: ["greeting"] });
      toast.success("Receptionist saved");
    },
    onError: (error: Error) => toast.error(error.message),
  });

  const onSubmit = (v: ReceptionistValues) => {
    const problem = validateFaqs(faqs);
    setFaqProblem(problem);
    if (problem) return;
    save.mutate({
      name: v.name,
      language: v.language,
      personality: v.personality,
      speaking_style: v.speaking_style,
      welcome_message: v.welcome_message,
      faqs: faqs.map((f) => ({ ...(f.id ? { id: f.id } : {}), question: f.question.trim(), answer: f.answer.trim() })),
      escalation_instructions: v.escalation_instructions,
      fallback_response: v.fallback_response,
      max_call_duration_seconds: Number(v.max_minutes) * 60,
      transfer_phone: v.transfer_phone ? toE164(v.transfer_phone) : null,
    });
  };

  const selectedPreset = presets.find((p) => p.key === watch("personality"));

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate>
      <Stack spacing={2.5}>
        <FormTextField label="Receptionist name" registration={register("name")} error={errors.name} />

        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          <Controller
            name="language"
            control={control}
            render={({ field }) => (
              <TextField {...field} select fullWidth label="Language">
                <MenuItem value="auto">{LANGUAGE_LABELS.auto}</MenuItem>
                <MenuItem value="en" disabled={!business.languages.includes("en")}>
                  {LANGUAGE_LABELS.en}
                </MenuItem>
                <MenuItem value="hi" disabled={!business.languages.includes("hi")}>
                  {LANGUAGE_LABELS.hi}
                </MenuItem>
              </TextField>
            )}
          />
          <Controller
            name="personality"
            control={control}
            render={({ field }) => (
              <TextField {...field} select fullWidth label="Personality" helperText={selectedPreset?.description}>
                {presets.map((p) => (
                  <MenuItem key={p.key} value={p.key} sx={{ textTransform: "capitalize" }}>
                    {p.key}
                  </MenuItem>
                ))}
              </TextField>
            )}
          />
        </Stack>

        <FormTextField
          label="Speaking style (optional)"
          placeholder="For example: short sentences, never use slang"
          registration={register("speaking_style")}
          error={errors.speaking_style}
        />
        <FormTextField
          label="Welcome message (optional)"
          multiline
          minRows={2}
          placeholder="Hello, thank you for calling {business}. I'm {name}."
          registration={register("welcome_message")}
          error={errors.welcome_message}
        />
        <Typography variant="caption" color="text.secondary" sx={{ mt: -1.5 }}>
          Use {"{business}"} and {"{name}"} to insert names. A short notice that the caller is speaking to an AI is
          always added automatically.
        </Typography>

        <Typography variant="subtitle2">Frequently asked questions</Typography>
        <FaqEditor faqs={faqs} onChange={setFaqs} suggestedTopics={suggestedTopics} />
        {faqProblem && <Alert severity="error">{faqProblem}</Alert>}

        <FormTextField
          label="When should it hand over to a person?"
          multiline
          minRows={3}
          registration={register("escalation_instructions")}
          error={errors.escalation_instructions}
        />
        <FormTextField
          label="What should it say when it does not know?"
          multiline
          minRows={2}
          registration={register("fallback_response")}
          error={errors.fallback_response}
        />

        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          <FormTextField
            label="Longest call (minutes)"
            type="number"
            registration={register("max_minutes")}
            error={errors.max_minutes}
          />
          <FormTextField
            label="Transfer calls to (optional)"
            placeholder="9876543210 or +919876543210"
            registration={register("transfer_phone")}
            error={errors.transfer_phone}
          />
        </Stack>

        <Button type="submit" variant="contained" disabled={save.isPending} sx={{ alignSelf: "flex-start" }}>
          {save.isPending ? "Saving..." : "Save receptionist"}
        </Button>
      </Stack>
    </form>
  );
}
