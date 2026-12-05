// Temporary token page for unit 01. Unit 09 replaces it with the start page.

interface Swatch {
  token: string;
  className: string;
  hex: string;
}

const swatches: Swatch[] = [
  { token: "--bg-base", className: "bg-page", hex: "#090B0E" },
  { token: "--bg-surface", className: "bg-surface", hex: "#0F1216" },
  { token: "--bg-elevated", className: "bg-elevated", hex: "#151920" },
  { token: "--bg-muted", className: "bg-subtle", hex: "#1C2129" },
  { token: "--bg-hover", className: "bg-hover", hex: "#1A1F27" },
  { token: "--bg-selected", className: "bg-selected", hex: "#212835" },
  { token: "--text-primary", className: "bg-ink", hex: "#ECEFF3" },
  { token: "--text-secondary", className: "bg-ink-secondary", hex: "#C3C9D2" },
  { token: "--text-muted", className: "bg-ink-muted", hex: "#8A93A1" },
  { token: "--text-faint", className: "bg-ink-faint", hex: "#5A6270" },
  { token: "--accent-primary", className: "bg-brand", hex: "#7CC4FF" },
  { token: "--accent-on-primary", className: "bg-on-brand", hex: "#06121F" },
  {
    token: "--accent-glow",
    className: "bg-[var(--accent-glow)]",
    hex: "rgba(124,196,255,0.35)",
  },
  { token: "--border-default", className: "bg-line", hex: "#262C36" },
  { token: "--border-subtle", className: "bg-line-subtle", hex: "#1D222A" },
  { token: "--border-focus", className: "bg-focus", hex: "#7CC4FF" },
  { token: "--state-success", className: "bg-success", hex: "#5FD39A" },
  {
    token: "--state-success-bg",
    className: "bg-success-bg",
    hex: "rgba(95,211,154,0.12)",
  },
  { token: "--state-warning", className: "bg-warning", hex: "#F2B65A" },
  {
    token: "--state-warning-bg",
    className: "bg-warning-bg",
    hex: "rgba(242,182,90,0.12)",
  },
  { token: "--state-error", className: "bg-error", hex: "#FF7A7A" },
  {
    token: "--state-error-bg",
    className: "bg-error-bg",
    hex: "rgba(255,122,122,0.12)",
  },
  {
    token: "--state-info-bg",
    className: "bg-info-bg",
    hex: "rgba(124,196,255,0.16)",
  },
  { token: "--data-positive", className: "bg-positive", hex: "#5FD39A" },
  { token: "--data-negative", className: "bg-negative", hex: "#FF7A7A" },
  { token: "--chart-1", className: "bg-chart-1", hex: "#7CC4FF" },
  { token: "--chart-2", className: "bg-chart-2", hex: "#B79CFF" },
  { token: "--chart-3", className: "bg-chart-3", hex: "#6FD3C4" },
  { token: "--chart-actual", className: "bg-chart-actual", hex: "#F5D76E" },
  { token: "--chart-grid", className: "bg-chart-grid", hex: "#20262F" },
];

interface TypeStep {
  label: string;
  className: string;
}

const typeScale: TypeStep[] = [
  { label: "40/48 page title", className: "font-display text-[40px]/[48px] text-ink" },
  { label: "32/38 hero number", className: "text-[32px]/[38px] font-medium tabular-nums text-ink" },
  { label: "18/26 section title", className: "text-[18px]/[26px] font-medium text-ink" },
  { label: "15/22 body", className: "text-[15px]/[22px] text-ink" },
  { label: "14/20 table and labels", className: "text-[14px]/[20px] text-ink" },
  { label: "12/16 caption", className: "text-[12px]/[16px] text-ink-muted" },
];

const tabularSamples = ["$1,234,567.89", "18.4%", "4.2x"];

export default function Home() {
  return (
    <main className="min-h-screen p-8">
      <div className="min-h-[calc(100vh-4rem)] rounded-2xl border border-line bg-surface p-8 shadow-container">
        <h1 className="font-display text-[40px]/[48px] text-ink">PIPO</h1>
        <p className="mt-1 text-[15px]/[22px] text-ink-muted">
          IPO workflow agent — design tokens
        </p>

        <section className="mt-8 grid grid-cols-4 gap-4">
          {swatches.map((swatch) => (
            <div
              key={swatch.token}
              className="rounded-xl border border-line bg-elevated p-3"
            >
              <div className={`h-12 rounded-lg ${swatch.className}`} />
              <p className="mt-2 font-mono text-[12px]/[16px] text-ink">
                {swatch.token}
              </p>
              <p className="text-[12px]/[16px] text-ink-muted">{swatch.hex}</p>
            </div>
          ))}
        </section>

        <section className="mt-10 space-y-4">
          {typeScale.map((step) => (
            <div key={step.label} className="flex items-baseline gap-6">
              <span className="w-48 shrink-0 font-mono text-[12px]/[16px] text-ink-faint">
                {step.label}
              </span>
              <span className={step.className}>
                {step.label.includes("number") ? "$34.00" : "Northwind Ledger, Inc."}
              </span>
            </div>
          ))}

          <div className="flex items-baseline gap-6">
            <span className="w-48 shrink-0 font-mono text-[12px]/[16px] text-ink-faint">
              tabular numbers
            </span>
            <div className="w-64 space-y-1 text-right text-[14px]/[20px] tabular-nums text-ink">
              {tabularSamples.map((sample) => (
                <p key={sample}>{sample}</p>
              ))}
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
