"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Divider from "@mui/material/Divider";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import Skeleton from "@mui/material/Skeleton";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { ChannelChip, IntentChip, StatusChip } from "@/components/calls/CallChips";
import { ErrorAlert } from "@/components/states";
import { useToast } from "@/components/ToastProvider";
import { api } from "@/lib/api";
import { LANGUAGE_LABELS, formatDateTime, formatDuration, formatTime, labelFor } from "@/lib/format";
import type { CallDetail } from "@/lib/types";

/**
 * Side panel with one call: who, when, what was done, summary and the full transcript.
 * With `live`, it re-reads the call every few seconds so a call in progress updates by itself.
 * Transcripts hold personal information; the backend only returns them to roles with calls:read.
 */
export default function CallDetailDrawer({
  callId,
  onClose,
  live = false,
}: {
  callId: string | null;
  onClose: () => void;
  live?: boolean;
}) {
  const queryClient = useQueryClient();
  const toast = useToast();

  const call = useQuery({
    queryKey: ["call", callId],
    queryFn: () => api<CallDetail>(`/calls/${callId}`),
    enabled: Boolean(callId),
    refetchInterval: live ? 3000 : false,
  });

  const summarize = useMutation({
    mutationFn: () => api<{ summary: string }>(`/calls/${callId}/summary`, { method: "POST" }),
    onSuccess: (result) => {
      queryClient.setQueryData<CallDetail>(["call", callId], (old) =>
        old ? { ...old, summary: result.summary } : old,
      );
      toast.success("Summary created");
    },
    onError: (error: Error) => toast.error(error.message),
  });

  const data = call.data;

  return (
    <Drawer anchor="right" open={Boolean(callId)} onClose={onClose}>
      <Box sx={{ width: { xs: "100vw", sm: 480 }, p: 2.5 }}>
        <Stack direction="row" alignItems="center" sx={{ mb: 1 }}>
          <Typography variant="h6" fontWeight={700} sx={{ flexGrow: 1 }}>
            Call details
          </Typography>
          <IconButton onClick={onClose} aria-label="Close">
            <X size={18} />
          </IconButton>
        </Stack>

        {call.isPending && callId && (
          <Stack spacing={1.5}>
            <Skeleton variant="rounded" height={64} />
            <Skeleton variant="rounded" height={160} />
          </Stack>
        )}
        {call.isError && <ErrorAlert error={call.error} onRetry={() => call.refetch()} />}

        {data && (
          <Stack spacing={2}>
            <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
              <StatusChip status={data.status} />
              <ChannelChip channel={data.channel} />
              <IntentChip intent={data.intent} />
              {data.escalated && <Chip size="small" color="warning" label="Needs a person" />}
            </Stack>

            <Box sx={{ display: "grid", gridTemplateColumns: "auto 1fr", columnGap: 2, rowGap: 0.5 }}>
              <Typography variant="body2" color="text.secondary">
                Caller
              </Typography>
              <Typography variant="body2">{data.customer_number ?? "Unknown"}</Typography>
              <Typography variant="body2" color="text.secondary">
                Started
              </Typography>
              <Typography variant="body2">{formatDateTime(data.started_at)}</Typography>
              <Typography variant="body2" color="text.secondary">
                Duration
              </Typography>
              <Typography variant="body2">{formatDuration(data.duration_seconds)}</Typography>
              <Typography variant="body2" color="text.secondary">
                Language
              </Typography>
              <Typography variant="body2">{labelFor(LANGUAGE_LABELS, data.language)}</Typography>
            </Box>

            {data.actions.length > 0 && (
              <Box>
                <Typography variant="caption" color="text.secondary">
                  What the receptionist did
                </Typography>
                <Stack direction="row" spacing={0.5} flexWrap="wrap" useFlexGap sx={{ mt: 0.5 }}>
                  {data.actions.map((action) => (
                    <Chip key={action} size="small" variant="outlined" label={action.replace(/_/g, " ")} />
                  ))}
                </Stack>
              </Box>
            )}

            <Divider />

            <Box>
              <Stack direction="row" alignItems="center" sx={{ mb: 0.5 }}>
                <Typography variant="subtitle2" fontWeight={700} sx={{ flexGrow: 1 }}>
                  Summary
                </Typography>
                <Button
                  size="small"
                  onClick={() => summarize.mutate()}
                  disabled={summarize.isPending || data.transcript.length < 2}
                >
                  {summarize.isPending ? "Writing..." : data.summary ? "Write again" : "Write summary"}
                </Button>
              </Stack>
              {data.summary ? (
                <Typography variant="body2">{data.summary}</Typography>
              ) : (
                <Typography variant="body2" color="text.secondary">
                  No summary yet. It is written by the AI model from the transcript, only when you ask.
                </Typography>
              )}
            </Box>

            <Divider />

            <Box>
              <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 1 }}>
                Transcript
              </Typography>
              <Stack spacing={1}>
                {data.transcript.map((message, i) => {
                  const caller = message.role === "user";
                  return (
                    <Box
                      key={i}
                      sx={{
                        alignSelf: caller ? "flex-end" : "flex-start",
                        maxWidth: "88%",
                        px: 1.5,
                        py: 1,
                        borderRadius: 2,
                        bgcolor: caller ? "primary.main" : "action.hover",
                        color: caller ? "primary.contrastText" : "text.primary",
                      }}
                    >
                      <Typography variant="caption" sx={{ opacity: 0.75, display: "block" }}>
                        {caller ? "Caller" : "Receptionist"} - {formatTime(message.at)}
                      </Typography>
                      <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>
                        {message.content}
                      </Typography>
                    </Box>
                  );
                })}
              </Stack>
            </Box>

            {data.channel === "simulator" && (
              <Alert severity="info">This was a test call from the dashboard, not a real caller.</Alert>
            )}
          </Stack>
        )}
      </Box>
    </Drawer>
  );
}
