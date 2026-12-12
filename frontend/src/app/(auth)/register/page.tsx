"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import FormTextField from "@/components/FormTextField";
import { authRequest } from "@/lib/api";
import { registerSchema, type RegisterValues } from "@/lib/validation";

export default function RegisterPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({ resolver: zodResolver(registerSchema) });

  const onSubmit = async (values: RegisterValues) => {
    setError(null);
    try {
      // confirm_password is checked in the browser only; the backend does not need it.
      const { confirm_password: _unused, ...payload } = values;
      await authRequest("register", payload);
      router.replace("/dashboard");
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the account.");
    }
  };

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate>
      <Stack spacing={2.5}>
        <Typography variant="h6" fontWeight={700}>
          Create your account
        </Typography>
        {error && <Alert severity="error">{error}</Alert>}
        <FormTextField
          label="Your name"
          autoComplete="name"
          autoFocus
          registration={register("full_name")}
          error={errors.full_name}
        />
        <FormTextField
          label="Business name"
          autoComplete="organization"
          registration={register("business_name")}
          error={errors.business_name}
        />
        <FormTextField
          label="Email"
          type="email"
          autoComplete="email"
          registration={register("email")}
          error={errors.email}
        />
        <FormTextField
          label="Password"
          type="password"
          autoComplete="new-password"
          registration={register("password")}
          error={errors.password}
        />
        <FormTextField
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          registration={register("confirm_password")}
          error={errors.confirm_password}
        />
        <Button type="submit" variant="contained" size="large" disabled={isSubmitting}>
          {isSubmitting ? "Creating account..." : "Create account"}
        </Button>
        <Typography variant="body2" color="text.secondary" textAlign="center">
          Already have an account?{" "}
          <Link href="/login" style={{ color: "inherit", fontWeight: 600 }}>
            Sign in
          </Link>
        </Typography>
      </Stack>
    </form>
  );
}
