import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/client";
import { normalizeApiError } from "@/api/errors";
import type { components } from "@/api/schema";

export function useCompanySettings(enabled = true) {
  return useQuery({
    queryKey: ["company", "settings"],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/company/settings");
      if (error) throw normalizeApiError(error);
      return data;
    },
    enabled,
  });
}

export function useUpdateCompanySettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      body: components["schemas"]["UpdateCompanySettingsRequest"],
    ) => {
      const { data, error } = await api.PATCH("/v1/company/settings", { body });
      if (error) throw normalizeApiError(error);
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(["company", "settings"], data);
    },
  });
}

export function useCompanyLicense(enabled = true) {
  return useQuery({
    queryKey: ["company", "license"],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/company/license");
      if (error) throw normalizeApiError(error);
      return data;
    },
    enabled,
  });
}
