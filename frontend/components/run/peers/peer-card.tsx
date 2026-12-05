"use client";

import { useState } from "react";
import { CircleAlert, CircleCheck, CircleX, ExternalLink } from "lucide-react";
import type { Peer, PeerDecision } from "@shared/schemas";
import { formatDate, formatMultiple } from "@/lib/format";
import type { PeerDecisionInput } from "@/lib/queries";
import { CalculatedValue } from "@/components/shared/calculated-value";

interface Props {
  peer: Peer;
  multiple?: number;
  onDecide: (input: PeerDecisionInput) => void;
  isSaving: boolean;
}

export function PeerCard({ peer, multiple, onDecide, isSaving }: Props) {
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const reasonId = `reject-reason-${peer.id}`;

  return (
    <li className={`flex min-h-[218px] flex-col rounded-xl border bg-surface p-5 shadow-[0_8px_24px_-22px_var(--accent-glow)] transition-[border-color,transform,box-shadow] duration-200 motion-safe:hover:-translate-y-0.5 ${peer.decision === "proposed" ? "border-warning" : "border-line"}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[15px]/[22px] text-ink">{peer.company}</p>
          <p className="text-[12px]/[16px] text-ink-muted">
            IPO {formatDate(peer.ipoDate)} ·{" "}
            <span className="whitespace-nowrap">
              CIK <span className="font-mono">{peer.cik}</span>
            </span>
          </p>
        </div>
        <DecisionBadge decision={peer.decision} />
      </div>

      <p className="mt-3 text-[14px]/[20px] text-ink-secondary">{peer.reason}</p>

      {multiple !== undefined && (
        <p className="mt-3 text-[13px]/[18px] text-ink-muted">
          EV / Revenue{" "}
          <CalculatedValue className="text-ink">{formatMultiple(multiple)}</CalculatedValue>
        </p>
      )}

      <ul className="mt-3 space-y-1">
        {peer.citations.map((citation) => (
          <li key={citation.url}>
            <a
              href={citation.url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-start gap-1 rounded text-[13px]/[18px] text-brand outline-none hover:underline hover:underline-offset-4 focus-visible:ring-2 focus-visible:ring-focus"
            >
              {citation.title}
              <ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0" strokeWidth={1.5} aria-hidden />
            </a>
          </li>
        ))}
      </ul>

      {peer.decision === "proposed" && (
        <div className="mt-auto pt-5">
          {rejecting ? (
            <div className="space-y-2">
              <label htmlFor={reasonId} className="sr-only">
                Reason for rejecting {peer.company} (optional)
              </label>
              <input
                id={reasonId}
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Reason (optional)"
                autoFocus
                className="h-9 w-full rounded-lg border border-line bg-elevated px-3 text-[14px]/[20px] text-ink outline-none placeholder:text-ink-muted focus-visible:ring-2 focus-visible:ring-focus"
              />
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={isSaving}
                  onClick={() => onDecide({ peerId: peer.id, decision: "rejected", reason })}
                  className={`${buttonBase} border border-line text-error hover:bg-error-bg`}
                >
                  {isSaving ? "Saving…" : "Confirm reject"}
                </button>
                <button
                  type="button"
                  disabled={isSaving}
                  onClick={() => setRejecting(false)}
                  className={`${buttonBase} text-ink-muted hover:bg-hover hover:text-ink`}
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : (
            <div className="flex gap-2">
              <button
                type="button"
                disabled={isSaving}
                onClick={() => onDecide({ peerId: peer.id, decision: "approved" })}
                className={`${buttonBase} bg-brand text-on-brand hover:bg-brand/90`}
              >
                {isSaving ? "Saving…" : "Approve"}
              </button>
              <button
                type="button"
                disabled={isSaving}
                onClick={() => setRejecting(true)}
                className={`${buttonBase} border border-line text-ink hover:bg-hover`}
              >
                Reject
              </button>
            </div>
          )}
        </div>
      )}
    </li>
  );
}

const buttonBase =
  "h-9 rounded-lg px-3 text-[14px]/[20px] font-medium outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-focus disabled:cursor-wait disabled:opacity-60";

function DecisionBadge({ decision }: { decision: PeerDecision }) {
  const config = {
    approved: { icon: CircleCheck, label: "Approved", className: "text-success" },
    rejected: { icon: CircleX, label: "Rejected", className: "bg-error-bg text-error" },
    proposed: { icon: CircleAlert, label: "Needs decision", className: "bg-warning-bg text-warning" },
  }[decision];
  const Icon = config.icon;
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 rounded px-1.5 py-0.5 text-[12px]/[16px] font-medium ${config.className}`}
    >
      <Icon className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden />
      {config.label}
    </span>
  );
}
