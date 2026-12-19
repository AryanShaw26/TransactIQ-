import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";
import { normalizeApiError } from "@/api/errors";
import type { components } from "@/api/schema";

export type Window = components["schemas"]["AnalyticsSummaryOut"]["window"];

export function useSummary(window: Window = "24h") {
  return useQuery({
    queryKey: ["analytics", "summary", window],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/analytics/summary", {
        params: { query: { window } },
      });
      if (error) throw normalizeApiError(error);
      return data;
    },
  });
}

export function useTimeseries(window: Window = "24h") {
  return useQuery({
    queryKey: ["analytics", "timeseries", window],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/analytics/timeseries", {
        params: { query: { window } },
      });
      if (error) throw normalizeApiError(error);
      return data;
    },
  });
}

export function useByCategory(window: Window = "7d") {
  return useQuery({
    queryKey: ["analytics", "by-category", window],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/analytics/by-category", {
        params: { query: { window } },
      });
      if (error) throw normalizeApiError(error);
      return data;
    },
  });
}

export function useTopRisk(
  entity: "employee" | "vendor",
  window: Window = "7d",
) {
  return useQuery({
    queryKey: ["analytics", "top-risk", entity, window],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/analytics/top-risk", {
        params: { query: { entity, window } },
      });
      if (error) throw normalizeApiError(error);
      return data;
    },
  });
}

export function useSystemStats(options?: { refetchInterval?: number | false }) {
  return useQuery({
    queryKey: ["system", "stats"],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/system/stats");
      if (error) throw normalizeApiError(error);
      return data;
    },
    refetchInterval: options?.refetchInterval,
  });
}
