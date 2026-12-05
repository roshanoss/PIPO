// Zod mirrors of shared/schemas.ts (read-only contract). Types come from the
// contract; the checks at the bottom break the build if the two drift.
import { z } from "zod";
import type {
  DiffItem,
  DiffVersion,
  Filing,
  Metric,
  Passage,
  Peer,
  PeerMultiple,
  Range,
  ReviewItem,
  Run,
  RunBundle,
  Source,
  Valuation,
} from "@shared/schemas";

export const StageSchema = z.enum([
  "created",
  "ingesting",
  "peers_proposed",
  "extracting",
  "valued",
  "diffed",
  "review",
  "export_ready",
  "exported",
]);

export const RunSchema = z.object({
  id: z.string(),
  company: z.string(),
  cik: z.string(),
  asOf: z.string(),
  mode: z.enum(["backtest", "live"]),
  stage: StageSchema,
});

export const FilingSchema = z.object({
  id: z.string(),
  cik: z.string(),
  form: z.enum(["S-1", "S-1/A", "424B4", "10-K", "10-Q"]),
  filedAt: z.string(),
  url: z.string(),
});

export const PassageSchema = z.object({
  id: z.string(),
  filingId: z.string(),
  section: z.string().optional(),
  text: z.string(),
  charStart: z.number(),
  charEnd: z.number(),
});

export const SourceSchema = z.object({
  filingId: z.string(),
  passageId: z.string(),
  quote: z.string(),
});

export const MetricSchema = z.object({
  id: z.string(),
  entity: z.string(),
  name: z.string(),
  value: z.number(),
  unit: z.string(),
  period: z.string(),
  source: SourceSchema,
  verified: z.boolean(),
  status: z.enum(["ok", "needs_review", "approved", "rejected"]),
});

export const CitationSchema = z.object({
  title: z.string(),
  url: z.string(),
});

export const PeerSchema = z.object({
  id: z.string(),
  company: z.string(),
  cik: z.string(),
  ipoDate: z.string(),
  reason: z.string(),
  citations: z.array(CitationSchema),
  decision: z.enum(["proposed", "approved", "rejected"]),
});

export const RangeSchema = z.object({
  low: z.number(),
  median: z.number(),
  high: z.number(),
});

export const PeerMultipleSchema = z.object({
  peerId: z.string(),
  multiple: z.number(),
  inputs: z.array(MetricSchema),
});

export const ValuationSchema = z.object({
  method: z.enum(["ev_revenue", "ev_ebitda", "price_book", "unsupported"]),
  unsupportedReason: z.string().optional(),
  multiples: RangeSchema.optional(),
  impliedPricePerShare: RangeSchema.optional(),
  peerMultiples: z.array(PeerMultipleSchema),
  actualIpoPrice: z.number().optional(),
});

export const DiffVersionSchema = z.object({
  filingId: z.string(),
  value: z.number(),
  source: SourceSchema,
});

export const DiffItemSchema = z.object({
  id: z.string(),
  metricName: z.string(),
  kind: z.enum(["changed", "tie_out_fail", "inconsistent"]),
  note: z.string(),
  versions: z.array(DiffVersionSchema),
});

export const ReviewItemSchema = z.object({
  id: z.string(),
  runId: z.string(),
  kind: z.enum(["peer", "metric", "diff"]),
  refId: z.string(),
  reason: z.string(),
  status: z.enum(["open", "resolved"]),
  resolvedBy: z.string().optional(),
  resolvedAt: z.string().optional(),
});

export const RunBundleSchema = z.object({
  run: RunSchema,
  filings: z.array(FilingSchema),
  passages: z.array(PassageSchema),
  metrics: z.array(MetricSchema),
  peers: z.array(PeerSchema),
  valuation: ValuationSchema,
  diffItems: z.array(DiffItemSchema),
  reviewItems: z.array(ReviewItemSchema),
});

// Compile-time contract checks: each schema must infer exactly the shared type.
type Equals<A, B> =
  (<T>() => T extends A ? 1 : 2) extends <T>() => T extends B ? 1 : 2
    ? true
    : false;
type Assert<T extends true> = T;

export type ContractChecks = [
  Assert<Equals<z.infer<typeof RunSchema>, Run>>,
  Assert<Equals<z.infer<typeof FilingSchema>, Filing>>,
  Assert<Equals<z.infer<typeof PassageSchema>, Passage>>,
  Assert<Equals<z.infer<typeof SourceSchema>, Source>>,
  Assert<Equals<z.infer<typeof MetricSchema>, Metric>>,
  Assert<Equals<z.infer<typeof PeerSchema>, Peer>>,
  Assert<Equals<z.infer<typeof RangeSchema>, Range>>,
  Assert<Equals<z.infer<typeof PeerMultipleSchema>, PeerMultiple>>,
  Assert<Equals<z.infer<typeof ValuationSchema>, Valuation>>,
  Assert<Equals<z.infer<typeof DiffVersionSchema>, DiffVersion>>,
  Assert<Equals<z.infer<typeof DiffItemSchema>, DiffItem>>,
  Assert<Equals<z.infer<typeof ReviewItemSchema>, ReviewItem>>,
  Assert<Equals<z.infer<typeof RunBundleSchema>, RunBundle>>,
];
