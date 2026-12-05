"use client";

import { CircleAlert, History, Radio } from "lucide-react";
import type { Stage } from "@shared/schemas";
import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, subscribeRun } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { runQueryKey, useRunBundle } from "@/lib/queries";

const stageLabels: Record<Stage, string> = {
  created: "Created",
  ingesting: "Reading filings",
  peers_proposed: "Peers proposed",
  extracting: "Extracting",
  valued: "Valued",
  diffed: "Changes found",
  review: "In review",
  export_ready: "Ready to export",
  exported: "Exported",
};

interface Props {
  runId: string;
}

export function RunHeader({ runId }: Props) {
  const { data, error, isPending } = useRunBundle(runId);
  const client = useQueryClient();
  const [latest, setLatest] = useState<{ runId: string; message: string }>();
  useEffect(() => subscribeRun(runId,
    (message) => setLatest({ runId, message }),
    () => { void client.invalidateQueries({ queryKey: runQueryKey(runId) }); },
  ), [client, runId]);

  if (!data && (error instanceof ApiError && error.message === "run not ready" || isPending && latest?.runId === runId)) {
    return <p role="status" className="px-8 pt-8 pb-6 text-ink-secondary">{latest?.runId === runId ? latest.message : "Preparing run…"}</p>;
  }
  if (isPending) return <RunHeaderSkeleton />;
  if (error) return <RunError error={error} />;

  const { run, filings } = data;
  const companyFilings = filings.filter((f) => f.cik === run.cik).length;
  const ModeIcon = run.mode === "backtest" ? History : Radio;

  return (
    <header className="flex items-end justify-between gap-8 rounded-t-2xl border-t-4 border-brand bg-linear-to-r from-info-bg via-surface to-surface px-8 pt-7 pb-6">
      <div className="min-w-0">
        <p className="font-mono text-[12px]/[16px] text-ink-muted">{run.id}</p>
        <h1 className="mt-2 font-display text-[40px]/[48px] tracking-[-0.01em] text-ink">
          {run.company}
        </h1>
        <dl className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1 text-[14px]/[20px]">
          <Meta label="CIK">
            <span className="font-mono tabular-nums">{run.cik}</span>
          </Meta>
          <Meta label="As of">{formatDate(run.asOf)}</Meta>
          <Meta label="Filings">
            <span className="tabular-nums">{companyFilings}</span>
          </Meta>
        </dl>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        <span className="inline-flex h-7 items-center gap-1.5 rounded-full border border-line px-3 text-[12px]/[16px] text-ink-secondary">
          <ModeIcon className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden />
          {run.mode === "backtest" ? "Backtest" : "Live"}
        </span>
        <span className="inline-flex h-7 items-center gap-2 rounded-full bg-subtle px-3 text-[12px]/[16px] font-medium text-ink">
          <span className="relative flex h-2 w-2" aria-hidden>
            <span className="absolute inset-0 rounded-full bg-brand shadow-glow motion-safe:animate-pulse" />
          </span>
          {stageLabels[run.stage]}
        </span>
      </div>
    </header>
  );
}

interface MetaProps {
  label: string;
  children: React.ReactNode;
}

function Meta({ label, children }: MetaProps) {
  return (
    <div className="flex items-baseline gap-1.5">
      <dt className="text-ink-muted">{label}</dt>
      <dd className="text-ink-secondary">{children}</dd>
    </div>
  );
}

function RunError({ error }: { error: Error }) {
  const message =
    error instanceof ApiError ? error.message : "Something went wrong";
  return (
    <div className="px-8 pt-8 pb-6">
      <div
        role="alert"
        className="flex items-center gap-2 rounded-lg bg-error-bg px-4 py-3 text-[14px]/[20px] text-error"
      >
        <CircleAlert className="h-4 w-4 shrink-0" strokeWidth={1.5} />
        {message}
      </div>
    </div>
  );
}

export function RunHeaderSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading run" className="px-8 pt-8 pb-6">
      <div className="h-4 w-20 rounded bg-subtle" />
      <div className="mt-3 h-11 w-96 rounded-lg bg-subtle" />
      <div className="mt-4 h-5 w-72 rounded bg-subtle" />
    </div>
  );
}
