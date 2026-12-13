"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import ResourcePage from "@/components/ResourcePage";
import { api } from "@/lib/api";
import type { PhoneNumber, TelephonyStatus } from "@/lib/types";

export default function PhoneNumbersPage() {
  const [number, setNumber] = useState("");
  const status = useQuery({ queryKey: ["telephony"], queryFn: () => api<TelephonyStatus>("/telephony/status") });

  return (
    <Stack spacing={2}>
      {status.data && !status.data.real_calls_enabled && (
        <Alert severity="info">Real phone calls are not set up on the server yet (see docs/03_TELEPHONY.md).</Alert>
      )}
      <ResourcePage<PhoneNumber>
        title="Phone Numbers"
        subtitle="Numbers your receptionist answers"
        path="/phone-numbers"
        rowKey={(n) => n.id}
        empty="No phone number connected"
        action={(run) => (
          <Stack direction="row" spacing={1}>
            <TextField size="small" label="Number, e.g. +91..." value={number} onChange={(e) => setNumber(e.target.value)} />
            <Button variant="contained" disabled={number.trim().length < 5}
              onClick={() => run(() => api("/phone-numbers", { json: { number: number.trim() } }), "Number connected")}>
              Connect
            </Button>
          </Stack>
        )}
        columns={[
          { label: "Number", render: (n) => n.number },
          { label: "Provider", render: (n) => n.provider },
          {
            label: "",
            render: (n, run) => (
              <Button size="small" color="error"
                onClick={() => {
                  if (window.confirm(`Remove ${n.number}?`))
                    run(() => api(`/phone-numbers/${n.id}`, { method: "DELETE" }), "Number removed");
                }}>
                Remove
              </Button>
            ),
          },
        ]}
      />
    </Stack>
  );
}
