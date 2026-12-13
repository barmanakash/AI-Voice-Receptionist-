"use client";

import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import Button from "@mui/material/Button";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import FormTextField from "@/components/FormTextField";
import { useBusinessSave, useBusinessTypes } from "@/lib/hooks";
import { profileSchema, type ProfileValues } from "@/lib/profileSchema";
import { toE164 } from "@/lib/setupValidation";
import type { Business } from "@/lib/types";

const TIMEZONES = [
  "Asia/Kolkata",
  "Asia/Dubai",
  "Asia/Singapore",
  "Asia/Kathmandu",
  "Asia/Dhaka",
  "Europe/London",
  "America/New_York",
  "UTC",
];

type Props = { business: Business; onSaved?: () => void; submitLabel?: string };

export default function ProfileForm({ business, onSaved, submitLabel = "Save and continue" }: Props) {
  const types = useBusinessTypes();
  const save = useBusinessSave<unknown>("/business/profile", onSaved);

  const {
    register,
    control,
    handleSubmit,
    formState: { errors },
  } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      category: business.category ?? "",
      name: business.name,
      description: business.description,
      line1: business.address.line1,
      line2: business.address.line2,
      city: business.address.city,
      state: business.address.state,
      postal_code: business.address.postal_code,
      phone: business.contact.phone ?? "",
      email: business.contact.email ?? "",
      website: business.contact.website ?? "",
      timezone: business.timezone,
    },
  });

  const timezones = TIMEZONES.includes(business.timezone) ? TIMEZONES : [business.timezone, ...TIMEZONES];

  const onSubmit = (v: ProfileValues) =>
    save.mutate({
      category: v.category,
      name: v.name,
      description: v.description,
      address: {
        line1: v.line1,
        line2: v.line2,
        city: v.city,
        state: v.state,
        postal_code: v.postal_code,
        country: business.address.country || "India",
      },
      contact: {
        phone: toE164(v.phone),
        email: v.email || null,
        website: v.website || null,
      },
      timezone: v.timezone,
    });

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate>
      <Stack spacing={2.5}>
        <Controller
          name="category"
          control={control}
          render={({ field }) => (
            <TextField
              {...field}
              select
              fullWidth
              label="Business category"
              error={Boolean(errors.category)}
              helperText={errors.category?.message ?? "This sets sensible defaults for your receptionist."}
            >
              {(types.data ?? []).map((t) => (
                <MenuItem key={t.key} value={t.key}>
                  {t.label}
                </MenuItem>
              ))}
            </TextField>
          )}
        />
        <FormTextField label="Business name" registration={register("name")} error={errors.name} />
        <FormTextField
          label="What does your business do? (optional)"
          multiline
          minRows={2}
          registration={register("description")}
          error={errors.description}
        />

        <Typography variant="subtitle2">Address</Typography>
        <FormTextField label="Street address" registration={register("line1")} error={errors.line1} />
        <FormTextField label="Address line 2 (optional)" registration={register("line2")} error={errors.line2} />
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          <FormTextField label="City" registration={register("city")} error={errors.city} />
          <FormTextField label="State" registration={register("state")} error={errors.state} />
          <FormTextField label="PIN code" registration={register("postal_code")} error={errors.postal_code} />
        </Stack>

        <Typography variant="subtitle2">Contact</Typography>
        <FormTextField
          label="Business phone"
          autoComplete="tel"
          registration={register("phone")}
          error={errors.phone}
          placeholder="9876543210 or +919876543210"
        />
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          <FormTextField label="Email (optional)" type="email" registration={register("email")} error={errors.email} />
          <FormTextField
            label="Website (optional)"
            placeholder="https://"
            registration={register("website")}
            error={errors.website}
          />
        </Stack>

        <Controller
          name="timezone"
          control={control}
          render={({ field }) => (
            <TextField
              {...field}
              select
              fullWidth
              label="Timezone"
              helperText="Used for opening hours and appointment times."
            >
              {timezones.map((tz) => (
                <MenuItem key={tz} value={tz}>
                  {tz}
                </MenuItem>
              ))}
            </TextField>
          )}
        />

        <Button type="submit" variant="contained" disabled={save.isPending} sx={{ alignSelf: "flex-start" }}>
          {save.isPending ? "Saving..." : submitLabel}
        </Button>
      </Stack>
    </form>
  );
}
