"use client";

import type { DiffKind } from "@shared/schemas";
import { useRunBundle } from "@/lib/queries";
import { DiffRow } from "./diff-row";

const order: Record<DiffKind, number> = { tie_out_fail: 0, inconsistent: 1, changed: 2 };

interface Props {
  runId: string;
}

export function ChangesPanel({ runId }: Props) {
  const { data } = useRunBundle(runId);
  if (!data) return null;

  const diffs = [...data.diffItems].sort((a, b) => order[a.kind] - order[b.kind]);
  const filingCount = new Set(data.diffItems.flatMap((d) => d.versions.map((v) => v.filingId))).size;

  return (
    <section aria-labelledby="changes-title" className="space-y-4">
      <div className="border-b border-line-subtle pb-5">
        <p className="mb-1 text-[11px] font-semibold tracking-[0.14em] text-brand uppercase">Filing comparison</p>
        <h2 id="changes-title" className="text-[28px]/[34px] font-semibold tracking-tight text-ink">
          Changes
        </h2>
        <p className="mt-1 text-[14px]/[20px] text-ink-muted tabular-nums">
          {diffs.length} flagged across {filingCount} {filingCount === 1 ? "filing" : "filings"}
        </p>
      </div>

      {diffs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-line p-8 text-center text-[15px]/[22px] text-ink-secondary">
          No differences found between the S-1 and its amendments.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-line">
          <table className="w-full text-[14px]/[20px]">
            <thead className="bg-subtle text-left text-[12px]/[16px] text-ink-muted">
              <tr>
                <th scope="col" className="h-9 w-40 px-4 font-medium">Metric</th>
                <th scope="col" className="h-9 w-32 px-4 font-medium">Flag</th>
                <th scope="col" className="h-9 px-4 font-medium">Values across filings</th>
                <th scope="col" className="h-9 px-4 font-medium">Note</th>
                <th scope="col" className="h-9 w-28 px-4 font-medium">Review</th>
              </tr>
            </thead>
            <tbody>
              {diffs.map((diff) => (
                <DiffRow key={diff.id} diff={diff} bundle={data} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
