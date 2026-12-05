"use client";

import { useQuery } from "@tanstack/react-query";
import { getPassage, getRunBundle } from "@/lib/api";

export function runQueryKey(runId: string) {
  return ["run", runId] as const;
}

export function useRunBundle(runId: string) {
  return useQuery({
    queryKey: runQueryKey(runId),
    queryFn: () => getRunBundle(runId),
  });
}

export function passageQueryKey(passageId: string) {
  return ["passage", passageId] as const;
}

export function usePassage(passageId: string | undefined) {
  return useQuery({
    queryKey: passageQueryKey(passageId ?? ""),
    queryFn: () => getPassage(passageId as string),
    enabled: Boolean(passageId),
  });
}
