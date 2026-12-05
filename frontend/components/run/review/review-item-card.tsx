"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReviewItem, ReviewKind, RunBundle } from "@shared/schemas";
import { formatMetricName } from "@/lib/format";
import { fromMetric, ValueCell } from "@/components/shared/value-cell";

const kindLabels: Record<ReviewKind, string> = {
  metric: "Metric",
  peer: "Peer",
  diff: "Change",
};

interface Props {
  item: ReviewItem;
  bundle: RunBundle;
  onResolve: () => void;
  isResolving: boolean;
}

export function ReviewItemCard({ item, bundle, onResolve, isResolving }: Props) {
  return (
    <li className="flex items-start gap-4 rounded-xl border border-line bg-surface p-4">
      <div className="min-w-0 flex-1">
        <span className="rounded bg-subtle px-1.5 py-0.5 text-[12px]/[16px] text-ink-secondary">
          {kindLabels[item.kind]}
        </span>
        <p className="mt-2 text-[15px]/[22px] text-ink">{item.reason}</p>
        <div className="mt-3">
          <Subject item={item} bundle={bundle} />
        </div>
      </div>
      <button
        type="button"
        onClick={onResolve}
        disabled={isResolving}
        className="h-9 shrink-0 rounded-lg border border-line px-3 text-[14px]/[20px] text-ink outline-none transition-colors duration-150 hover:bg-hover focus-visible:ring-2 focus-visible:ring-focus disabled:cursor-wait disabled:text-ink-muted"
      >
        {isResolving ? "Resolving…" : "Mark resolved"}
      </button>
    </li>
  );
}

function Subject({ item, bundle }: { item: ReviewItem; bundle: RunBundle }) {
  const pathname = usePathname();

  if (item.kind === "peer") {
    const peer = bundle.peers.find((p) => p.id === item.refId);
    return (
      <p className="text-[14px]/[20px] text-ink-muted">
        {peer?.company ?? item.refId} ·{" "}
        <Link
          href={`${pathname}?tab=peers`}
          className="rounded text-brand outline-none hover:underline hover:underline-offset-4 focus-visible:ring-2 focus-visible:ring-focus"
        >
          Decide in Peers
        </Link>
      </p>
    );
  }

  if (item.kind === "metric") {
    const metric = bundle.metrics.find((m) => m.id === item.refId);
    if (!metric) return <Missing refId={item.refId} />;
    const label = formatMetricName(metric.name);
    const conflict = bundle.diffItems.find(
      (d) => d.metricName === metric.name && d.kind !== "changed",
    );
    return (
      <div className="space-y-2">
        <Line label={`${label} · ${metric.period}`}>
          <ValueCell {...fromMetric(metric, label)} />
        </Line>
        {conflict && <Versions diffId={conflict.id} bundle={bundle} />}
      </div>
    );
  }

  return <Versions diffId={item.refId} bundle={bundle} />;
}

function Versions({ diffId, bundle }: { diffId: string; bundle: RunBundle }) {
  const diff = bundle.diffItems.find((d) => d.id === diffId);
  if (!diff) return <Missing refId={diffId} />;
  const label = formatMetricName(diff.metricName);
  const unit = bundle.metrics.find((m) => m.name === diff.metricName)?.unit ?? "";

  return (
    <Line label={`${label} across filings`}>
      <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {diff.versions.map((version, index) => {
          const filing = bundle.filings.find((f) => f.id === version.filingId);
          return (
            <span key={`${version.filingId}-${index}`} className="inline-flex items-center gap-1">
              <span className="font-mono text-[12px]/[16px] text-ink-muted">
                {filing?.form ?? version.filingId}
              </span>
              <ValueCell
                label={`${label} (${filing?.form ?? version.filingId})`}
                value={version.value}
                unit={unit}
                source={version.source}
                needsReview={false}
              />
            </span>
          );
        })}
      </span>
    </Line>
  );
}

function Line({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px]/[20px]">
      <span className="text-ink-muted">{label}</span>
      {children}
    </div>
  );
}

function Missing({ refId }: { refId: string }) {
  return (
    <p className="font-mono text-[12px]/[16px] text-ink-muted">
      {refId} (not in this run&rsquo;s data)
    </p>
  );
}
