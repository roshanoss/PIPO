"use client";

import { useId } from "react";
import { motion, useReducedMotion } from "framer-motion";
import type { Range } from "@shared/schemas";
import { formatDate, formatMetric } from "@/lib/format";
import { CalculatedValue } from "@/components/shared/calculated-value";
import { ValueCell } from "@/components/shared/value-cell";
import type { FiledRange, PricePoint } from "./price-points";

const UNIT = "USD_per_share";
const TICK_STEP = 2;
const ROW_STAGGER_MS = 60;
const EASE_OUT_EXPO = [0.16, 1, 0.3, 1] as const;

interface Props {
  implied?: Range;
  peerCount: number;
  filed: FiledRange[];
  /** Actual IPO price, shown only at the reveal (backtest, queue empty). */
  actual?: number;
}

// Axis geometry only (where to draw); no valuation numbers are computed here.
function axisDomain(values: number[]): { min: number; max: number; ticks: number[] } {
  const min = Math.floor((Math.min(...values) - 0.5) / TICK_STEP) * TICK_STEP;
  const max = Math.ceil((Math.max(...values) + 0.5) / TICK_STEP) * TICK_STEP;
  const ticks: number[] = [];
  for (let t = min; t <= max; t += TICK_STEP) ticks.push(t);
  return { min, max, ticks };
}

export function FootballField({ implied, peerCount, filed, actual }: Props) {
  const plotted = [
    ...(implied ? [implied.low, implied.high] : []),
    ...filed.flatMap((r) => [r.low?.value, r.high?.value]),
    actual,
  ].filter((v): v is number => v !== undefined);

  if (plotted.length === 0) return null;

  const { min, max, ticks } = axisDomain(plotted);
  const pct = (value: number) => ((value - min) / (max - min)) * 100;

  return (
    <div className="rounded-xl border border-line bg-linear-to-b from-info-bg/40 via-surface to-surface p-6 shadow-[0_10px_30px_-24px_var(--accent-glow)]">
      <div className={`relative ${actual !== undefined ? "pt-7" : ""}`}>
        {/* Gridlines span every row, behind the bars. */}
        <div className="pointer-events-none absolute inset-y-0 right-0 left-[220px]" aria-hidden>
          {ticks.map((t) => (
            <div
              key={t}
              className="absolute inset-y-0 w-px bg-chart-grid"
              style={{ left: `${pct(t)}%` }}
            />
          ))}
        </div>

        {actual !== undefined && <ActualLine at={pct(actual)} label={formatMetric(actual, UNIT)} />}

        <div className="relative space-y-6">
          {implied && (
            <Row
              label="Peer-implied price"
              sub={`Estimate from ${peerCount} peer multiples`}
            >
              <Track>
                <Bar
                  from={pct(implied.low)}
                  to={pct(implied.high)}
                  origin={((implied.median - implied.low) / (implied.high - implied.low)) * 100}
                  hatched
                />
                <Tick at={pct(implied.median)} />
              </Track>
              <Labels>
                <Label at={pct(implied.low)}>
                  <CalculatedValue className="text-ink">
                    {formatMetric(implied.low, UNIT)}
                  </CalculatedValue>
                </Label>
                <Label at={pct(implied.median)}>
                  <CalculatedValue className="text-ink-secondary">
                    {formatMetric(implied.median, UNIT)} median
                  </CalculatedValue>
                </Label>
                <Label at={pct(implied.high)}>
                  <CalculatedValue className="text-ink">
                    {formatMetric(implied.high, UNIT)}
                  </CalculatedValue>
                </Label>
              </Labels>
            </Row>
          )}

          {filed.map((range, index) => (
            <Row
              key={range.filing.id}
              label={`${range.filing.form} filed range`}
              sub={`Filed ${formatDate(range.filing.filedAt)}${
                range.low && range.high
                  ? ""
                  : ` · ${range.low ? "high" : "low"} not in extracted data`
              }`}
            >
              <Track>
                {range.low && range.high ? (
                  <Bar
                    from={pct(range.low.value)}
                    to={pct(range.high.value)}
                    delay={(index + (implied ? 1 : 0)) * ROW_STAGGER_MS}
                  />
                ) : (
                  [range.low, range.high]
                    .filter((p): p is PricePoint => p !== undefined)
                    .map((p) => <Marker key={p.source.quote} at={pct(p.value)} />)
                )}
              </Track>
              <Labels>
                {range.low && (
                  <Label at={pct(range.low.value)}>
                    <PriceCell point={range.low} label={`${range.filing.form} price range low`} />
                  </Label>
                )}
                {range.high && (
                  <Label at={pct(range.high.value)}>
                    <PriceCell point={range.high} label={`${range.filing.form} price range high`} />
                  </Label>
                )}
              </Labels>
            </Row>
          ))}

          {/* Price axis */}
          <div className="grid grid-cols-[220px_1fr]">
            <span className="text-[12px]/[16px] text-ink-muted">Price per share</span>
            <div className="relative h-4">
              {ticks.map((t) => (
                <span
                  key={t}
                  className="absolute -translate-x-1/2 text-[12px]/[16px] tabular-nums text-ink-muted"
                  style={{ left: `${pct(t)}%` }}
                >
                  ${t}
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function PriceCell({ point, label }: { point: PricePoint; label: string }) {
  return (
    <ValueCell
      label={label}
      value={point.value}
      unit={UNIT}
      source={point.source}
      needsReview={point.needsReview}
    />
  );
}

function Row({
  label,
  sub,
  children,
}: {
  label: string;
  sub: string;
  children: React.ReactNode;
}) {
  return (
    <div className="grid grid-cols-[220px_1fr] items-start">
      <div className="pr-6">
        <p className="text-[14px]/[20px] text-ink">{label}</p>
        <p className="text-[12px]/[16px] text-ink-muted">{sub}</p>
      </div>
      <div>{children}</div>
    </div>
  );
}

function Track({ children }: { children: React.ReactNode }) {
  return (
    <svg className="block h-6 w-full overflow-visible" aria-hidden>
      {children}
    </svg>
  );
}

// Grows outward on first render (`.bar-grow`): from the median for the implied
// range, from the centre for filed ranges. `origin` is a position inside the
// bar, for drawing only.
function Bar({
  from,
  to,
  hatched = false,
  origin = 50,
  delay = 0,
}: {
  from: number;
  to: number;
  hatched?: boolean;
  origin?: number;
  delay?: number;
}) {
  const patternId = useId();
  const x = `${from}%`;
  const width = `${to - from}%`;
  const grow = {
    className: "bar-grow",
    style: { transformOrigin: `${origin}% 50%`, animationDelay: `${delay}ms` },
  };
  if (!hatched) {
    return <rect x={x} y={2} width={width} height={20} rx={4} className="bar-grow fill-chart-2" style={grow.style} />;
  }
  return (
    <>
      <defs>
        <pattern
          id={patternId}
          width={6}
          height={6}
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(45)"
        >
          <line x1={0} y1={0} x2={0} y2={6} strokeWidth={2} className="stroke-chart-1" />
        </pattern>
      </defs>
      <g {...grow}>
        <rect x={x} y={2} width={width} height={20} rx={4} className="fill-chart-1/20" />
        <rect x={x} y={2} width={width} height={20} rx={4} fill={`url(#${patternId})`} />
        <rect
          x={x}
          y={2}
          width={width}
          height={20}
          rx={4}
          className="fill-none stroke-chart-1"
          strokeWidth={1}
        />
      </g>
    </>
  );
}

// The reveal: the actual IPO price label and dashed line drop in from above.
function ActualLine({ at, label }: { at: number; label: string }) {
  const reduce = useReducedMotion();
  return (
    <div className="pointer-events-none absolute top-0 right-0 bottom-6 left-[220px] z-10">
      <div className="absolute top-0 bottom-0 -translate-x-1/2" style={{ left: `${at}%` }}>
        <motion.span
          initial={reduce ? false : { y: -16, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ duration: 0.5, ease: EASE_OUT_EXPO }}
          className="absolute top-0 left-1/2 -translate-x-1/2 text-[12px]/[16px] font-medium whitespace-nowrap text-chart-actual tabular-nums"
        >
          Actual IPO {label}
        </motion.span>
        <motion.div
          initial={reduce ? false : { scaleY: 0, opacity: 0 }}
          animate={{ scaleY: 1, opacity: 1 }}
          transition={{ duration: 0.7, delay: reduce ? 0 : 0.15, ease: EASE_OUT_EXPO }}
          style={{ originY: 0 }}
          className="absolute top-5 bottom-0 left-1/2 -ml-px border-l-2 border-dashed border-chart-actual"
        />
      </div>
    </div>
  );
}

function Tick({ at }: { at: number }) {
  return <rect x={`${at}%`} y={0} width={2} height={24} transform="translate(-1 0)" className="fill-ink" />;
}

function Marker({ at }: { at: number }) {
  return (
    <>
      <rect x={`${at}%`} y={2} width={3} height={20} rx={1.5} transform="translate(-1.5 0)" className="fill-chart-2" />
      <circle cx={`${at}%`} cy={12} r={5} className="fill-chart-2" />
    </>
  );
}

function Labels({ children }: { children: React.ReactNode }) {
  return <div className="relative mt-1.5 h-7">{children}</div>;
}

function Label({ at, children }: { at: number; children: React.ReactNode }) {
  return (
    <div
      className="absolute top-0 -translate-x-1/2 text-[13px]/[18px] whitespace-nowrap"
      style={{ left: `${at}%` }}
    >
      {children}
    </div>
  );
}
