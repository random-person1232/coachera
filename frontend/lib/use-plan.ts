"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type Plan } from "@/lib/api";

const POLL_STATUSES = new Set(["outlining", "generating"]);

/** Fetch a plan and keep polling while the backend is generating. */
export function usePlan(planId: number | null) {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (planId === null) return;
    try {
      const next = await api.getPlan(planId);
      setPlan(next);
      setError(null);
      return next;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load plan");
    }
  }, [planId]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Whenever the latest snapshot is still generating, schedule another poll.
  useEffect(() => {
    if (!plan || !POLL_STATUSES.has(plan.status)) return;
    const t = setTimeout(refresh, 1600);
    return () => clearTimeout(t);
  }, [plan, refresh]);

  return { plan, error, refresh };
}
