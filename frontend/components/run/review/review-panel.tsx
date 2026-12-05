"use client";

import { CircleCheck } from "lucide-react";
import { formatDate } from "@/lib/format";
import { useResolveReviewItem, useRunBundle } from "@/lib/queries";
import { ExportBar } from "./export-bar";
import { ReviewItemCard } from "./review-item-card";

interface Props {
  runId: string;
}

export function ReviewPanel({ runId }: Props) {
  const { data } = useRunBundle(runId);
  const resolve = useResolveReviewItem(runId);
  if (!data) return null;

  const open = data.reviewItems.filter((item) => item.status === "open");
  const resolved = data.reviewItems.filter((item) => item.status === "resolved");

  return (
    <section aria-labelledby="review-title" className="@container space-y-5">
      <div className="flex items-baseline gap-3">
        <h2 id="review-title" className="text-[24px]/[32px] font-semibold tracking-tight text-ink">
          Review queue
        </h2>
        <span className="text-[14px]/[20px] text-ink-muted tabular-nums">
          {open.length} open · {resolved.length} resolved
        </span>
      </div>

      <div className="grid items-start gap-6 @min-[850px]:grid-cols-[minmax(0,1fr)_280px]">
      <div className="min-w-0 space-y-5">
      {open.length > 0 ? (
        <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line">
          {open.map((item) => (
            <ReviewItemCard
              key={item.id}
              item={item}
              bundle={data}
              onResolve={() => resolve.mutate(item.id)}
              isResolving={resolve.isPending && resolve.variables === item.id}
            />
          ))}
        </ul>
      ) : (
        <div className="flex items-center gap-2 rounded-xl border border-dashed border-line p-6 text-[15px]/[22px] text-ink-secondary">
          <CircleCheck className="h-5 w-5 text-success" strokeWidth={1.5} aria-hidden />
          Every review item is resolved.
        </div>
      )}

      {resolved.length > 0 && (
        <div>
          <h3 className="text-[12px]/[16px] text-ink-muted">Resolved</h3>
          <ul className="mt-2 divide-y divide-line-subtle">
            {resolved.map((item) => (
              <li key={item.id} className="flex items-start gap-3 py-3 text-[14px]/[20px]">
                <CircleCheck className="mt-0.5 h-4 w-4 shrink-0 text-success" strokeWidth={1.5} aria-hidden />
                <span className="min-w-0 flex-1 text-ink-secondary">{item.reason}</span>
                <span className="shrink-0 text-ink-muted">
                  by {item.resolvedBy ?? "analyst"}
                  {item.resolvedAt && ` · ${formatDate(item.resolvedAt)}`}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      </div>
      <aside aria-label="Export readiness" className="rounded-xl border border-line bg-subtle p-5 @min-[850px]:sticky @min-[850px]:top-5">
      <h3 className="mb-2 font-semibold text-ink">Export readiness</h3>
      <ExportBar
        runId={runId}
        openCount={open.length}
        stage={data.run.stage}
        showRevealLink={data.run.mode === "backtest" && data.valuation.actualIpoPrice !== undefined}
      />
      </aside>
      </div>
    </section>
  );
}
