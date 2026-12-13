import Chip from "@mui/material/Chip";
import { CHANNEL_LABELS, INTENT_LABELS, STATUS_LABELS, labelFor } from "@/lib/format";

export function StatusChip({ status }: { status: string }) {
  const color = status === "completed" ? "success" : status === "in_progress" ? "info" : "default";
  return <Chip size="small" color={color} label={labelFor(STATUS_LABELS, status)} />;
}

export function IntentChip({ intent }: { intent: string }) {
  return <Chip size="small" variant="outlined" label={labelFor(INTENT_LABELS, intent)} />;
}

/** "Test call" is a browser/text simulation, never a real caller. Always labelled as such. */
export function ChannelChip({ channel }: { channel: string }) {
  return (
    <Chip
      size="small"
      variant={channel === "simulator" ? "outlined" : "filled"}
      color={channel === "simulator" ? "default" : "primary"}
      label={labelFor(CHANNEL_LABELS, channel)}
    />
  );
}
