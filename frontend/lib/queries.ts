"use client";

import { useQuery } from "@tanstack/react-query";
import { getRunBundle } from "@/lib/api";

export function runQueryKey(runId: string) {
  return ["run", runId] as const;
}

export function useRunBundle(runId: string) {
  return useQuery({
    queryKey: runQueryKey(runId),
    queryFn: () => getRunBundle(runId),
  });
}
