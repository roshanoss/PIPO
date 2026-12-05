"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { motion, useReducedMotion } from "framer-motion";
import { Bell, Lock } from "lucide-react";
import type { Metric, Range, ValuationMethod } from "@shared/schemas";
import { fromMetric, ValueCell } from "@/components/shared/value-cell";
import { confetti } from "@/components/motion/confetti";
import { canAutoplay, playChime } from "@/lib/chime";
import { formatMetric } from "@/lib/format";
import { useRunBundle } from "@/lib/queries";
import { FootballField } from "./football-field";
import { PeerMultiplesTable } from "./peer-multiples-table";
import { filedRanges } from "./price-points";

// three.js only loads when the 3D view is opened, and never on the server.
const FootballField3D = dynamic(() => import("./football-field-3d"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[420px] items-center justify-center rounded-xl border border-line bg-surface text-[13px]/[18px] text-ink-muted">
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
  const [view, setView] = useState<"2d" | "3d">("2d");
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
              {methodLabels[valuation.method]} · {approvedPeers} approved peers
            </p>
          </div>
          <div className="flex items-center gap-4">
            <Legend showActual={revealed} />
            <ViewToggle view={view} onChange={setView} />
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
        {view === "3d" ? (
          <FootballField3D
            implied={valuation.impliedPricePerShare}
            filed={filedRanges(data)}
            actual={revealed ? valuation.actualIpoPrice : undefined}
          />
        ) : (
          <FootballField
            implied={valuation.impliedPricePerShare}
            peerCount={approvedPeers}
            filed={filedRanges(data)}
            actual={revealed ? valuation.actualIpoPrice : undefined}
          />
        )}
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
      <span className="tabular-nums">
        {formatMetric(implied.low, "USD_per_share")}–{formatMetric(implied.high, "USD_per_share")}
      </span>
      ).
    </p>
  );
}

function ViewToggle({ view, onChange }: { view: "2d" | "3d"; onChange: (v: "2d" | "3d") => void }) {
  return (
    <div role="group" aria-label="Chart view" className="inline-flex rounded-lg border border-line p-0.5">
      {(["2d", "3d"] as const).map((v) => (
        <button
          key={v}
          type="button"
          aria-pressed={view === v}
          onClick={() => onChange(v)}
          className={`rounded-md px-2.5 py-1 text-[12px]/[16px] font-medium uppercase outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-focus ${
            view === v ? "bg-selected text-ink" : "text-ink-muted hover:text-ink"
          }`}
        >
          {v}
        </button>
      ))}
    </div>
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
