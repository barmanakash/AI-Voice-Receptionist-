import { z } from "zod";
import { isValidE164, toE164 } from "@/lib/setupValidation";

const phoneField = z
  .string()
  .trim()
  .refine((v) => isValidE164(toE164(v)), "Enter a valid phone number, e.g. 9876543210 or +919876543210");

/** Business profile form. line1, city and phone are required because setup needs them. */
export const profileSchema = z.object({
  category: z.string().min(1, "Choose a category"),
  name: z.string().trim().min(1, "Enter your business name").max(150, "Name is too long"),
  description: z.string().max(2000, "Keep the description under 2000 characters"),
  line1: z.string().trim().min(1, "Enter the street address").max(200, "Too long"),
  line2: z.string().max(200, "Too long"),
  city: z.string().trim().min(1, "Enter the city").max(100, "Too long"),
  state: z.string().max(100, "Too long"),
  postal_code: z.string().max(12, "Too long"),
  phone: z.string().trim().min(1, "Enter a phone number").pipe(phoneField),
  email: z
    .string()
    .trim()
    .refine((v) => v === "" || z.string().email().safeParse(v).success, "Enter a valid email address"),
  website: z
    .string()
    .trim()
    .max(200, "Too long")
    .refine((v) => v === "" || /^https?:\/\//.test(v), "Start with http:// or https://"),
  timezone: z.string().min(1, "Choose a timezone"),
});

export type ProfileValues = z.infer<typeof profileSchema>;

/** Receptionist settings form. FAQs are edited separately. */
export const receptionistSchema = z.object({
  name: z.string().trim().min(1, "Enter a name").max(60, "Name is too long"),
  language: z.enum(["auto", "en", "hi"]),
  personality: z.enum(["professional", "friendly", "formal", "helpful", "conversational"]),
  speaking_style: z.string().max(300, "Keep it under 300 characters"),
  welcome_message: z.string().max(500, "Keep it under 500 characters"),
  escalation_instructions: z.string().max(1500, "Keep it under 1500 characters"),
  fallback_response: z.string().max(500, "Keep it under 500 characters"),
  max_minutes: z
    .string()
    .trim()
    .refine((v) => /^\d+$/.test(v) && Number(v) >= 1 && Number(v) <= 60, "Enter 1 to 60 minutes"),
  transfer_phone: z
    .string()
    .trim()
    .refine((v) => v === "" || isValidE164(toE164(v)), "Enter a valid phone number or leave empty"),
});

export type ReceptionistValues = z.infer<typeof receptionistSchema>;
