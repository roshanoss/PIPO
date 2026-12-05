import Link from "next/link";
import { Database } from "lucide-react";
import { isFixtureMode } from "@/lib/api";

export function AppBar() {
  return (
    <div className="flex h-14 items-center justify-between px-8">
      <Link
        href="/"
        className="flex items-baseline gap-3 rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-focus"
      >
        <span className="font-display text-[22px]/[26px] tracking-[-0.01em] text-ink">
          PIPO
        </span>
        <span className="text-[13px]/[18px] text-ink-muted">
          IPO valuation agent
        </span>
      </Link>
      <span className="flex items-center gap-2 text-[12px]/[16px] text-ink-muted">
        <Database className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden />
        {isFixtureMode ? "Demo data" : "Live API"}
      </span>
    </div>
  );
}
