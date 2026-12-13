"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Button from "@mui/material/Button";
import FormControlLabel from "@mui/material/FormControlLabel";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import PageHeader from "@/components/PageHeader";
import { ErrorAlert, NoAccess, RowsSkeleton } from "@/components/states";
import { useToast } from "@/components/ToastProvider";
import { ApiError, api } from "@/lib/api";
import type { NotificationPrefs } from "@/lib/types";

const TOGGLES = [
  ["booking_messages", "Send booking messages to customers"],
  ["reminders", "Send appointment reminders"],
  ["lead_alerts", "Email me about new leads"],
  ["call_summaries", "Email me when a call ends"],
] as const;

export default function SettingsPage() {
  const toast = useToast();
  const client = useQueryClient();
  const prefs = useQuery({ queryKey: ["prefs"], queryFn: () => api<NotificationPrefs>("/notifications/settings") });
  const save = useMutation({
    mutationFn: (next: NotificationPrefs) =>
      api<NotificationPrefs>("/notifications/settings", { method: "PUT", json: next }),
    onSuccess: (data) => {
      client.setQueryData(["prefs"], data);
      toast.success("Settings saved");
    },
    onError: (e: Error) => toast.error(e.message),
  });

  if (prefs.error instanceof ApiError && prefs.error.status === 403) return <NoAccess what="Settings" />;
  if (prefs.isPending) return <RowsSkeleton />;
  if (prefs.isError) return <ErrorAlert error={prefs.error} onRetry={() => prefs.refetch()} />;
  const data = prefs.data;

  return (
    <Stack spacing={2} sx={{ maxWidth: 640 }}>
      <PageHeader title="Settings" subtitle="Notifications and business details"
        action={<Button component={Link} href="/dashboard/setup">Edit business details</Button>} />
      <Paper variant="outlined" sx={{ p: 3 }}>
        <Stack spacing={1}>
          <TextField size="small" type="email" label="Alert email (press Tab to save)"
            defaultValue={data.alert_email ?? ""}
            onBlur={(e) => {
              const email = e.target.value.trim() || null;
              if (email !== data.alert_email) save.mutate({ ...data, alert_email: email });
            }} />
          {TOGGLES.map(([key, label]) => (
            <FormControlLabel key={key} label={label}
              control={<Switch checked={data[key]} onChange={(e) => save.mutate({ ...data, [key]: e.target.checked })} />} />
          ))}
        </Stack>
      </Paper>
    </Stack>
  );
}
