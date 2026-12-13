"use client";

import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import ResourcePage from "@/components/ResourcePage";
import { api } from "@/lib/api";
import type { Appointment } from "@/lib/types";

export default function AppointmentsPage() {
  return (
    <ResourcePage<Appointment>
      title="Appointments"
      subtitle="Times are shown in your business time zone"
      path="/appointments"
      rowKey={(a) => a.id}
      empty="No appointments yet"
      poll
      columns={[
        // The backend sends the business offset, so the text is shown as is.
        { label: "When", render: (a) => a.start_at.slice(0, 16).replace("T", " ") },
        { label: "Service", render: (a) => a.service_name },
        { label: "Customer", render: (a) => `${a.customer.name} (${a.customer.phone})` },
        { label: "Status", render: (a) => <Chip size="small" label={a.status} color={a.status === "booked" ? "success" : "default"} /> },
        {
          label: "",
          render: (a, run) =>
            a.status === "booked" && (
              <Button size="small" color="error"
                onClick={() => {
                  if (window.confirm(`Cancel the appointment for ${a.customer.name}?`))
                    run(() => api(`/appointments/${a.id}/cancel`, { method: "POST" }), "Appointment cancelled");
                }}>
                Cancel
              </Button>
            ),
        },
      ]}
    />
  );
}
