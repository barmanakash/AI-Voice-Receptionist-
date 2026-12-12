import { describe, expect, it } from "vitest";
import { detailToMessage } from "@/lib/api";
import { loginSchema, registerSchema } from "@/lib/validation";

const validRegister = {
  full_name: "Asha Rao",
  business_name: "Acme Clinic",
  email: "owner@acme.com",
  password: "Password123",
  confirm_password: "Password123",
};

describe("loginSchema", () => {
  it("accepts a valid login", () => {
    expect(loginSchema.safeParse({ email: "a@b.com", password: "x" }).success).toBe(true);
  });

  it("rejects an invalid email and an empty password", () => {
    const result = loginSchema.safeParse({ email: "not-an-email", password: "" });
    expect(result.success).toBe(false);
  });
});

describe("registerSchema", () => {
  it("accepts a valid registration", () => {
    expect(registerSchema.safeParse(validRegister).success).toBe(true);
  });

  it("rejects a short password", () => {
    const result = registerSchema.safeParse({ ...validRegister, password: "short", confirm_password: "short" });
    expect(result.success).toBe(false);
  });

  it("rejects mismatched passwords and reports it on the confirm field", () => {
    const result = registerSchema.safeParse({ ...validRegister, confirm_password: "Different123" });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.issues[0].path).toEqual(["confirm_password"]);
    }
  });

  it("rejects empty names", () => {
    expect(registerSchema.safeParse({ ...validRegister, full_name: "  " }).success).toBe(false);
    expect(registerSchema.safeParse({ ...validRegister, business_name: "" }).success).toBe(false);
  });
});

describe("detailToMessage", () => {
  it("passes through a plain string", () => {
    expect(detailToMessage("Invalid email or password")).toBe("Invalid email or password");
  });

  it("joins FastAPI validation errors", () => {
    const detail = [{ msg: "value is not a valid email address" }, { msg: "Field required" }];
    expect(detailToMessage(detail)).toBe("value is not a valid email address; Field required");
  });

  it("describes a blocked receptionist activation", () => {
    const detail = { message: "Finish setting up", missing: ["services", "operating_hours"] };
    expect(detailToMessage(detail)).toBe("Finish setting up (missing: services, operating_hours)");
  });

  it("falls back to a generic message", () => {
    expect(detailToMessage(undefined)).toMatch(/something went wrong/i);
  });
});
