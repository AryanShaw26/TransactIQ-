import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";
import { normalizeApiError } from "@/api/errors";
import type { components } from "@/api/schema";

export type Decision =
  components["schemas"]["AlertTransactionSummary"]["decision"];

export function useTransactions(
  params: {
    decision?: Decision[];
    category?: string;
    search?: string;
    from?: string;
    to?: string;
  },
  options?: { refetchInterval?: number | false },
) {
  return useInfiniteQuery({
    queryKey: ["transactions", params],
    queryFn: async ({ pageParam }) => {
      const { data, error } = await api.GET("/v1/transactions", {
        params: {
          query: {
            decision:
              params.decision && params.decision.length > 0
                ? params.decision
                : undefined,
            category: params.category || undefined,
            search: params.search || undefined,
            from: params.from || undefined,
            to: params.to || undefined,
            limit: 50,
            cursor: pageParam,
          },
        },
      });
      if (error) throw normalizeApiError(error);
      return data;
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    refetchInterval: options?.refetchInterval,
  });
}

export function useTransaction(txnId: string | null) {
  return useQuery({
    queryKey: ["transaction", txnId],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/transactions/{txn_id}", {
        params: { path: { txn_id: txnId! } },
      });
      if (error) throw normalizeApiError(error);
      return data;
    },
    enabled: Boolean(txnId),
  });
}
