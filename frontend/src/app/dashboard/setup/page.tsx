"use client";

import Link from "next/link";
import { useState, type ComponentType } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Paper from "@mui/material/Paper";
import Skeleton from "@mui/material/Skeleton";
import Stack from "@mui/material/Stack";
import Step from "@mui/material/Step";
import StepButton from "@mui/material/StepButton";
import Stepper from "@mui/material/Stepper";
import Typography from "@mui/material/Typography";
import { useTheme } from "@mui/material/styles";
import useMediaQuery from "@mui/material/useMediaQuery";
import { useToast } from "@/components/ToastProvider";
import BookingRulesForm from "@/components/setup/BookingRulesForm";
import HoursForm from "@/components/setup/HoursForm";
import LanguagesForm from "@/components/setup/LanguagesForm";
import ProfileForm from "@/components/setup/ProfileForm";
import ServicesForm from "@/components/setup/ServicesForm";
import { api } from "@/lib/api";
import { useBusiness, useCan, useOnboarding } from "@/lib/hooks";
import type { Business, Onboarding } from "@/lib/types";

type FormProps = { business: Business; onSaved?: () => void; submitLabel?: string };

// Order of the guided setup. `key` matches the step keys returned by /business/onboarding.
const FORM_STEPS: { key: string; title: string; Form: ComponentType<FormProps> }[] = [
  { key: "business_profile", title: "Business profile", Form: ProfileForm },
  { key: "operating_hours", title: "Opening hours", Form: HoursForm },
  { key: "services", title: "Services", Form: ServicesForm },
  { key: "languages", title: "Languages", Form: LanguagesForm },
  { key: "booking_rules", title: "Booking rules", Form: BookingRulesForm },
];
const FINAL_STEP_KEY = "receptionist";
const TOTAL_STEPS = FORM_STEPS.length + 1;

// Steps whose screens are not built yet. They can be skipped for now.
const LATER_STEPS: Record<string, string> = {
  knowledge_base: "Upload business documents",
  phone_number: "Connect a phone number",
  test_call: "Test the receptionist",
};

function LaterSteps({ onboarding }: { onboarding: Onboarding }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const skip = useMutation({
    mutationFn: (key: string) => api<Onboarding>(`/business/onboarding/steps/${key}/skip`, { method: "POST" }),
    onSuccess: (data) => queryClient.setQueryData(["onboarding"], data),
    onError: (error: Error) => toast.error(error.message),
  });

  const pending = onboarding.steps.filter((s) => s.key in LATER_STEPS && s.status === "pending");
  if (pending.length === 0) return null;

  return (
    <Stack spacing={1} sx={{ mt: 3 }}>
      <Typography variant="subtitle2">Still to do later</Typography>
      {pending.map((s) => (
        <Box key={s.key} sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          <Typography variant="body2" sx={{ flexGrow: 1 }}>
            {LATER_STEPS[s.key]}
          </Typography>
          <Button size="small" onClick={() => skip.mutate(s.key)} disabled={skip.isPending}>
            Skip for now
          </Button>
        </Box>
      ))}
    </Stack>
  );
}

export default function SetupPage() {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down("md"));
  const business = useBusiness();
  const onboarding = useOnboarding();
  const canEdit = useCan("org:update");
  const [active, setActive] = useState<number | null>(null);

  if (business.isPending || onboarding.isPending) {
    return (
      <Stack spacing={2} sx={{ maxWidth: 860 }}>
        <Skeleton variant="rounded" height={48} />
        <Skeleton variant="rounded" height={360} />
      </Stack>
    );
  }
  if (business.isError || onboarding.isError) {
    return (
      <Alert severity="error" sx={{ maxWidth: 860 }}>
        {(business.error ?? onboarding.error)?.message}
      </Alert>
    );
  }

  const statusOf = (key: string) => onboarding.data.steps.find((s) => s.key === key)?.status ?? "pending";
  const allKeys = [...FORM_STEPS.map((s) => s.key), FINAL_STEP_KEY];
  const firstIncomplete = allKeys.findIndex((k) => statusOf(k) !== "complete");
  const current = Math.min(active ?? (firstIncomplete === -1 ? TOTAL_STEPS - 1 : firstIncomplete), TOTAL_STEPS - 1);
  const goNext = () => setActive(Math.min(current + 1, TOTAL_STEPS - 1));
  const step = FORM_STEPS[current] as (typeof FORM_STEPS)[number] | undefined;

  return (
    <Stack spacing={3} sx={{ maxWidth: 860 }}>
      <Box>
        <Typography variant="h5" fontWeight={700}>
          Set up your business
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {onboarding.data.completed} of {onboarding.data.total} steps done. You can leave and come back at any time.
        </Typography>
      </Box>

      <Stepper nonLinear activeStep={current} orientation={isMobile ? "vertical" : "horizontal"}>
        {allKeys.map((key, index) => (
          <Step key={key} completed={statusOf(key) === "complete"}>
            <StepButton onClick={() => setActive(index)}>
              {FORM_STEPS[index]?.title ?? "AI receptionist"}
            </StepButton>
          </Step>
        ))}
      </Stepper>

      {canEdit === false && (
        <Alert severity="info">Your role can view these settings but not change them. Ask the business owner.</Alert>
      )}

      <Paper variant="outlined" sx={{ p: { xs: 2, sm: 3 } }}>
        <Typography variant="h6" fontWeight={700} mb={2}>
          {step ? step.title : "AI receptionist"}
        </Typography>

        <Box
          component="fieldset"
          disabled={canEdit === false}
          sx={{ border: 0, p: 0, m: 0, minWidth: 0, opacity: canEdit === false ? 0.6 : 1 }}
        >
          {step ? (
            <step.Form
              key={step.key}
              business={business.data}
              onSaved={goNext}
              submitLabel={current === FORM_STEPS.length - 1 ? "Save and finish" : "Save and continue"}
            />
          ) : (
            <Stack spacing={2}>
              <Typography variant="body2" color="text.secondary">
                Your business details are ready. Next, create your AI receptionist: choose its name and
                personality, add FAQs, try it out in a test chat, and activate it.
              </Typography>
              <Button component={Link} href="/dashboard/receptionist" variant="contained" sx={{ alignSelf: "flex-start" }}>
                Set up my receptionist
              </Button>
            </Stack>
          )}
        </Box>

        {!step && <LaterSteps onboarding={onboarding.data} />}
      </Paper>
    </Stack>
  );
}
