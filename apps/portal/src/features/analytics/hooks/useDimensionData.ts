import { useEffect, useState } from "react";

import {
  getAnalyticsBreakdown,
  getAnalyticsSources,
  type AnalyticsQuery,
} from "@/lib/api/analytics";
import type { AnalyticsBreakdownResponse, AnalyticsSourcesResponse } from "@/lib/api/types";

export type DimensionKind = "topics" | "entities" | "locations" | "sources";

type DimensionData = AnalyticsBreakdownResponse | AnalyticsSourcesResponse;

export function useDimensionData({
  kind,
  page,
  pageSize,
  query,
}: {
  kind: DimensionKind | null;
  page: number;
  pageSize: number;
  query: AnalyticsQuery;
}) {
  const [data, setData] = useState<DimensionData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!kind) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    const request =
      kind === "sources"
        ? getAnalyticsSources(query, { page, pageSize })
        : getAnalyticsBreakdown(kind, query, { page, pageSize });

    request
      .then((response) => {
        if (!cancelled) {
          setData(response);
        }
      })
      .catch((requestError) => {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Data detail gagal dimuat.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [kind, page, pageSize, query]);

  return { data, error, loading };
}
