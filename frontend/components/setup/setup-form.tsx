"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { CircleAlert, Database } from "lucide-react";
import type { RunMode } from "@shared/schemas";
import { ApiError, type CreateRunInput, isFixtureMode } from "@/lib/api";
import { useCreateRun } from "@/lib/queries";

// Pre-warmed examples. Only the demo company exists today; the team still
// has to name the other two (see progress-tracker open questions).
const examples: (CreateRunInput & { label: string })[] = [
  { label: "Northwind Ledger, Inc.", company: "Northwind Ledger, Inc.", asOf: "2026-11-20", mode: "backtest" },
];

const modeHints: Record<RunMode, string> = {
  backtest: "Backtest: the real IPO price is revealed at the end.",
  live: "Live: S-1 filed, not yet priced. Range only.",
};

export function SetupForm() {
  const router = useRouter();
  const createRun = useCreateRun();
  const [company, setCompany] = useState("");
  const [asOf, setAsOf] = useState("");
  const [mode, setMode] = useState<RunMode>("backtest");

  const start = (input: CreateRunInput) =>
    createRun.mutate(input, {
      onSuccess: (run) => router.push(`/runs/${encodeURIComponent(run.id)}?tab=progress`),
    });

  return (
    <div className="space-y-6">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          start({ company: company.trim(), asOf, mode });
        }}
        className="space-y-5 rounded-2xl border border-line bg-surface p-6 shadow-container"
      >
        <Field label="Company or ticker" htmlFor="company">
          <input
            id="company"
            required
            value={company}
            onChange={(event) => setCompany(event.target.value)}
            placeholder="e.g. Northwind Ledger"
            autoComplete="off"
            className={inputClass}
          />
        </Field>

        <Field label="As of" htmlFor="as-of">
          <input
            id="as-of"
            type="date"
            required
            value={asOf}
            onChange={(event) => setAsOf(event.target.value)}
            className={`${inputClass} [color-scheme:dark]`}
          />
        </Field>

        <fieldset>
          <legend className="text-[14px]/[20px] text-ink-secondary">Mode</legend>
          <div className="mt-2 grid grid-cols-2 gap-1 rounded-lg bg-subtle p-1">
            {(["backtest", "live"] as const).map((value) => (
              <label
                key={value}
                className={`flex h-9 cursor-pointer items-center justify-center rounded-md text-[14px]/[20px] transition-colors duration-150 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-focus ${
                  mode === value ? "bg-elevated font-medium text-ink" : "text-ink-muted hover:text-ink-secondary"
                }`}
              >
                <input
                  type="radio"
                  name="mode"
                  value={value}
                  checked={mode === value}
                  onChange={() => setMode(value)}
                  className="sr-only"
                />
                {value === "backtest" ? "Backtest" : "Live"}
              </label>
            ))}
          </div>
          <p className="mt-2 text-[12px]/[16px] text-ink-muted">{modeHints[mode]}</p>
        </fieldset>

        {createRun.error && (
          <div role="alert" className="flex items-center gap-2 rounded-lg bg-error-bg px-3 py-2 text-[14px]/[20px] text-error">
            <CircleAlert className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden />
            {createRun.error instanceof ApiError ? createRun.error.message : "Could not start the run"}
          </div>
        )}

        <button
          type="submit"
          disabled={createRun.isPending}
          className="h-10 w-full rounded-lg bg-brand text-[14px]/[20px] font-medium text-on-brand outline-none transition-colors duration-150 hover:bg-brand/90 focus-visible:ring-2 focus-visible:ring-focus focus-visible:ring-offset-2 focus-visible:ring-offset-surface disabled:cursor-wait disabled:opacity-70"
        >
          {createRun.isPending ? "Starting…" : "Start run"}
        </button>
      </form>

      <div>
        <p className="text-[12px]/[16px] text-ink-muted">Try an example</p>
        <div className="mt-2 flex flex-wrap gap-2">
          {examples.map(({ label, ...input }) => (
            <button
              key={label}
              type="button"
              disabled={createRun.isPending}
              onClick={() => start(input)}
              className="h-8 rounded-full border border-line px-3 text-[13px]/[18px] text-ink-secondary outline-none transition-colors duration-150 hover:bg-hover hover:text-ink focus-visible:ring-2 focus-visible:ring-focus disabled:cursor-wait"
            >
              {label} · {input.mode === "backtest" ? "Backtest" : "Live"}
            </button>
          ))}
        </div>
      </div>

      {isFixtureMode && (
        <p className="flex items-center gap-2 text-[12px]/[16px] text-ink-muted">
          <Database className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden />
          Demo data: every run opens the Northwind Ledger demo until the API is connected.
        </p>
      )}
    </div>
  );
}

const inputClass =
  "mt-2 h-10 w-full rounded-lg border border-line bg-elevated px-3 text-[15px]/[22px] text-ink outline-none placeholder:text-ink-muted focus-visible:ring-2 focus-visible:ring-focus";

function Field({ label, htmlFor, children }: { label: string; htmlFor: string; children: React.ReactNode }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="text-[14px]/[20px] text-ink-secondary">
        {label}
      </label>
      {children}
    </div>
  );
}
