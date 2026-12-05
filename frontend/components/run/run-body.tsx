"use client";

import { useRunBundle } from "@/lib/queries";
import { RunTabPanel } from "./run-tab-panel";
import { RunTabs } from "./run-tabs";

interface Props {
  runId: string;
}

// Tabs and panels only exist for a run that loaded; the header owns
// the loading and error states.
export function RunBody({ runId }: Props) {
  const { data } = useRunBundle(runId);
  if (!data) return null;

  return (
    <>
      <RunTabs />
      <div className="p-8">
        <RunTabPanel runId={runId} />
      </div>
    </>
  );
}
