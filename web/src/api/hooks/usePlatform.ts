import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/client";
import { normalizeApiError } from "@/api/errors";

export function usePlatformCompanies() {
  return useQuery({
    queryKey: ["platform", "companies"],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/platform/companies");
      if (error) throw normalizeApiError(error);
      return data;
    },
  });
}

export function usePlatformLicenses() {
  return useQuery({
    queryKey: ["platform", "licenses"],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/platform/licenses");
      if (error) throw normalizeApiError(error);
      return data;
    },
  });
}

export function useRevokeLicense() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      companyId,
      note,
    }: {
      companyId: string;
      note?: string;
    }) => {
      const { data, error } = await api.POST(
        "/v1/platform/companies/{company_id}/license/revoke",
        {
          params: { path: { company_id: companyId } },
          body: note ? { note } : undefined,
        },
      );
      if (error) throw normalizeApiError(error);
      return data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["platform"] });
    },
  });
}

export function useReactivateLicense() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (companyId: string) => {
      const { data, error } = await api.POST(
        "/v1/platform/companies/{company_id}/license/reactivate",
        {
          params: { path: { company_id: companyId } },
        },
      );
      if (error) throw normalizeApiError(error);
      return data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["platform"] });
    },
  });
}
