"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { CircleAlert, ExternalLink, X } from "lucide-react";
import type { Passage } from "@shared/schemas";
import { ApiError } from "@/lib/api";
import { formatDate, formatMetric } from "@/lib/format";
import { usePassage, useRunBundle } from "@/lib/queries";
import type { SourceTarget } from "./source-drawer-provider";

const easeOut = [0.22, 1, 0.36, 1] as const;

interface Props {
  runId: string;
  target: SourceTarget | null;
  onClose: () => void;
}

export function SourceDrawer({ runId, target, onClose }: Props) {
  const reduceMotion = useReducedMotion();

  useEffect(() => {
    if (!target) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [target, onClose]);

  return (
    <AnimatePresence>
      {target && (
        <motion.aside
          key="source-drawer"
          role="dialog"
          aria-modal="false"
          aria-labelledby="source-drawer-title"
          initial={reduceMotion ? false : { x: 496, opacity: 0.6 }}
          animate={{ x: 0, opacity: 1, transition: { duration: 0.2, ease: easeOut } }}
          exit={
            reduceMotion
              ? { opacity: 0, transition: { duration: 0 } }
              : { x: 496, opacity: 0.6, transition: { duration: 0.15, ease: easeOut } }
          }
          className="fixed top-4 right-4 bottom-4 z-40 flex w-[480px] flex-col overflow-hidden rounded-2xl border border-line bg-elevated shadow-container"
        >
          <DrawerContent runId={runId} target={target} onClose={onClose} />
        </motion.aside>
      )}
    </AnimatePresence>
  );
}

function DrawerContent({
  runId,
  target,
  onClose,
}: {
  runId: string;
  target: SourceTarget;
  onClose: () => void;
}) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const { data: bundle } = useRunBundle(runId);
  const passage = usePassage(target.source.passageId);
  const filing = bundle?.filings.find((f) => f.id === target.source.filingId);

  useEffect(() => {
    headingRef.current?.focus();
  }, [target]);

  return (
    <>
      <header className="border-b border-line-subtle p-6">
        <div className="flex items-start justify-between gap-4">
          <p className="text-[12px]/[16px] text-ink-muted">Source</p>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close source"
            className="-mt-1 -mr-1 rounded-lg p-1 text-ink-muted outline-none transition-colors duration-150 hover:bg-hover hover:text-ink focus-visible:ring-2 focus-visible:ring-focus"
          >
            <X className="h-5 w-5" strokeWidth={1.5} />
          </button>
        </div>
        <div className="mt-1 flex items-baseline justify-between gap-4">
          <h2
            id="source-drawer-title"
            ref={headingRef}
            tabIndex={-1}
            className="text-[18px]/[26px] font-medium text-ink outline-none"
          >
            {target.label}
          </h2>
          <span className="text-[18px]/[26px] font-medium tabular-nums text-ink">
            {formatMetric(target.value, target.unit)}
          </span>
        </div>
        {filing && (
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px]/[18px] text-ink-muted">
            <span className="font-mono text-ink-secondary">{filing.form}</span>
            <span>Filed {formatDate(filing.filedAt)}</span>
            <a
              href={filing.url}
              target="_blank"
              rel="noopener noreferrer"
              className="ml-auto inline-flex items-center gap-1 rounded text-brand outline-none hover:underline hover:underline-offset-4 focus-visible:ring-2 focus-visible:ring-focus"
            >
              View on SEC
              <ExternalLink className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden />
            </a>
          </div>
        )}
      </header>

      <div className="flex-1 overflow-y-auto p-6">
        {passage.isPending ? (
          <div aria-busy="true" aria-label="Loading passage" className="space-y-3">
            <div className="h-4 w-full rounded bg-subtle" />
            <div className="h-4 w-11/12 rounded bg-subtle" />
            <div className="h-4 w-3/4 rounded bg-subtle" />
          </div>
        ) : passage.error ? (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-lg bg-error-bg px-4 py-3 text-[14px]/[20px] text-error"
          >
            <CircleAlert className="h-4 w-4 shrink-0" strokeWidth={1.5} />
            {passage.error instanceof ApiError
              ? passage.error.message
              : "Could not load the passage"}
          </div>
        ) : (
          // Remount per quote so the highlight fades in fresh each time.
          <PassageText
            key={`${passage.data.id}:${target.source.quote}`}
            passage={passage.data}
            quote={target.source.quote}
          />
        )}
      </div>
    </>
  );
}

function PassageText({ passage, quote }: { passage: Passage; quote: string }) {
  const markRef = useRef<HTMLElement>(null);
  const [revealed, setRevealed] = useState(false);
  const start = passage.text.indexOf(quote);
  const found = start >= 0;

  useEffect(() => {
    if (!found) return;
    // Let the text paint first, then bring the quote into view and fade it in.
    const frame = requestAnimationFrame(() => {
      markRef.current?.scrollIntoView({ block: "center", behavior: "smooth" });
      setRevealed(true);
    });
    return () => cancelAnimationFrame(frame);
  }, [found]);

  return (
    <div>
      {passage.section && (
        <p className="mb-3 text-[12px]/[16px] text-ink-muted">{passage.section}</p>
      )}
      {!found && (
        <div
          role="status"
          className="mb-4 flex items-center gap-2 rounded-lg bg-warning-bg px-3 py-2 text-[13px]/[18px] text-warning"
        >
          <CircleAlert className="h-4 w-4 shrink-0" strokeWidth={1.5} />
          Quote not found verbatim in this passage
        </div>
      )}
      <p className="max-w-[60ch] font-mono text-[13px]/[22px] whitespace-pre-wrap text-ink-secondary">
        {found ? (
          <>
            {passage.text.slice(0, start)}
            <mark
              ref={markRef}
              className={`rounded-sm px-0.5 text-ink transition-[background-color,box-shadow] duration-[250ms] ease-out [box-decoration-break:clone] ${
                revealed
                  ? "bg-info-bg shadow-[inset_2px_0_0_var(--accent-primary)]"
                  : "bg-transparent shadow-none"
              }`}
            >
              {quote}
            </mark>
            {passage.text.slice(start + quote.length)}
          </>
        ) : (
          passage.text
        )}
      </p>
    </div>
  );
}
