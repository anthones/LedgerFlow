"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

// Periodically re-fetches server components while work is in flight.
export function AutoRefresh({ intervalMs = 3000 }: { intervalMs?: number }) {
  const router = useRouter();
  useEffect(() => {
    const id = setInterval(() => router.refresh(), intervalMs);
    return () => clearInterval(id);
  }, [router, intervalMs]);
  return null;
}
