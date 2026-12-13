"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Circle, MinusCircle } from "lucide-react";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import LinearProgress from "@mui/material/LinearProgress";
import Paper from "@mui/material/Paper";
import Skeleton from "@mui/material/Skeleton";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { api } from "@/lib/api";
import type { Me, Onboarding, OnboardingStep } from "@/lib/types";

const STATUS_LABEL: Record<OnboardingStep["status"], string> = {
  complete: "Done",
  skipped: "Skipped",
  pending: "To do",
};

function StepIcon({ status }: { status: OnboardingStep["status"] }) {
  if (status === "complete") return <CheckCircle2 size={20} color="#16a34a" />;
  if (status === "skipped") return <MinusCircle size={20} />;
  return <Circle size={20} />;
}

const STEP_PAGES: Record<string, string> = {
  receptionist: "/dashboard/receptionist",
  knowledge_base: "/dashboard/knowledge-base",
  phone_number: "/dashboard/phone-numbers",
  test_call: "/dashboard/receptionist",
};

export default function OverviewPage() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/auth/me") });
  const onboarding = useQuery({
    queryKey: ["onboarding"],
    queryFn: () => api<Onboarding>("/business/onboarding"),
  });

  const firstName = me.data?.user.full_name.split(" ")[0];

  return (
    <Stack spacing={3} sx={{ maxWidth: 860 }}>
      <Box>
        <Typography variant="h5" fontWeight={700}>
          {firstName ? `Welcome, ${firstName}` : "Welcome"}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Finish setting up your receptionist, then activate it.
        </Typography>
      </Box>

      <Paper variant="outlined" sx={{ p: 3 }}>
        <Typography variant="subtitle1" fontWeight={700} mb={2}>
          Setup progress
        </Typography>

        {onboarding.isPending && (
          <Stack spacing={1.5}>
            <Skeleton variant="rounded" height={10} />
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} variant="rounded" height={28} />
            ))}
          </Stack>
        )}

        {onboarding.isError && (
          <Alert
            severity="error"
            action={
              <Button color="inherit" size="small" onClick={() => onboarding.refetch()}>
                Retry
              </Button>
            }
          >
            {onboarding.error.message}
          </Alert>
        )}

        {onboarding.data && (
          <Stack spacing={2}>
            <Box>
              <Box sx={{ display: "flex", justifyContent: "space-between", mb: 0.5 }}>
                <Typography variant="body2" color="text.secondary">
                  {onboarding.data.completed} of {onboarding.data.total} steps done
                </Typography>
                <Typography variant="body2" fontWeight={600}>
                  {onboarding.data.percent}%
                </Typography>
              </Box>
              <LinearProgress variant="determinate" value={onboarding.data.percent} sx={{ height: 8, borderRadius: 4 }} />
            </Box>

            <Stack spacing={1}>
              {onboarding.data.steps.map((step) => (
                <Box key={step.key} sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
                  <StepIcon status={step.status} />
                  <Typography variant="body2" sx={{ flexGrow: 1 }}>
                    {step.title}
                  </Typography>
                  <Button size="small" href={STEP_PAGES[step.key] ?? "/dashboard/setup"}>
                    Open
                  </Button>
                  <Chip
                    label={STATUS_LABEL[step.status]}
                    size="small"
                    variant={step.status === "pending" ? "outlined" : "filled"}
                    color={step.status === "complete" ? "success" : "default"}
                  />
                </Box>
              ))}
            </Stack>

            <Button variant="contained" href="/dashboard/setup" sx={{ alignSelf: "flex-start" }}>
              Continue setup
            </Button>
          </Stack>
        )}
      </Paper>

      {me.data && (
        <Typography variant="caption" color="text.secondary">
          Signed in as {me.data.user.email}
        </Typography>
      )}
    </Stack>
  );
}
