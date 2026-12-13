"use client";

import { useState } from "react";
import Button from "@mui/material/Button";
import CallDetailDrawer from "@/components/calls/CallDetailDrawer";
import ResourcePage from "@/components/ResourcePage";
import { formatDateTime } from "@/lib/format";
import type { CallSummary } from "@/lib/types";

export default function LiveCallsPage() {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <>
      <ResourcePage<CallSummary>
        title="Live Calls"
        subtitle="Calls in progress, refreshed every few seconds"
        path="/calls?status=in_progress"
        rowKey={(c) => c.id}
        empty="No calls in progress"
        poll
        columns={[
          { label: "Caller", render: (c) => c.customer_number ?? "Unknown" },
          { label: "Started", render: (c) => formatDateTime(c.started_at) },
          { label: "Channel", render: (c) => c.channel },
          { label: "Needs a person", render: (c) => (c.escalated ? "Yes" : "No") },
          { label: "", render: (c) => <Button size="small" onClick={() => setOpen(c.id)}>Watch</Button> },
        ]}
      />
      <CallDetailDrawer callId={open} onClose={() => setOpen(null)} live />
    </>
  );
}
