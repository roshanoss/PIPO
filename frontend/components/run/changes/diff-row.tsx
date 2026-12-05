"use client";

import { ArrowRight, CircleAlert, CircleCheck, CircleX, GitCompare } from "lucide-react";
import type { DiffItem, DiffKind, DiffVersion, RunBundle } from "@shared/schemas";
import { formatMetricName, formatShortDate } from "@/lib/format";
import { ValueCell } from "@/components/shared/value-cell";

const flags: Record<DiffKind, { label: string; icon: typeof CircleX; className: string }> = {
  tie_out_fail: { label: "Tie-out", icon: CircleX, className: "bg-error-bg text-error" },
  inconsistent: { label: "Inconsistent", icon: CircleAlert, className: "bg-warning-bg text-warning" },
  changed: { label: "Changed", icon: GitCompare, className: "bg-subtle text-ink-secondary" },
};

interface Props {
  diff: DiffItem;
  bundle: RunBundle;
}

export function DiffRow({ diff, bundle }: Props) {
  const label = formatMetricName(diff.metricName);
  const unit = bundle.metrics.find((m) => m.name === diff.metricName)?.unit ?? "";
  const review = bundle.reviewItems.find((item) => item.refId === diff.id);
  const flag = flags[diff.kind];
  const FlagIcon = flag.icon;
  const tieOut = diff.kind === "tie_out_fail";

  const versions = [...diff.versions].sort((a, b) =>
    filedAt(bundle, a).localeCompare(filedAt(bundle, b)),
  );
  const cell = (version: DiffVersion, index: number, superseded = false) => (
    <span key={`${diff.id}-${index}`} className="inline-flex items-center gap-1">
      <span className="font-mono text-[12px]/[16px] whitespace-nowrap text-ink-muted">
        {filingLabel(bundle, version)}
      </span>
      <ValueCell
        label={`${label} (${filingLabel(bundle, version)})`}
        value={version.value}
        unit={unit}
        source={version.source}
        needsReview={false}
        superseded={superseded}
      />
    </span>
  );

  return (
    <tr className={`border-t border-line-subtle align-top ${tieOut ? "bg-error-bg" : ""}`}>
      <td className={`px-4 py-3 ${tieOut ? "text-error" : "text-ink"}`}>{label}</td>
      <td className="px-4 py-3">
        <span
          className={`inline-flex items-center gap-1.5 rounded px-1.5 py-0.5 text-[12px]/[16px] font-medium whitespace-nowrap ${flag.className}`}
        >
          <FlagIcon className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden />
          {flag.label}
        </span>
      </td>
      <td className="px-3 py-2.5">
        {diff.kind === "changed" && versions.length >= 2 ? (
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {cell(versions[0], 0, true)}
            <ArrowRight className="h-4 w-4 text-ink-muted" strokeWidth={1.5} aria-label="changed to" />
            {cell(versions[versions.length - 1], versions.length - 1)}
          </span>
        ) : (
          <span className="flex flex-col items-start gap-1">{versions.map((v, index) => cell(v, index))}</span>
        )}
      </td>
      <td className="min-w-64 px-4 py-3 text-ink-secondary">{diff.note}</td>
      <td className="px-4 py-3 whitespace-nowrap">
        {review ? (
          review.status === "open" ? (
            <span className="inline-flex items-center gap-1.5 text-[13px]/[18px] text-warning">
              <CircleAlert className="h-4 w-4" strokeWidth={1.5} aria-hidden />
              In review
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 text-[13px]/[18px] text-success">
              <CircleCheck className="h-4 w-4" strokeWidth={1.5} aria-hidden />
              Resolved
            </span>
          )
        ) : (
          <span className="text-ink-muted">—</span>
        )}
      </td>
    </tr>
  );
}

function filedAt(bundle: RunBundle, version: DiffVersion): string {
  return bundle.filings.find((f) => f.id === version.filingId)?.filedAt ?? "";
}

function filingLabel(bundle: RunBundle, version: DiffVersion): string {
  const filing = bundle.filings.find((f) => f.id === version.filingId);
  if (!filing) return version.filingId;
  return `${filing.form} ${formatShortDate(filing.filedAt)}`;
}
