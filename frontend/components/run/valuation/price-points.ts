import type { Filing, RunBundle, Source } from "@shared/schemas";

// Selects (never computes) the filed price-range points per filing from the
// run's metrics and diff items, so the chart can plot what was extracted.

export interface PricePoint {
  value: number;
  source: Source;
  needsReview: boolean;
}

export interface FiledRange {
  filing: Filing;
  low?: PricePoint;
  high?: PricePoint;
}

type End = "low" | "high";

const endByName: Record<string, End> = {
  price_range_low: "low",
  price_range_high: "high",
};

export function filedRanges(bundle: RunBundle): FiledRange[] {
  const byFiling = new Map<string, FiledRange>();

  const add = (filingId: string, end: End, point: PricePoint) => {
    const filing = bundle.filings.find((f) => f.id === filingId);
    if (!filing) return;
    const range = byFiling.get(filingId) ?? { filing };
    range[end] ??= point; // first one wins: metrics are added before diff versions
    byFiling.set(filingId, range);
  };

  for (const metric of bundle.metrics) {
    const end = endByName[metric.name];
    if (!end || metric.entity !== bundle.run.company) continue;
    add(metric.source.filingId, end, {
      value: metric.value,
      source: metric.source,
      needsReview: metric.status === "needs_review" || !metric.verified,
    });
  }

  for (const item of bundle.diffItems) {
    const end = endByName[item.metricName];
    if (!end) continue;
    for (const version of item.versions) {
      add(version.filingId, end, {
        value: version.value,
        source: version.source,
        needsReview: false,
      });
    }
  }

  return [...byFiling.values()].sort((a, b) =>
    a.filing.filedAt.localeCompare(b.filing.filedAt),
  );
}
