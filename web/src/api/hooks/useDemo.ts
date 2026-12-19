import { useMutation } from "@tanstack/react-query";

import { api } from "@/api/client";
import { normalizeApiError } from "@/api/errors";
import type { components } from "@/api/schema";

export type AttackType = "split" | "duplicate" | "travel" | "burst";

export function useTriggerAttack() {
  return useMutation({
    mutationFn: async (type: AttackType) => {
      const { data, error } = await api.POST("/v1/demo/attack", {
        params: { query: { type } },
      });
      if (error) throw normalizeApiError(error);
      return data;
    },
  });
}

export function useControlStream() {
  return useMutation({
    mutationFn: async (body: components["schemas"]["DemoStreamRequest"]) => {
      const { data, error } = await api.POST("/v1/demo/stream", { body });
      if (error) throw normalizeApiError(error);
      return data;
    },
  });
}
