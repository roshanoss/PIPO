"use client";

import type { PeerDecision } from "@shared/schemas";
import { formatDate } from "@/lib/format";
import { useDecidePeer, useRunBundle } from "@/lib/queries";
import { PeerCard } from "./peer-card";

const order: Record<PeerDecision, number> = { proposed: 0, approved: 1, rejected: 2 };

interface Props {
  runId: string;
}

export function PeersPanel({ runId }: Props) {
  const { data } = useRunBundle(runId);
  const decide = useDecidePeer(runId);
  if (!data) return null;

  const peers = [...data.peers].sort((a, b) => order[a.decision] - order[b.decision]);
  const count = (d: PeerDecision) => data.peers.filter((p) => p.decision === d).length;
  const multiples = new Map(data.valuation.peerMultiples.map((pm) => [pm.peerId, pm.multiple]));
  const s1 = data.filings
    .filter((f) => f.cik === data.run.cik && f.form === "S-1")
    .sort((a, b) => a.filedAt.localeCompare(b.filedAt))[0];

  return (
    <section aria-labelledby="peers-title" className="space-y-4">
      <div className="flex items-baseline justify-between gap-6">
        <div className="flex items-baseline gap-3">
          <h2 id="peers-title" className="text-[18px]/[26px] font-medium text-ink">
            Peers
          </h2>
          <span className="text-[14px]/[20px] text-ink-muted tabular-nums">
            {count("approved")} approved · {count("proposed")} to decide · {count("rejected")}{" "}
            rejected
          </span>
        </div>
        {s1 && (
          <p className="text-[13px]/[18px] text-ink-muted">
            Peers must have IPO&rsquo;d before the S-1 ({formatDate(s1.filedAt)})
          </p>
        )}
      </div>

      <ul className="grid grid-cols-3 gap-4">
        {peers.map((peer) => (
          <PeerCard
            key={peer.id}
            peer={peer}
            multiple={multiples.get(peer.id)}
            onDecide={(input) => decide.mutate(input)}
            isSaving={decide.isPending && decide.variables?.peerId === peer.id}
          />
        ))}
      </ul>
    </section>
  );
}
