"use client";

import type { Metric } from "@shared/schemas";
import { formatMetric } from "@/lib/format";
import {
  isSameSource,
  type SourceTarget,
  useSourceDrawer,
} from "./source-drawer-provider";

export function fromMetric(metric: Metric, label: string): SourceTarget {
  return {
    label,
    value: metric.value,
    unit: metric.unit,
    source: metric.source,
    needsReview: metric.status === "needs_review" || !metric.verified,
  };
}

interface Props extends SourceTarget {
  /** An older value replaced by a later filing: struck through, muted. */
  superseded?: boolean;
}

// Every displayed number goes through ValueCell: formatted by lib/format.ts,
// clickable, and opens its source passage in the drawer.
export function ValueCell({ superseded = false, ...props }: Props) {
  const { target, openSource } = useSourceDrawer();
  const formatted = formatMetric(props.value, props.unit);
  const isOpen = isSameSource(target, props);

  return (
    <button
      type="button"
      onClick={(event) => openSource(props, event.currentTarget)}
      aria-label={`${props.label} ${formatted}${
        props.needsReview ? ", needs review" : ""
      }${superseded ? ", superseded" : ""}, open source`}
      aria-expanded={isOpen}
      className={`group inline-flex items-center gap-1.5 rounded px-1.5 py-0.5 font-medium tabular-nums outline-none ${
        superseded ? "text-ink-muted line-through" : "text-ink"
      } transition-colors duration-150 ease-out focus-visible:ring-2 focus-visible:ring-focus ${
        isOpen ? "bg-selected" : props.needsReview ? "bg-warning-bg" : ""
      }`}
    >
      {props.needsReview && (
        <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-warning" aria-hidden />
      )}
      <span className="underline decoration-transparent decoration-1 underline-offset-4 transition-colors duration-150 group-hover:decoration-brand">
        {formatted}
      </span>
    </button>
  );
}
