import { z } from "zod";

/** Form validation. Mirrors the backend rules; the backend remains the final authority. */

export const loginSchema = z.object({
  email: z.string().trim().min(1, "Enter your email").email("Enter a valid email address"),
  password: z.string().min(1, "Enter your password").max(128, "Password is too long"),
});

export const registerSchema = z
  .object({
    full_name: z.string().trim().min(1, "Enter your name").max(100, "Name is too long"),
    business_name: z.string().trim().min(1, "Enter your business name").max(150, "Name is too long"),
    email: z.string().trim().min(1, "Enter your email").email("Enter a valid email address"),
    password: z
      .string()
      .min(8, "Use at least 8 characters")
      .max(128, "Password is too long"),
    confirm_password: z.string(),
  })
  .refine((v) => v.password === v.confirm_password, {
    path: ["confirm_password"],
    message: "Passwords do not match",
  });

export type LoginValues = z.infer<typeof loginSchema>;
export type RegisterValues = z.infer<typeof registerSchema>;
