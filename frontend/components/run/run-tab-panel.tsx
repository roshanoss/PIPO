"use client";

import { useSearchParams } from "next/navigation";
import { ChangesPanel } from "./changes/changes-panel";
import { PeersPanel } from "./peers/peers-panel";
import { ReviewPanel } from "./review/review-panel";
import { ValuationPanel } from "./valuation/valuation-panel";
import { parseRunTab, runTabs } from "./run-tabs";

const upcomingUnit: Record<string, string> = {
  progress: "Progress feed arrives in unit 09.",
};

interface Props {
  runId: string;
}

export function RunTabPanel({ runId }: Props) {
  const tab = parseRunTab(useSearchParams().get("tab"));

  if (tab === "valuation") return <ValuationPanel runId={runId} />;
  if (tab === "review") return <ReviewPanel runId={runId} />;
  if (tab === "peers") return <PeersPanel runId={runId} />;
  if (tab === "changes") return <ChangesPanel runId={runId} />;

  const label = runTabs.find((t) => t.id === tab)?.label ?? "";
  return (
    <div className="flex min-h-64 flex-col items-center justify-center rounded-xl border border-dashed border-line text-center">
      <p className="text-[15px]/[22px] text-ink-secondary">{label}</p>
      <p className="mt-1 text-[14px]/[20px] text-ink-muted">{upcomingUnit[tab]}</p>
    </div>
  );
}
