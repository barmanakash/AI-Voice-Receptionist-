"use client";

import TextField, { type TextFieldProps } from "@mui/material/TextField";
import type { FieldError, UseFormRegisterReturn } from "react-hook-form";

type Props = Omit<TextFieldProps, "error" | "helperText" | "name" | "onChange" | "onBlur"> & {
  registration: UseFormRegisterReturn;
  error?: FieldError;
};

/** MUI TextField wired to react-hook-form (the ref must go to the real <input>). */
export default function FormTextField({ registration, error, ...props }: Props) {
  const { ref, ...rest } = registration;
  return (
    <TextField
      {...props}
      {...rest}
      inputRef={ref}
      error={Boolean(error)}
      helperText={error?.message}
      fullWidth
    />
  );
}
