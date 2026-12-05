"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Circle, CircleCheck } from "lucide-react";
import type { RunBundle, Stage } from "@shared/schemas";
import { formatDate } from "@/lib/format";
import { useRunBundle } from "@/lib/queries";
import dynamic from "next/dynamic";
import { TextShimmer } from "@/components/motion/text-shimmer";

// three.js loads only on the client, after the stage list.
const AgentField3D = dynamic(() => import("./agent-field-3d"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[380px] items-center justify-center rounded-xl border border-line bg-surface text-[13px]/[18px] text-ink-muted">
      Loading the field…
    </div>
  ),
});

const stages: { id: Stage; label: string }[] = [
  { id: "created", label: "Created" },
  { id: "ingesting", label: "Reading filings" },
  { id: "peers_proposed", label: "Proposing peers" },
  { id: "extracting", label: "Extracting numbers" },
  { id: "valued", label: "Valuing" },
  { id: "diffed", label: "Comparing filings" },
  { id: "review", label: "Analyst review" },
  { id: "export_ready", label: "Ready to export" },
  { id: "exported", label: "Exported" },
];

const methodLabels = {
  ev_revenue: "EV / Revenue",
  ev_ebitda: "EV / EBITDA",
  price_book: "Price / Book",
  unsupported: "unsupported",
} as const;

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

// One-line summaries from the run data: counts only, no valuation math.
function summary(stage: Stage, b: RunBundle): string {
  const count = <T,>(xs: T[], pred: (x: T) => boolean) => xs.filter(pred).length;
  switch (stage) {
    case "created":
      return `${b.run.company}, as of ${formatDate(b.run.asOf)}, ${b.run.mode}`;
    case "ingesting":
      return `${plural(count(b.filings, (f) => f.cik === b.run.cik), "filing")} read from EDGAR`;
    case "peers_proposed":
      return `${plural(b.peers.length, "peer")} proposed, ${count(b.peers, (p) => p.decision === "approved")} approved`;
    case "extracting":
    {
      const flagged = count(b.metrics, (m) => m.status === "needs_review" || !m.verified);
      return `${plural(b.metrics.length, "number")} extracted, ${flagged} ${flagged === 1 ? "needs" : "need"} review`;
    }
    case "valued":
      return b.valuation.method === "unsupported"
        ? "No peer valuation for this business"
        : `${methodLabels[b.valuation.method]} across ${plural(b.valuation.peerMultiples.length, "peer")}`;
    case "diffed":
      return `${plural(b.diffItems.length, "difference")} flagged between filings`;
    case "review":
      return "Analyst cleared the review queue";
    case "export_ready":
      return "Queue empty; export unlocked";
    case "exported":
      return "Exported";
  }
}

interface Props {
  runId: string;
}

export function ProgressPanel({ runId }: Props) {
  const pathname = usePathname();
  const { data } = useRunBundle(runId);
  if (!data) return null;

  const current = stages.findIndex((s) => s.id === data.run.stage);
  const openCount = data.reviewItems.filter((i) => i.status === "open").length;

  return (
    <section aria-labelledby="progress-title" className="space-y-5">
      <div className="border-b border-line-subtle pb-4">
        <p className="mb-1 text-[11px] font-semibold tracking-[0.14em] text-brand uppercase">Run activity</p>
        <h2 id="progress-title" className="text-[28px]/[34px] font-semibold tracking-tight text-ink">
          Progress
        </h2>
        <p className="mt-1 text-[14px]/[20px] text-ink-muted">The agents have reached {stages[current]?.label.toLowerCase()}.</p>
      </div>

      <AgentField3D stage={data.run.stage} runId={runId} />

      <ol className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
        {stages.map((stage, index) => {
          const state = index < current ? "done" : index === current ? "active" : "pending";
          return (
            <li key={stage.id} className={`flex gap-3 rounded-lg border px-3 py-2.5 ${state === "active" ? "border-brand bg-info-bg" : "border-line-subtle bg-surface"}`} aria-current={state === "active" ? "step" : undefined}>
              <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center" aria-hidden>
                {state === "done" ? (
                  <CircleCheck className="h-5 w-5 text-success" strokeWidth={1.5} />
                ) : state === "active" ? (
                  <span className="h-2.5 w-2.5 rounded-full bg-brand shadow-glow motion-safe:animate-pulse" />
                ) : (
                  <Circle className="h-5 w-5 text-ink-faint" strokeWidth={1.5} />
                )}
              </span>
              <div className="min-w-0">
                <p className={`text-[15px]/[22px] ${state === "pending" ? "text-ink-muted" : "text-ink"}`}>
                  {state === "active" && stage.id !== "exported" ? (
                    <TextShimmer duration={2.2}>{stage.label}</TextShimmer>
                  ) : (
                    stage.label
                  )}
                  <span className="sr-only">
                    {state === "done" ? ", done" : state === "active" ? ", in progress" : ", pending"}
                  </span>
                </p>
                {state === "done" && (
                  <p className="text-[14px]/[20px] text-ink-muted">{summary(stage.id, data)}</p>
                )}
                {state === "active" && stage.id === "review" && (
                  <p className="text-[14px]/[20px] text-ink-muted">
                    {plural(openCount, "item")} waiting ·{" "}
                    <Link
                      href={`${pathname}?tab=review`}
                      className="rounded text-brand outline-none hover:underline hover:underline-offset-4 focus-visible:ring-2 focus-visible:ring-focus"
                    >
                      Open review queue
                    </Link>
                  </p>
                )}
                {state === "active" && stage.id === "export_ready" && (
                  <p className="text-[14px]/[20px] text-ink-muted">
                    Queue empty ·{" "}
                    <Link
                      href={`${pathname}?tab=review`}
                      className="rounded text-brand outline-none hover:underline hover:underline-offset-4 focus-visible:ring-2 focus-visible:ring-focus"
                    >
                      Export
                    </Link>
                  </p>
                )}
                {state === "active" && stage.id === "exported" && (
                  <p className="text-[14px]/[20px] text-ink-muted">Run exported</p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
