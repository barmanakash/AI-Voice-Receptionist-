"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Paper from "@mui/material/Paper";
import Skeleton from "@mui/material/Skeleton";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import ReceptionistForm from "@/components/receptionist/ReceptionistForm";
import TestChat from "@/components/receptionist/TestChat";
import { useToast } from "@/components/ToastProvider";
import { ApiError, api } from "@/lib/api";
import { useBusiness, useBusinessTypes, useCan } from "@/lib/hooks";
import type { Greeting, Preset, Receptionist } from "@/lib/types";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Paper variant="outlined" sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h6" fontWeight={700} mb={2}>
        {title}
      </Typography>
      {children}
    </Paper>
  );
}

function CreateReceptionist() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState("");
  const create = useMutation({
    mutationFn: () => api<Receptionist>("/receptionist", { method: "POST", json: { name: name.trim() } }),
    onSuccess: (data) => {
      queryClient.setQueryData(["receptionist"], data);
      queryClient.invalidateQueries({ queryKey: ["onboarding"] });
      toast.success("Receptionist created");
    },
    onError: (error: Error) => toast.error(error.message),
  });

  return (
    <Section title="Create your receptionist">
      <Stack spacing={2} sx={{ maxWidth: 420 }}>
        <Typography variant="body2" color="text.secondary">
          Give your receptionist a name. You can change its personality, FAQs and everything else next.
        </Typography>
        <TextField
          label="Receptionist name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          slotProps={{ htmlInput: { maxLength: 60 } }}
        />
        <Button
          variant="contained"
          onClick={() => create.mutate()}
          disabled={!name.trim() || create.isPending}
          sx={{ alignSelf: "flex-start" }}
        >
          {create.isPending ? "Creating..." : "Create receptionist"}
        </Button>
      </Stack>
    </Section>
  );
}

const MISSING_LABELS: Record<string, string> = {
  business_category: "business category",
  operating_hours: "opening hours",
  services: "at least one service",
};

export default function ReceptionistPage() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const canManage = useCan("receptionist:manage");
  const business = useBusiness();
  const types = useBusinessTypes();
  const [activationError, setActivationError] = useState<string | null>(null);

  const receptionist = useQuery({
    queryKey: ["receptionist"],
    queryFn: async () => {
      try {
        return await api<Receptionist>("/receptionist");
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null; // not created yet
        throw error;
      }
    },
  });
  const presets = useQuery({ queryKey: ["presets"], queryFn: () => api<Preset[]>("/receptionist/presets"), staleTime: Infinity });
  const greeting = useQuery({
    queryKey: ["greeting"],
    queryFn: () => api<Greeting>("/receptionist/greeting"),
    enabled: Boolean(receptionist.data),
  });

  const setStatus = useMutation({
    mutationFn: (action: "activate" | "deactivate") =>
      api<Receptionist>(`/receptionist/${action}`, { method: "POST" }),
    onSuccess: (data) => {
      setActivationError(null);
      queryClient.setQueryData(["receptionist"], data);
      toast.success(data.status === "active" ? "Receptionist is active" : "Receptionist is paused");
    },
    onError: (error: Error) => setActivationError(error.message),
  });

  if (receptionist.isPending || business.isPending || presets.isPending) {
    return (
      <Stack spacing={2} sx={{ maxWidth: 860 }}>
        <Skeleton variant="rounded" height={48} />
        <Skeleton variant="rounded" height={320} />
      </Stack>
    );
  }
  const loadError = receptionist.error ?? business.error ?? presets.error;
  if (receptionist.isError || business.isError || presets.isError) {
    return (
      <Alert severity="error" sx={{ maxWidth: 860 }}>
        {loadError?.message}
      </Alert>
    );
  }

  const current = receptionist.data;
  const businessType = types.data?.find((t) => t.key === business.data?.category);

  return (
    <Stack spacing={3} sx={{ maxWidth: 860 }}>
      <Box>
        <Typography variant="h5" fontWeight={700}>
          AI Receptionist
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Choose how your receptionist sounds, what it knows and when it hands over to a person.
        </Typography>
      </Box>

      {canManage === false && (
        <Alert severity="info">Your role can view the receptionist but not change it.</Alert>
      )}

      <Box
        component="fieldset"
        disabled={canManage === false}
        sx={{ border: 0, p: 0, m: 0, minWidth: 0, display: "flex", flexDirection: "column", gap: 3 }}
      >
        {!current ? (
          <CreateReceptionist />
        ) : (
          <>
            <Section title="Status">
              <Stack spacing={2}>
                <Stack direction="row" spacing={1.5} alignItems="center">
                  <Chip
                    label={current.status === "active" ? "Active" : "Not active"}
                    color={current.status === "active" ? "success" : "default"}
                  />
                  <Typography variant="body2" color="text.secondary" sx={{ flexGrow: 1 }}>
                    {current.status === "active"
                      ? "Your receptionist can answer calls."
                      : "Your receptionist is not answering calls yet."}
                  </Typography>
                  <Button
                    variant={current.status === "active" ? "outlined" : "contained"}
                    onClick={() => setStatus.mutate(current.status === "active" ? "deactivate" : "activate")}
                    disabled={setStatus.isPending}
                  >
                    {current.status === "active" ? "Pause" : "Activate"}
                  </Button>
                </Stack>

                {activationError && (
                  <Alert
                    severity="warning"
                    action={
                      <Button color="inherit" size="small" component={Link} href="/dashboard/setup">
                        Open setup
                      </Button>
                    }
                  >
                    {Object.entries(MISSING_LABELS).reduce(
                      (text, [key, label]) => text.replace(key, label),
                      activationError,
                    )}
                  </Alert>
                )}

                <Box>
                  <Typography variant="caption" color="text.secondary">
                    What callers hear first
                  </Typography>
                  {greeting.isPending ? (
                    <Skeleton variant="rounded" height={48} />
                  ) : greeting.isError ? (
                    <Alert severity="error">{greeting.error.message}</Alert>
                  ) : (
                    <Paper variant="outlined" sx={{ p: 1.5, mt: 0.5, bgcolor: "action.hover" }}>
                      <Typography variant="body2">{greeting.data.greeting}</Typography>
                    </Paper>
                  )}
                </Box>
              </Stack>
            </Section>

            <Section title="Settings">
              <ReceptionistForm
                key={current.id}
                receptionist={current}
                business={business.data}
                presets={presets.data}
                suggestedTopics={businessType?.suggested_faq_topics ?? []}
              />
            </Section>

            <Section title="Try it out">
              <TestChat />
            </Section>
          </>
        )}
      </Box>
    </Stack>
  );
}
