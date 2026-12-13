/**
 * Phone number clean-up. Mirrors normalize_phone() in backend/app/core/validators.py, so a
 * number the form accepts is a number the backend accepts. Returns null when the number is
 * not valid (it never guesses).
 */
const E164 = /^\+[1-9]\d{7,14}$/;

export function normalizePhone(raw: string): string | null {
  let cleaned = raw.replace(/[\s\-().]/g, "");
  if (cleaned.startsWith("00")) cleaned = "+" + cleaned.slice(2);

  let candidate: string;
  if (cleaned.startsWith("+")) {
    candidate = cleaned;
  } else if (!/^[0-9]+$/.test(cleaned)) {
    return null;
  } else if (cleaned.length === 10 && "6789".includes(cleaned[0])) {
    candidate = "+91" + cleaned;
  } else if (cleaned.length === 11 && cleaned[0] === "0" && cleaned[1] !== "0") {
    candidate = "+91" + cleaned.slice(1);
  } else if (cleaned.length === 12 && cleaned.startsWith("91") && "6789".includes(cleaned[2])) {
    candidate = "+" + cleaned;
  } else {
    return null;
  }
  return E164.test(candidate) ? candidate : null;
}
