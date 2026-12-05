"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CircleAlert, CircleCheck, Lock } from "lucide-react";
import type { Stage } from "@shared/schemas";
import { ApiError } from "@/lib/api";
import { useExportRun } from "@/lib/queries";

interface Props {
  runId: string;
  openCount: number;
  stage: Stage;
  /** Backtest runs reveal the actual IPO price on Valuation once clear. */
  showRevealLink: boolean;
}

export function ExportBar({ runId, openCount, stage, showRevealLink }: Props) {
  const pathname = usePathname();
  const exportRun = useExportRun(runId);
  const exported = stage === "exported";
  const locked = openCount > 0;
  // Unit 11: a beam circles Export the moment the queue clears.
  const unlocked = !locked && !exported;
  const error = exportRun.error;
  const blocked = error instanceof ApiError && error.kind === "conflict";
  // A 409 is only meaningful while items are still open; once the queue
  // clears, the stale block message must not linger.
  const showError = Boolean(error) && !exported && (!blocked || locked);

  const status = exported
    ? "Exported. Every number in this run traces to a source passage."
    : locked
      ? `${openCount} open ${openCount === 1 ? "item blocks" : "items block"} export.`
      : "Queue is clear. Export is open.";

  return (
    <div className="sticky bottom-4 z-10 rounded-xl border border-line bg-elevated p-4 shadow-container">
      <div className="flex items-center justify-between gap-6">
        <p id="export-status" className="text-[14px]/[20px] text-ink-secondary">
          {status}
          {showRevealLink && !locked && (
            <>
              {" "}
              <Link
                href={`${pathname}?tab=valuation`}
                className="rounded text-brand outline-none hover:underline hover:underline-offset-4 focus-visible:ring-2 focus-visible:ring-focus"
              >
                See the reveal
              </Link>
            </>
          )}
        </p>
        <span className={unlocked ? "beam inline-flex shrink-0" : "inline-flex shrink-0"}>
          <button
            type="button"
            onClick={() => exportRun.mutate()}
            disabled={exported || exportRun.isPending}
            aria-describedby="export-status"
            className={`inline-flex h-10 items-center gap-2 rounded-lg px-4 text-[14px]/[20px] font-medium outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-focus disabled:cursor-default ${
              locked || exported
                ? "border border-line text-ink hover:bg-hover disabled:text-ink-muted disabled:hover:bg-transparent"
                : "bg-brand text-on-brand hover:bg-brand/90"
            }`}
          >
            {exported ? (
              <CircleCheck className="h-5 w-5 text-success" strokeWidth={1.5} aria-hidden />
            ) : locked ? (
              <Lock className="h-4 w-4" strokeWidth={1.5} aria-hidden />
            ) : null}
            {exported ? "Exported" : exportRun.isPending ? "Exporting…" : "Export"}
          </button>
        </span>
      </div>

      {showError && (
        <div
          role="alert"
          className={`mt-3 flex items-center gap-2 rounded-lg px-3 py-2 text-[14px]/[20px] ${
            blocked ? "bg-warning-bg text-warning" : "bg-error-bg text-error"
          }`}
        >
          <CircleAlert className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden />
          {error instanceof ApiError ? error.message : "Export failed"}
        </div>
      )}
    </div>
  );
}
