import { Suspense } from "react";
import { AppBar } from "@/components/run/app-bar";
import { RunHeader, RunHeaderSkeleton } from "@/components/run/run-header";
import { RunBody } from "@/components/run/run-body";

async function RunWorkspace({ params }: PageProps<"/runs/[runId]">) {
  const { runId } = await params;
  return (
    <>
      <RunHeader runId={runId} />
      <RunBody runId={runId} />
    </>
  );
}

export default function RunPage(props: PageProps<"/runs/[runId]">) {
  return (
    <div className="flex min-h-screen flex-col">
      <AppBar />
      <main className="mx-auto flex w-full max-w-[1520px] flex-1 flex-col px-4 pb-8 sm:px-8">
        <div className="flex-1 rounded-xl border border-line bg-surface">
          <Suspense fallback={<RunHeaderSkeleton />}>
            <RunWorkspace {...props} />
          </Suspense>
        </div>
      </main>
    </div>
  );
}
