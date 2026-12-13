"use client";

import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Button from "@mui/material/Button";
import List from "@mui/material/List";
import ListItemButton from "@mui/material/ListItemButton";
import ListItemText from "@mui/material/ListItemText";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TablePagination from "@mui/material/TablePagination";
import TextField from "@mui/material/TextField";
import CallDetailDrawer from "@/components/calls/CallDetailDrawer";
import { ChannelChip, IntentChip, StatusChip } from "@/components/calls/CallChips";
import PageHeader from "@/components/PageHeader";
import { EmptyState, ErrorAlert, NoAccess, RowsSkeleton } from "@/components/states";
import { ApiError, apiPaged } from "@/lib/api";
import { EMPTY_CALL_FILTERS, buildCallsPath } from "@/lib/callQuery";
import { formatDateTime, formatDuration } from "@/lib/format";
import type { CallSummary } from "@/lib/types";

const PAGE_SIZE = 20;

export default function CallHistoryPage() {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const path = buildCallsPath({ ...EMPTY_CALL_FILTERS, q }, page, PAGE_SIZE);
  const calls = useQuery({
    queryKey: ["calls", path],
    queryFn: () => apiPaged<CallSummary>(path),
    placeholderData: keepPreviousData,
  });

  if (calls.error instanceof ApiError && calls.error.status === 403) return <NoAccess what="Call History" />;

  return (
    <Stack spacing={2}>
      <PageHeader title="Call History" subtitle="Test and real calls, with transcripts"
        action={<Button onClick={() => calls.refetch()}>Refresh</Button>} />
      <TextField size="small" label="Search" value={q} sx={{ maxWidth: 320 }}
        onChange={(e) => { setQ(e.target.value); setPage(0); }} />
      {calls.isPending && <RowsSkeleton />}
      {calls.isError && <ErrorAlert error={calls.error} onRetry={() => calls.refetch()} />}
      {calls.data?.items.length === 0 && <EmptyState title="No calls found" />}
      {!!calls.data?.items.length && (
        <Paper variant="outlined">
          <List disablePadding>
            {calls.data.items.map((c) => (
              <ListItemButton key={c.id} divider onClick={() => setOpen(c.id)}>
                <ListItemText primary={c.customer_number ?? "Unknown caller"}
                  secondary={`${formatDateTime(c.started_at)} · ${formatDuration(c.duration_seconds)}`} />
                <Stack direction="row" spacing={0.5}>
                  <StatusChip status={c.status} />
                  <ChannelChip channel={c.channel} />
                  <IntentChip intent={c.intent} />
                </Stack>
              </ListItemButton>
            ))}
          </List>
          <TablePagination component="div" count={calls.data.total} page={page} rowsPerPage={PAGE_SIZE}
            rowsPerPageOptions={[PAGE_SIZE]} onPageChange={(_, next) => setPage(next)} />
        </Paper>
      )}
      <CallDetailDrawer callId={open} onClose={() => setOpen(null)} />
    </Stack>
  );
}
