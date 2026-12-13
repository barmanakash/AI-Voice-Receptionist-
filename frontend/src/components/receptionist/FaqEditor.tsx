"use client";

import { Plus, Trash2 } from "lucide-react";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import IconButton from "@mui/material/IconButton";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import type { Faq } from "@/lib/types";

export const MAX_FAQS = 50;

/** First problem found in the FAQ list, or null. */
export function validateFaqs(faqs: Faq[]): string | null {
  for (let i = 0; i < faqs.length; i++) {
    if (faqs[i].question.trim().length < 3) return `FAQ ${i + 1}: write the question (at least 3 characters)`;
    if (faqs[i].question.length > 300) return `FAQ ${i + 1}: the question is too long (300 characters at most)`;
    if (!faqs[i].answer.trim()) return `FAQ ${i + 1}: write the answer`;
    if (faqs[i].answer.length > 2000) return `FAQ ${i + 1}: the answer is too long (2000 characters at most)`;
  }
  return null;
}

type Props = {
  faqs: Faq[];
  onChange: (next: Faq[]) => void;
  suggestedTopics?: string[];
};

export default function FaqEditor({ faqs, onChange, suggestedTopics = [] }: Props) {
  const update = (index: number, patch: Partial<Faq>) =>
    onChange(faqs.map((f, i) => (i === index ? { ...f, ...patch } : f)));

  return (
    <Stack spacing={1.5}>
      <Typography variant="body2" color="text.secondary">
        The receptionist answers from your FAQs, documents and services. It will say it does not know
        rather than make something up, so add the questions callers ask most.
      </Typography>

      {suggestedTopics.length > 0 && (
        <Stack direction="row" spacing={0.5} useFlexGap flexWrap="wrap" alignItems="center">
          <Typography variant="caption" color="text.secondary">
            Ideas:
          </Typography>
          {suggestedTopics.map((topic) => (
            <Chip
              key={topic}
              label={topic}
              size="small"
              variant="outlined"
              onClick={() =>
                faqs.length < MAX_FAQS && onChange([...faqs, { question: `${topic}?`, answer: "" }])
              }
            />
          ))}
        </Stack>
      )}

      {faqs.map((faq, index) => (
        <Paper key={faq.id ?? `new-${index}`} variant="outlined" sx={{ p: 2 }}>
          <Stack spacing={1.5}>
            <Stack direction="row" spacing={1} alignItems="flex-start">
              <TextField
                label="Question"
                size="small"
                fullWidth
                value={faq.question}
                onChange={(e) => update(index, { question: e.target.value })}
              />
              <IconButton aria-label="Remove FAQ" onClick={() => onChange(faqs.filter((_, i) => i !== index))}>
                <Trash2 size={16} />
              </IconButton>
            </Stack>
            <TextField
              label="Answer"
              size="small"
              fullWidth
              multiline
              minRows={2}
              value={faq.answer}
              onChange={(e) => update(index, { answer: e.target.value })}
            />
          </Stack>
        </Paper>
      ))}

      {faqs.length < MAX_FAQS && (
        <Button
          startIcon={<Plus size={16} />}
          onClick={() => onChange([...faqs, { question: "", answer: "" }])}
          sx={{ alignSelf: "flex-start" }}
        >
          Add an FAQ
        </Button>
      )}
    </Stack>
  );
}
