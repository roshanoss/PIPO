"use client";

import type { Metric, RunBundle } from "@shared/schemas";
import { formatDate, formatMultiple } from "@/lib/format";
import { CalculatedValue } from "@/components/shared/calculated-value";
import { fromMetric, ValueCell } from "@/components/shared/value-cell";

const inputColumns = [
  { name: "ipo_price", label: "IPO price" },
  { name: "shares_outstanding_post_ipo", label: "Shares outstanding" },
  { name: "revenue", label: "Revenue" },
] as const;

interface Props {
  bundle: RunBundle;
}

export function PeerMultiplesTable({ bundle }: Props) {
  const { valuation, peers } = bundle;
  const peersById = new Map(peers.map((p) => [p.id, p]));

  return (
    <div className="overflow-hidden rounded-xl border border-line">
      <table className="w-full text-[14px]/[20px] [&_td:not(:first-child)]:whitespace-nowrap">
        <thead className="bg-subtle text-left text-[12px]/[16px] text-ink-muted">
          <tr>
            <th scope="col" className="h-9 px-4 font-medium">Peer</th>
            {inputColumns.map((c) => (
              <th key={c.name} scope="col" className="h-9 px-4 text-right font-medium">
                {c.label}
              </th>
            ))}
            <th scope="col" className="h-9 px-4 text-right font-medium">EV / Revenue</th>
          </tr>
        </thead>
        <tbody>
          {valuation.peerMultiples.map((pm) => {
            const peer = peersById.get(pm.peerId);
            const company = peer?.company ?? pm.peerId;
            return (
              <tr key={pm.peerId} className="h-12 border-t border-line-subtle">
                <td className="px-4">
                  <p className="text-ink">{company}</p>
                  {peer && (
                    <p className="text-[12px]/[16px] text-ink-muted">
                      IPO {formatDate(peer.ipoDate)}
                    </p>
                  )}
                </td>
                {inputColumns.map((c) => {
                  const input: Metric | undefined = pm.inputs.find((m) => m.name === c.name);
                  return (
                    <td key={c.name} className="px-3 text-right">
                      {input ? (
                        <ValueCell {...fromMetric(input, `${company} ${c.label}`)} />
                      ) : (
                        <span className="text-ink-muted">Not extracted</span>
                      )}
                    </td>
                  );
                })}
                <td className="px-4 text-right">
                  <CalculatedValue className="text-ink">{formatMultiple(pm.multiple)}</CalculatedValue>
                </td>
              </tr>
            );
          })}
        </tbody>
        {valuation.multiples && (
          <tfoot className="border-t border-line bg-subtle">
            <tr className="h-11">
              <td className="px-4 text-[12px]/[16px] text-ink-muted" colSpan={inputColumns.length + 1}>
                Peer multiple range (low · median · high)
              </td>
              <td className="px-4 text-right whitespace-nowrap">
                <CalculatedValue className="text-ink-secondary">
                  {formatMultiple(valuation.multiples.low)}
                </CalculatedValue>
                <span className="px-1.5 text-ink-muted">·</span>
                <CalculatedValue className="text-ink">
                  {formatMultiple(valuation.multiples.median)}
                </CalculatedValue>
                <span className="px-1.5 text-ink-muted">·</span>
                <CalculatedValue className="text-ink-secondary">
                  {formatMultiple(valuation.multiples.high)}
                </CalculatedValue>
              </td>
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  );
}
