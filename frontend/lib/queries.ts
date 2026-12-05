"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { PeerDecision } from "@shared/schemas";
import {
  createRun,
  decidePeer,
  exportRun,
  getPassage,
  getRunBundle,
  resolveReviewItem,
} from "@/lib/api";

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

export function useResolveReviewItem(runId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: resolveReviewItem,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: runQueryKey(runId) }),
  });
}

export function useExportRun(runId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => exportRun(runId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: runQueryKey(runId) }),
  });
}

export interface PeerDecisionInput {
  peerId: string;
  decision: Exclude<PeerDecision, "proposed">;
  reason?: string;
}

export function useDecidePeer(runId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ peerId, decision, reason }: PeerDecisionInput) =>
      decidePeer(peerId, decision, reason),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: runQueryKey(runId) }),
  });
}

export function useCreateRun() {
  return useMutation({ mutationFn: createRun });
}
