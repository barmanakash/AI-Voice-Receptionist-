"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useToast } from "@/components/ToastProvider";
import { api } from "@/lib/api";
import type { Analytics, Business, BusinessType, Me, Onboarding } from "@/lib/types";

/** Shared data hooks. Query keys: ["me"], ["business"], ["onboarding"], ["business-types"]. */

export const useMe = () => useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/auth/me") });

export const useBusiness = () =>
  useQuery({ queryKey: ["business"], queryFn: () => api<Business>("/business") });

export const useOnboarding = () =>
  useQuery({ queryKey: ["onboarding"], queryFn: () => api<Onboarding>("/business/onboarding") });

/** Dashboard figures for the last `days` days. Pass enabled=false when the role cannot read them. */
export const useAnalytics = (days: number, enabled = true) =>
  useQuery({
    queryKey: ["analytics", days],
    queryFn: () => api<Analytics>(`/analytics/overview?days=${days}`),
    enabled,
  });

export const useBusinessTypes = () =>
  useQuery({
    queryKey: ["business-types"],
    queryFn: () => api<BusinessType[]>("/business/types"),
    staleTime: Infinity,
  });

/** true / false once the user is loaded, undefined while loading. */
export function useCan(permission: string): boolean | undefined {
  const { data } = useMe();
  return data ? data.permissions.includes(permission) : undefined;
}

/** PUT a section of the business profile, refresh the cached business and setup progress. */
export function useBusinessSave<T>(path: string, onSaved?: () => void) {
  const queryClient = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: (body: T) => api<Business>(path, { method: "PUT", json: body }),
    onSuccess: (business) => {
      queryClient.setQueryData(["business"], business);
      queryClient.invalidateQueries({ queryKey: ["onboarding"] });
      toast.success("Saved");
      onSaved?.();
    },
    onError: (error: Error) => toast.error(error.message),
  });
}
