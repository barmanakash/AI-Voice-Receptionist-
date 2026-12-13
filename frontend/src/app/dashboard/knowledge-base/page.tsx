"use client";

import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import ResourcePage from "@/components/ResourcePage";
import { api, apiUpload } from "@/lib/api";
import type { KnowledgeDocument } from "@/lib/types";

export default function KnowledgeBasePage() {
  return (
    <ResourcePage<KnowledgeDocument>
      title="Knowledge Base"
      subtitle="PDF, DOCX, TXT or CSV files your receptionist can answer from (10 MB each)"
      path="/knowledge/documents"
      rowKey={(d) => d.id}
      empty="No documents yet"
      poll
      action={(run) => (
        <Button variant="contained" component="label">
          Upload document
          <input hidden type="file" accept=".pdf,.docx,.txt,.csv"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) run(() => apiUpload("/knowledge/documents", file), "Uploaded. Processing started.");
              e.target.value = "";
            }} />
        </Button>
      )}
      columns={[
        { label: "File", render: (d) => d.filename },
        {
          label: "Status",
          render: (d) => (
            <Chip size="small" label={d.status} title={d.error ?? undefined}
              color={d.status === "ready" ? "success" : d.status === "failed" ? "error" : "default"} />
          ),
        },
        { label: "Sections", render: (d) => d.chunks },
        {
          label: "",
          render: (d, run) => (
            <Stack direction="row" spacing={1}>
              <Button size="small"
                onClick={() => run(() => api(`/knowledge/documents/${d.id}/reprocess`, { method: "POST" }), "Reprocessing")}>
                Reprocess
              </Button>
              <Button size="small" color="error"
                onClick={() => {
                  if (window.confirm(`Delete ${d.filename}?`))
                    run(() => api(`/knowledge/documents/${d.id}`, { method: "DELETE" }), "Document deleted");
                }}>
                Delete
              </Button>
            </Stack>
          ),
        },
      ]}
    />
  );
}
