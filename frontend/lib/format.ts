// The only place that formats numbers and dates. Pure functions, no React.

const MINUS = "−";

const oneDecimal = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const twoDecimals = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const grouped = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const dateFormat = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC",
});

function sign(value: number): string {
  return value < 0 ? MINUS : "";
}

// value is in millions of USD: 312.5 → $312.5M, 1240 → $1.24B
function formatUsdMillions(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1000) return `${sign(value)}$${twoDecimals.format(abs / 1000)}B`;
  return `${sign(value)}$${oneDecimal.format(abs)}M`;
}

function formatShares(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1e9) return `${sign(value)}${oneDecimal.format(abs / 1e9)}B shares`;
  if (abs >= 1e6) return `${sign(value)}${oneDecimal.format(abs / 1e6)}M shares`;
  return `${sign(value)}${grouped.format(abs)} shares`;
}

const warnedUnits = new Set<string>();

export function formatMetric(value: number, unit: string): string {
  switch (unit) {
    case "USD_millions":
      return formatUsdMillions(value);
    case "USD_per_share":
      return `${sign(value)}$${twoDecimals.format(Math.abs(value))}`;
    case "shares":
      return formatShares(value);
    default:
      if (!warnedUnits.has(unit)) {
        warnedUnits.add(unit);
        console.warn(`formatMetric: unknown unit "${unit}"`);
      }
      return `${sign(value)}${grouped.format(Math.abs(value))}`;
  }
}

// 0.184 → 18.4%
export function formatPercent(ratio: number): string {
  return `${sign(ratio)}${oneDecimal.format(Math.abs(ratio) * 100)}%`;
}

// 4.2 → 4.2x
export function formatMultiple(value: number): string {
  return `${sign(value)}${oneDecimal.format(Math.abs(value))}x`;
}

// "2026-11-20" → "Nov 20, 2026" (plain date, no timezone shift)
export function formatDate(isoDate: string): string {
  const [year, month, day] = isoDate.slice(0, 10).split("-").map(Number);
  if (!year || !month || !day) return isoDate;
  return dateFormat.format(new Date(Date.UTC(year, month - 1, day)));
}

// Metric periods are labels ("FY2025", "IPO") or ISO dates ("2026-09-30").
export function formatPeriod(period: string): string {
  return /^\d{4}-\d{2}-\d{2}$/.test(period) ? formatDate(period) : period;
}

// "shares_outstanding_post_ipo" → "Shares outstanding post ipo"
export function formatMetricName(name: string): string {
  const words = name.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

const shortDateFormat = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  timeZone: "UTC",
});

// "2026-10-20" → "Oct 20" (plain date, no timezone shift)
export function formatShortDate(isoDate: string): string {
  const [year, month, day] = isoDate.slice(0, 10).split("-").map(Number);
  if (!year || !month || !day) return isoDate;
  return shortDateFormat.format(new Date(Date.UTC(year, month - 1, day)));
}
