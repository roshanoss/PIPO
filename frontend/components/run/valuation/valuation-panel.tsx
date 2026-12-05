"use client";

import type { ValuationMethod } from "@shared/schemas";
import { useRunBundle } from "@/lib/queries";
import { FootballField } from "./football-field";
import { PeerMultiplesTable } from "./peer-multiples-table";
import { filedRanges } from "./price-points";

const methodLabels: Record<ValuationMethod, string> = {
  ev_revenue: "EV / Revenue",
  ev_ebitda: "EV / EBITDA",
  price_book: "Price / Book",
  unsupported: "Unsupported",
};

interface Props {
  runId: string;
}

export function ValuationPanel({ runId }: Props) {
  const { data } = useRunBundle(runId);
  if (!data) return null;

  const { valuation } = data;
  const approvedPeers = data.peers.filter((p) => p.decision === "approved").length;

  if (valuation.method === "unsupported") {
    return (
      <div className="rounded-xl border border-dashed border-line p-8 text-center">
        <p className="text-[15px]/[22px] text-ink-secondary">No peer valuation for this company</p>
        <p className="mt-1 text-[14px]/[20px] text-ink-muted">
          {valuation.unsupportedReason ?? "The method is not supported for this business."}
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <section aria-labelledby="valuation-title" className="space-y-4">
        <div className="flex items-baseline justify-between gap-6">
          <div className="flex items-baseline gap-3">
            <h2 id="valuation-title" className="text-[18px]/[26px] font-medium text-ink">
              Valuation
            </h2>
            <span className="text-[14px]/[20px] text-ink-muted">
              {methodLabels[valuation.method]} · {approvedPeers} approved peers
            </span>
          </div>
          <Legend />
        </div>
        <FootballField
          implied={valuation.impliedPricePerShare}
          peerCount={approvedPeers}
          filed={filedRanges(data)}
        />
        {!valuation.impliedPricePerShare && (
          <p className="text-[13px]/[18px] text-ink-muted">
            No peer-implied price yet; showing filed ranges only.
          </p>
        )}
      </section>

      <section aria-labelledby="peer-multiples-title" className="space-y-4">
        <div className="flex items-baseline justify-between gap-6">
          <h2 id="peer-multiples-title" className="text-[18px]/[26px] font-medium text-ink">
            Peer multiples
          </h2>
          <p className="text-[13px]/[18px] text-ink-muted">
            Inputs open their 424B4 source. Dotted values are calculated in code.
          </p>
        </div>
        <PeerMultiplesTable bundle={data} />
      </section>
    </div>
  );
}

function Legend() {
  return (
    <div className="flex items-center gap-4 text-[12px]/[16px] text-ink-muted">
      <span className="flex items-center gap-1.5">
        <svg width="16" height="10" aria-hidden>
          <defs>
            <pattern id="legend-hatch" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <line x1="0" y1="0" x2="0" y2="4" strokeWidth="1.5" className="stroke-chart-1" />
            </pattern>
          </defs>
          <rect width="16" height="10" rx="2" className="fill-chart-1/20" />
          <rect width="16" height="10" rx="2" fill="url(#legend-hatch)" />
        </svg>
        Peer-implied (estimate)
      </span>
      <span className="flex items-center gap-1.5">
        <span className="h-2.5 w-4 rounded-sm bg-chart-2" aria-hidden />
        Filed range
      </span>
    </div>
  );
}
