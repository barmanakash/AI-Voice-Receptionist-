"use client";

import Button from "@mui/material/Button";
import TextField from "@mui/material/TextField";
import ResourcePage from "@/components/ResourcePage";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Customer } from "@/lib/types";

export default function CustomersPage() {
  return (
    <ResourcePage<Customer>
      title="Customers"
      subtitle="People who have booked with you"
      path="/customers"
      rowKey={(c) => c.id}
      empty="No customers yet"
      searchable
      action={() => (
        <Button variant="outlined" href="/api/proxy/export/customers.csv" download="customers.csv">
          Export CSV
        </Button>
      )}
      columns={[
        { label: "Name", render: (c) => c.name },
        { label: "Phone", render: (c) => c.phone },
        { label: "Email", render: (c) => c.email ?? "-" },
        { label: "Calls", render: (c) => c.call_count ?? 0 },
        { label: "Last contact", render: (c) => (c.last_interaction ? formatDateTime(c.last_interaction) : "-") },
        {
          label: "Notes",
          render: (c, run) => (
            <TextField size="small" defaultValue={c.notes ?? ""} inputProps={{ maxLength: 2000, "aria-label": "Notes" }}
              onBlur={(e) => {
                const notes = e.target.value;
                if (notes !== (c.notes ?? ""))
                  run(() => api(`/customers/${c.id}`, { method: "PATCH", json: { notes } }), "Notes saved");
              }} />
          ),
        },
      ]}
    />
  );
}
