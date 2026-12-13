"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { RotateCcw, Send } from "lucide-react";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import IconButton from "@mui/material/IconButton";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { api } from "@/lib/api";
import type { Turn } from "@/lib/types";

type Message = { role: "assistant" | "user"; text: string };

/**
 * Text chat with the real agent, so the owner can try the receptionist before activating it.
 * Test chats are saved as simulator calls, not real phone calls.
 */
export default function TestChat() {
  const queryClient = useQueryClient();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ended, setEnded] = useState(false);
  const [escalated, setEscalated] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages, busy]);

  const reset = () => {
    setSessionId(null);
    setMessages([]);
    setEnded(false);
    setEscalated(false);
    setError(null);
  };

  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const turn = await api<Turn>("/agent/test/sessions", { method: "POST", json: {} });
      setSessionId(turn.session_id);
      setMessages([{ role: "assistant", text: turn.reply }]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start the test.");
    } finally {
      setBusy(false);
    }
  };

  const send = async (event: FormEvent) => {
    event.preventDefault();
    const text = input.trim();
    if (!text || !sessionId || busy || ended) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", text }]);
    setBusy(true);
    setError(null);
    try {
      const turn = await api<Turn>(`/agent/test/sessions/${sessionId}/messages`, {
        method: "POST",
        json: { text },
      });
      setMessages((m) => [...m, { role: "assistant", text: turn.reply }]);
      setEnded(turn.ended);
      setEscalated(turn.escalated);
      queryClient.invalidateQueries({ queryKey: ["onboarding"] });
    } catch (e) {
      setError(e instanceof Error ? e.message : "The receptionist did not answer.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack spacing={1.5}>
      {!sessionId ? (
        <>
          <Typography variant="body2" color="text.secondary">
            Chat with your receptionist as if you were a caller. It uses the same brain as real calls.
            This needs the language model (Ollama) to be running.
          </Typography>
          <Button variant="outlined" onClick={start} disabled={busy} sx={{ alignSelf: "flex-start" }}>
            {busy ? "Starting..." : "Start a test conversation"}
          </Button>
        </>
      ) : (
        <>
          <Paper
            variant="outlined"
            sx={{ p: 2, height: 320, overflowY: "auto", display: "flex", flexDirection: "column", gap: 1 }}
          >
            {messages.map((m, i) => (
              <Box
                key={i}
                sx={{
                  alignSelf: m.role === "user" ? "flex-end" : "flex-start",
                  maxWidth: "85%",
                  px: 1.5,
                  py: 1,
                  borderRadius: 2,
                  bgcolor: m.role === "user" ? "primary.main" : "action.hover",
                  color: m.role === "user" ? "primary.contrastText" : "text.primary",
                }}
              >
                <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>
                  {m.text}
                </Typography>
              </Box>
            ))}
            {busy && (
              <Typography variant="caption" color="text.secondary">
                Receptionist is typing...
              </Typography>
            )}
            <div ref={bottomRef} />
          </Paper>

          {(ended || escalated) && (
            <Stack direction="row" spacing={1}>
              {escalated && <Chip size="small" color="warning" label="Would be transferred to a person" />}
              {ended && <Chip size="small" label="Call ended" />}
            </Stack>
          )}

          <Box component="form" onSubmit={send} sx={{ display: "flex", gap: 1 }}>
            <TextField
              size="small"
              fullWidth
              placeholder={ended ? "This conversation has ended" : "Type what a caller would say"}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={busy || ended}
              slotProps={{ htmlInput: { maxLength: 1000 } }}
            />
            <IconButton type="submit" color="primary" disabled={busy || ended || !input.trim()} aria-label="Send">
              <Send size={18} />
            </IconButton>
            <IconButton onClick={reset} aria-label="Start over" title="Start over">
              <RotateCcw size={18} />
            </IconButton>
          </Box>
        </>
      )}
      {error && <Alert severity="error">{error}</Alert>}
    </Stack>
  );
}
