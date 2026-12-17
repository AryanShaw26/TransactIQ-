import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
} from "@tanstack/react-query";

import { api } from "@/api/client";
import { normalizeApiError } from "@/api/errors";
import type { components } from "@/api/schema";

export type AlertOut = components["schemas"]["AlertOut"];
export type AlertListResponse = components["schemas"]["AlertListResponse"];
export type AlertStatus = components["schemas"]["AlertOut"]["status"];
export type Severity = components["schemas"]["AlertOut"]["severity"];

export function useAlerts(params: {
  status?: AlertStatus;
  severity?: Severity;
}) {
  return useInfiniteQuery({
    queryKey: ["alerts", params],
    queryFn: async ({ pageParam }) => {
      const { data, error } = await api.GET("/v1/alerts", {
        params: {
          query: {
            status: params.status || undefined,
            severity: params.severity || undefined,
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
  });
}

export function useAlert(alertId: number | null) {
  return useQuery({
    queryKey: ["alert", alertId],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/alerts/{alert_id}", {
        params: { path: { alert_id: alertId! } },
      });
      if (error) throw normalizeApiError(error);
      return data;
    },
    enabled: alertId !== null,
  });
}

export function useReviewAlert() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      alertId,
      status,
      note,
    }: {
      alertId: number;
      status: AlertStatus;
      note?: string;
    }) => {
      const { data, error } = await api.PATCH("/v1/alerts/{alert_id}", {
        params: { path: { alert_id: alertId } },
        body: { status, note: note || null },
      });
      if (error) throw normalizeApiError(error);
      return data;
    },
    onMutate: async ({ alertId, status, note }) => {
      await queryClient.cancelQueries({ queryKey: ["alerts"] });
      const snapshots = queryClient.getQueriesData<
        InfiniteData<AlertListResponse>
      >({ queryKey: ["alerts"] });

      for (const [key, old] of snapshots) {
        if (!old) continue;
        const filterStatus = (key[1] as { status?: AlertStatus } | undefined)
          ?.status;
        queryClient.setQueryData<InfiniteData<AlertListResponse>>(key, {
          ...old,
          pages: old.pages.map((page) => ({
            ...page,
            items: page.items
              .map((item) =>
                item.alert_id === alertId
                  ? {
                      ...item,
                      status,
                      note: note ?? item.note,
                      resolved_at: new Date().toISOString(),
                    }
                  : item,
              )
              .filter((item) => !filterStatus || item.status === filterStatus),
          })),
        });
      }
      return { snapshots };
    },
    onError: (_err, _vars, ctx) => {
      if (!ctx?.snapshots) return;
      for (const [key, data] of ctx.snapshots) {
        queryClient.setQueryData(key, data);
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["alerts"] });
      queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
  });
}
