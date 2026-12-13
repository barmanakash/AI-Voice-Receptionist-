"use client";

import Button from "@mui/material/Button";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import ResourcePage from "@/components/ResourcePage";
import { api } from "@/lib/api";
import type { Lead } from "@/lib/types";

const STATUSES = ["new", "contacted", "interested", "converted", "lost"];

export default function LeadsPage() {
  return (
    <ResourcePage<Lead>
      title="Leads"
      subtitle="People who asked for a follow-up"
      path="/leads"
      rowKey={(l) => l.id}
      empty="No leads yet"
      searchable
      action={() => (
        <Button variant="outlined" href="/api/proxy/export/leads.csv" download="leads.csv">
          Export CSV
        </Button>
      )}
      columns={[
        { label: "Name", render: (l) => l.name },
        { label: "Phone", render: (l) => l.phone },
        { label: "Interest", render: (l) => l.interest ?? "-" },
        { label: "Source", render: (l) => l.source ?? "-" },
        {
          label: "Status",
          render: (l, run) => (
            <TextField select size="small" value={l.status} inputProps={{ "aria-label": "Status" }}
              onChange={(e) =>
                run(() => api(`/leads/${l.id}`, { method: "PATCH", json: { status: e.target.value } }), "Lead updated")
              }>
              {STATUSES.map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
            </TextField>
          ),
        },
      ]}
    />
  );
}
