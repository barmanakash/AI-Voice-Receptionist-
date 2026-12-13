"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Button from "@mui/material/Button";
import LinearProgress from "@mui/material/LinearProgress";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import PageHeader from "@/components/PageHeader";
import { ErrorAlert, NoAccess, RowsSkeleton } from "@/components/states";
import { useToast } from "@/components/ToastProvider";
import { ApiError, api } from "@/lib/api";
import type { Billing } from "@/lib/types";

export default function BillingPage() {
  const toast = useToast();
  const billing = useQuery({ queryKey: ["billing"], queryFn: () => api<Billing>("/billing") });
  const subscribe = useMutation({
    mutationFn: (plan: string) => api<{ payment_url: string }>("/billing/subscribe", { json: { plan } }),
    onSuccess: (r) => window.location.assign(r.payment_url),
    onError: (e: Error) => toast.error(e.message),
  });
  const cancel = useMutation({
    mutationFn: () => api<{ detail: string }>("/billing/cancel", { method: "POST" }),
    onSuccess: (r) => toast.success(r.detail),
    onError: (e: Error) => toast.error(e.message),
  });

  if (billing.error instanceof ApiError && billing.error.status === 403) return <NoAccess what="Billing" />;
  if (billing.isPending) return <RowsSkeleton />;
  if (billing.isError) return <ErrorAlert error={billing.error} onRetry={() => billing.refetch()} />;
  const data = billing.data;

  return (
    <Stack spacing={2} sx={{ maxWidth: 640 }}>
      <PageHeader title="Billing" subtitle="Plan and real phone minutes used this month" />
      <Paper variant="outlined" sx={{ p: 3 }}>
        <Typography variant="h6">{data.plan} ({data.active ? data.status : "inactive"})</Typography>
        <Typography variant="body2" color="text.secondary" mb={1}>
          {data.used_minutes} of {data.included_minutes} minutes used
        </Typography>
        <LinearProgress variant="determinate"
          value={Math.min(100, (data.used_minutes / Math.max(1, data.included_minutes)) * 100)} />
        {data.plan !== "trial" && (
          <Button color="error" sx={{ mt: 2 }} disabled={cancel.isPending}
            onClick={() => window.confirm("Cancel at the end of this period?") && cancel.mutate()}>
            Cancel subscription
          </Button>
        )}
      </Paper>
      <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
        {Object.entries(data.plans).filter(([name]) => name !== "trial").map(([name, minutes]) => (
          <Button key={name} variant="outlined" disabled={subscribe.isPending || name === data.plan}
            onClick={() => subscribe.mutate(name)}>
            {name}: {minutes} minutes
          </Button>
        ))}
      </Stack>
    </Stack>
  );
}
