"use client";

import { useRunBundle } from "@/lib/queries";
import {
  SourceDrawerProvider,
  useSourceDrawer,
} from "@/components/shared/source-drawer-provider";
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
    <SourceDrawerProvider runId={runId}>
      <RunTabs
        openCount={data.reviewItems.filter((item) => item.status === "open").length}
      />
      <RunPanelArea>
        <RunTabPanel runId={runId} />
      </RunPanelArea>
    </SourceDrawerProvider>
  );
}

// While the source drawer is open, the panel makes room for it so every
// number stays visible and clickable (the drawer is 480px + 16px inset).
function RunPanelArea({ children }: { children: React.ReactNode }) {
  const { target } = useSourceDrawer();
  return (
    <div
      className={`p-8 transition-[padding] duration-200 ease-out motion-reduce:transition-none ${
        target ? "pr-[488px]" : ""
      }`}
    >
      {children}
    </div>
  );
}
