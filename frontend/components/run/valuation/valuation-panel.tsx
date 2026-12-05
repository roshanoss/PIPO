"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { motion, useReducedMotion } from "framer-motion";
import { Bell, Lock } from "lucide-react";
import type { Metric, Range, ValuationMethod } from "@shared/schemas";
import { fromMetric, ValueCell } from "@/components/shared/value-cell";
import { CalculatedValue } from "@/components/shared/calculated-value";
import { confetti } from "@/components/motion/confetti";
import { canAutoplay, playChime } from "@/lib/chime";
import { formatDate, formatMetric } from "@/lib/format";
import { useRunBundle } from "@/lib/queries";
import { PeerMultiplesTable } from "./peer-multiples-table";
import { filedRanges, type FiledRange } from "./price-points";

// The illustrative scene loads only on the client. Values below it open their evidence.
const FootballField3D = dynamic(() => import("./football-field-3d"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[350px] items-center justify-center rounded-xl border border-line bg-surface text-[13px]/[18px] text-ink-muted">
      Loading 3D view…
    </div>
  ),
});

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
  const pathname = usePathname();
  const { data } = useRunBundle(runId);
  if (!data) return null;

  const { valuation } = data;
  const openCount = data.reviewItems.filter((i) => i.status === "open").length;
  const backtest = data.run.mode === "backtest" && valuation.actualIpoPrice !== undefined;
  const revealed = backtest && openCount === 0;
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
    <div className="space-y-10">
      <section aria-labelledby="valuation-title" className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-line-subtle pb-5">
          <div>
            <p className="mb-1 text-[11px] font-semibold tracking-[0.14em] text-brand uppercase">Price discovery</p>
            <h2 id="valuation-title" className="text-[28px]/[34px] font-semibold tracking-tight text-ink">
              Valuation
            </h2>
            <p className="mt-1 text-[14px]/[20px] text-ink-muted">
              {methodLabels[valuation.method]} ·{" "}
              {approvedPeers > 0
                ? `${approvedPeers} approved peers`
                : `${valuation.peerMultiples.length} peers · pending analyst approval`}
            </p>
          </div>
          <div className="flex items-center gap-4">
            <Legend showActual={revealed} />
          </div>
        </div>
        {revealed && valuation.actualIpoPrice !== undefined && (
          <RevealResult
            runId={runId}
            actual={valuation.actualIpoPrice}
            implied={valuation.impliedPricePerShare}
            metric={data.metrics.find(
              (m) =>
                m.name === "ipo_price" &&
                m.entity === data.run.company &&
                m.value === valuation.actualIpoPrice,
            )}
          />
        )}
        <FootballField3D
          implied={valuation.impliedPricePerShare}
          filed={filedRanges(data)}
          actual={revealed ? valuation.actualIpoPrice : undefined}
        />
        <PriceEvidence implied={valuation.impliedPricePerShare} filed={filedRanges(data)} />
        {backtest && !revealed && (
          <p className="flex items-center gap-2 text-[13px]/[18px] text-ink-muted">
            <Lock className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden />
            The actual IPO price is revealed once the review queue is empty ({openCount} open).
            <Link
              href={`${pathname}?tab=review`}
              className="rounded text-brand outline-none hover:underline hover:underline-offset-4 focus-visible:ring-2 focus-visible:ring-focus"
            >
              Open review queue
            </Link>
          </p>
        )}
        {!valuation.impliedPricePerShare && (
          <p className="text-[13px]/[18px] text-ink-muted">
            No peer-implied price yet; showing filed ranges only.
          </p>
        )}
      </section>

      <section aria-labelledby="peer-multiples-title" className="space-y-4">
        <div className="flex items-baseline justify-between gap-6">
          <h2 id="peer-multiples-title" className="text-[22px]/[28px] font-semibold tracking-tight text-ink">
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

// Where the actual price landed against the peer-implied range: a comparison
// of backend numbers, nothing calculated.
// Runs whose reveal already chimed in this page session.
const chimed = new Set<string>();

// Swings once when the reveal appears; a click swings again and replays the chime.
// Confetti in the run's own chart colours, thrown from the bell.
function celebrate(from: Element | null) {
  const css = getComputedStyle(document.documentElement);
  const colors = ["--chart-actual", "--chart-1", "--chart-2", "--chart-3"]
    .map((name) => css.getPropertyValue(name).trim())
    .filter(Boolean);
  // Burst from the middle of the screen at the bell's height, so it frames the chart.
  const y = from ? from.getBoundingClientRect().top : window.innerHeight / 3;
  void confetti({ origin: { x: window.innerWidth / 2, y }, colors, count: 160, spread: 110, power: 1.3 });
}

function RevealBell({ runId }: { runId: string }) {
  const reduce = useReducedMotion();
  const [swing, setSwing] = useState(0);
  const [button, setButton] = useState<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!button || chimed.has(runId)) return;
    chimed.add(runId);
    celebrate(button);
    if (canAutoplay()) playChime();
  }, [runId, button]);

  return (
    <button
      ref={setButton}
      type="button"
      aria-label="Play reveal chime"
      onClick={(event) => {
        playChime();
        celebrate(event.currentTarget);
        setSwing((n) => n + 1);
      }}
      className="mr-1.5 inline-flex h-6 w-6 items-center justify-center rounded align-middle text-chart-actual outline-none hover:bg-hover focus-visible:ring-2 focus-visible:ring-focus"
    >
      <motion.span
        key={swing}
        initial={reduce ? false : { rotate: 0 }}
        animate={reduce ? undefined : { rotate: [0, 14, -10, 6, -3, 0] }}
        transition={{ duration: 0.9, ease: "easeOut" }}
        style={{ originY: 0 }}
        className="inline-flex"
      >
        <Bell className="h-4 w-4" strokeWidth={1.5} aria-hidden />
      </motion.span>
    </button>
  );
}

function RevealResult({
  runId,
  actual,
  implied,
  metric,
}: {
  runId: string;
  actual: number;
  implied?: Range;
  /** The sourced `ipo_price` metric (424B4) matching the backend's actual price, if any. */
  metric?: Metric;
}) {
  const price = metric ? (
    <ValueCell {...fromMetric(metric, "Actual IPO price")} />
  ) : (
    <span
      title="Source not in the run data yet"
      className="font-medium text-chart-actual tabular-nums"
    >
      {formatMetric(actual, "USD_per_share")}
    </span>
  );
  if (!implied) {
    return (
      <p className="text-[14px]/[20px] text-ink-secondary">
        <RevealBell runId={runId} />
        Actual IPO price {price}
      </p>
    );
  }
  const position = actual < implied.low ? "below" : actual > implied.high ? "above" : "inside";
  return (
    <p className="text-[14px]/[20px] text-ink-secondary">
      <RevealBell runId={runId} />
      Actual IPO price {price} landed {position} the peer-implied range (
      <CalculatedValue>{formatMetric(implied.low, "USD_per_share")}</CalculatedValue>–<CalculatedValue>{formatMetric(implied.high, "USD_per_share")}</CalculatedValue>
      ).
    </p>
  );
}

function Legend({ showActual }: { showActual: boolean }) {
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
      {showActual && (
        <span className="flex items-center gap-1.5">
          <span className="h-3 w-0 border-l-2 border-dashed border-chart-actual" aria-hidden />
          Actual IPO price
        </span>
      )}
    </div>
  );
}

function PriceEvidence({ implied, filed }: { implied?: Range; filed: FiledRange[] }) {
  return (
    <div aria-label="Price evidence" className="grid gap-3 lg:grid-cols-3">
      {implied && (
        <div className="rounded-xl border border-chart-1/40 bg-chart-1/5 p-4">
          <p className="text-[13px] font-semibold text-ink">Peer-implied estimate</p>
          <p className="mt-1 text-[12px] text-ink-muted">Calculated from sourced peer inputs</p>
          <div className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-[14px] tabular-nums">
            <CalculatedValue>{formatMetric(implied.low, "USD_per_share")}</CalculatedValue>
            <span className="text-ink-muted">to</span>
            <CalculatedValue>{formatMetric(implied.high, "USD_per_share")}</CalculatedValue>
            <span className="text-ink-muted">Median</span>
            <CalculatedValue>{formatMetric(implied.median, "USD_per_share")}</CalculatedValue>
          </div>
        </div>
      )}
      {filed.map((range) => (
        <div key={range.filing.id} className="rounded-xl border border-chart-2/30 bg-chart-2/5 p-4">
          <p className="text-[13px] font-semibold text-ink">{range.filing.form} filed range</p>
          <p className="mt-1 text-[12px] text-ink-muted">Filed {formatDate(range.filing.filedAt)} · Click a price for its passage</p>
          <div className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-[14px] tabular-nums">
            {range.low && <ValueCell label={`${range.filing.form} price range low`} value={range.low.value} unit="USD_per_share" source={range.low.source} needsReview={range.low.needsReview} />}
            {range.low && range.high && <span className="text-ink-muted">to</span>}
            {range.high && <ValueCell label={`${range.filing.form} price range high`} value={range.high.value} unit="USD_per_share" source={range.high.source} needsReview={range.high.needsReview} />}
          </div>
        </div>
      ))}
    </div>
  );
}
