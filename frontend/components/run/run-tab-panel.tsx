"use client";

import { useSearchParams } from "next/navigation";
import { ChangesPanel } from "./changes/changes-panel";
import { PeersPanel } from "./peers/peers-panel";
import { ProgressPanel } from "./progress/progress-panel";
import { ReviewPanel } from "./review/review-panel";
import { parseRunTab } from "./run-tabs";
import { ValuationPanel } from "./valuation/valuation-panel";

interface Props {
  runId: string;
}

export function RunTabPanel({ runId }: Props) {
  const tab = parseRunTab(useSearchParams().get("tab"));

  switch (tab) {
    case "progress":
      return <ProgressPanel runId={runId} />;
    case "peers":
      return <PeersPanel runId={runId} />;
    case "valuation":
      return <ValuationPanel runId={runId} />;
    case "changes":
      return <ChangesPanel runId={runId} />;
    case "review":
      return <ReviewPanel runId={runId} />;
  }
}
