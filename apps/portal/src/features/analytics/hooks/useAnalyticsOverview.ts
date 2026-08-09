import { useEffect, useState } from "react";

import { getAnalyticsOverview, type AnalyticsQuery } from "@/lib/api/analytics";
import type { AnalyticsOverview } from "@/lib/api/types";

export function useAnalyticsOverview(query: AnalyticsQuery) {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    getAnalyticsOverview(query)
      .then((response) => {
        if (!cancelled) {
          setOverview(response);
        }
      })
      .catch((requestError) => {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Analytics gagal dimuat.");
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
  }, [query]);

  return { error, loading, overview };
}
