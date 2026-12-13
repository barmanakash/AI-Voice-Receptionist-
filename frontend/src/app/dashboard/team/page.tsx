"use client";

import { useState } from "react";
import Button from "@mui/material/Button";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import ResourcePage from "@/components/ResourcePage";
import { api } from "@/lib/api";
import type { Member } from "@/lib/types";

const ROLES = ["business_admin", "receptionist_manager", "staff"];
const EMPTY = { full_name: "", email: "", password: "", role: "staff" };

export default function TeamPage() {
  const [form, setForm] = useState(EMPTY);
  const set = (key: keyof typeof EMPTY) => (e: { target: { value: string } }) =>
    setForm({ ...form, [key]: e.target.value });

  return (
    <ResourcePage<Member>
      title="Team"
      subtitle="Add a member with a temporary password and share it with them privately"
      path="/organizations/members"
      rowKey={(m) => m.user_id}
      empty="No team members"
      action={(run) => (
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
          <TextField size="small" label="Full name" value={form.full_name} onChange={set("full_name")} />
          <TextField size="small" label="Email" type="email" value={form.email} onChange={set("email")} />
          <TextField size="small" label="Temporary password" type="password" value={form.password} onChange={set("password")} />
          <TextField size="small" select label="Role" value={form.role} onChange={set("role")} sx={{ minWidth: 200 }}>
            {ROLES.map((r) => <MenuItem key={r} value={r}>{r.replace(/_/g, " ")}</MenuItem>)}
          </TextField>
          <Button variant="contained" disabled={!form.full_name || !form.email || form.password.length < 8}
            onClick={() =>
              run(async () => {
                await api("/organizations/members", { json: form });
                setForm(EMPTY);
              }, "Member added")
            }>
            Add
          </Button>
        </Stack>
      )}
      columns={[
        { label: "Name", render: (m) => m.full_name },
        { label: "Email", render: (m) => m.email },
        { label: "Role", render: (m) => m.role.replace(/_/g, " ") },
      ]}
    />
  );
}
