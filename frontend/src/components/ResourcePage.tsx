"use client";

import { useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import PageHeader from "@/components/PageHeader";
import { EmptyState, ErrorAlert, NoAccess, RowsSkeleton } from "@/components/states";
import { useToast } from "@/components/ToastProvider";
import { ApiError, api } from "@/lib/api";

export type Run = (work: () => Promise<unknown>, message: string) => void;
export type Column<T> = { label: string; render: (row: T, run: Run) => ReactNode };

/** A titled, searchable table over one list endpoint, with shared loading and error states. */
export default function ResourcePage<T>({
  title, subtitle, path, columns, rowKey, empty, action, searchable = false, poll = false,
}: {
  title: string;
  subtitle: string;
  path: string;
  columns: Column<T>[];
  rowKey: (row: T) => string;
  empty: string;
  action?: (run: Run) => ReactNode;
  searchable?: boolean;
  poll?: boolean;
}) {
  const [q, setQ] = useState("");
  const toast = useToast();
  const client = useQueryClient();
  const list = useQuery({
    queryKey: [path, q],
    queryFn: () => api<T[]>(q ? `${path}?q=${encodeURIComponent(q)}` : path),
    refetchInterval: poll ? 5000 : false,
  });
  const change = useMutation({
    mutationFn: ({ work }: { work: () => Promise<unknown>; message: string }) => work(),
    onSuccess: (_, { message }) => {
      toast.success(message);
      client.invalidateQueries({ queryKey: [path] });
    },
    onError: (error: Error) => toast.error(error.message),
  });
  const run: Run = (work, message) => change.mutate({ work, message });

  if (list.error instanceof ApiError && list.error.status === 403) return <NoAccess what={title} />;

  return (
    <Stack spacing={2}>
      <PageHeader title={title} subtitle={subtitle} action={action?.(run)} />
      {searchable && (
        <TextField size="small" label="Search name or phone" value={q}
          onChange={(e) => setQ(e.target.value)} sx={{ maxWidth: 320 }} />
      )}
      {list.isPending && <RowsSkeleton />}
      {list.isError && <ErrorAlert error={list.error} onRetry={() => list.refetch()} />}
      {list.data?.length === 0 && <EmptyState title={empty} />}
      {!!list.data?.length && (
        <TableContainer component={Paper} variant="outlined">
          <Table size="small">
            <TableHead>
              <TableRow>
                {columns.map((c) => <TableCell key={c.label}>{c.label}</TableCell>)}
              </TableRow>
            </TableHead>
            <TableBody>
              {list.data.map((row) => (
                <TableRow key={rowKey(row)}>
                  {columns.map((c) => <TableCell key={c.label}>{c.render(row, run)}</TableCell>)}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Stack>
  );
}
