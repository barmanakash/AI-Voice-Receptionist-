/** Response shapes of the backend endpoints used so far (see backend/app/modules/*/schemas.py). */

export type Me = {
  user: { id: string; email: string; full_name: string };
  organization: { id: string; name: string };
  role: string;
  permissions: string[];
};

export type OnboardingStep = {
  key: string;
  title: string;
  status: "complete" | "skipped" | "pending";
};

export type Onboarding = {
  steps: OnboardingStep[];
  completed: number;
  total: number;
  percent: number;
  next_step: string | null;
  is_complete: boolean;
};
