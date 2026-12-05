"use client";

import { formatDate, formatPeriod } from "@/lib/format";
import { useRunBundle } from "@/lib/queries";
import { StatusBadge } from "@/components/shared/status-badge";
import { fromMetric, ValueCell } from "@/components/shared/value-cell";

// Temporary view of the fixture's extracted metrics until the Valuation
// screen lands (unit 04).

function metricLabel(name: string): string {
  const words = name.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

interface Props {
  runId: string;
}

export function MetricsTable({ runId }: Props) {
  const { data } = useRunBundle(runId);
  if (!data) return null;

  const filingsById = new Map(data.filings.map((f) => [f.id, f]));

  return (
    <section aria-labelledby="metrics-title">
      <div className="flex items-baseline justify-between">
        <h2 id="metrics-title" className="text-[18px]/[26px] font-medium text-ink">
          Extracted metrics
        </h2>
        <p className="text-[14px]/[20px] text-ink-muted">
          <span className="tabular-nums">{data.metrics.length}</span> metrics,
          each traced to a filing passage
        </p>
      </div>

      <div className="mt-4 overflow-hidden rounded-xl border border-line">
        <table className="w-full text-[14px]/[20px] [&_td:not(:first-child)]:whitespace-nowrap">
          <thead className="bg-subtle text-left text-[12px]/[16px] text-ink-muted">
            <tr>
              <th scope="col" className="h-9 px-4 font-medium">Metric</th>
              <th scope="col" className="h-9 px-4 font-medium">Period</th>
              <th scope="col" className="h-9 px-4 font-medium">Source</th>
              <th scope="col" className="h-9 px-4 font-medium">Status</th>
              <th scope="col" className="h-9 px-4 text-right font-medium">Value</th>
            </tr>
          </thead>
          <tbody>
            {data.metrics.map((metric) => {
              const filing = filingsById.get(metric.source.filingId);
              return (
                <tr
                  key={metric.id}
                  className="h-11 border-t border-line-subtle transition-colors duration-150 ease-out hover:bg-hover"
                >
                  <td className="px-4 text-ink">{metricLabel(metric.name)}</td>
                  <td className="px-4 text-ink-muted">{formatPeriod(metric.period)}</td>
                  <td className="px-4 text-ink-muted">
                    {filing ? (
                      <>
                        <span className="font-mono text-[12px]/[16px] text-ink-secondary">
                          {filing.form}
                        </span>
                        <span className="ml-2">{formatDate(filing.filedAt)}</span>
                      </>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-4">
                    <StatusBadge metric={metric} />
                  </td>
                  <td className="px-3 text-right">
                    <ValueCell {...fromMetric(metric, metricLabel(metric.name))} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
