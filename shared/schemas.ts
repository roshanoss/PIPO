// Shared contracts for PIPO. Field names are camelCase and must match shared/schemas.py exactly.

export type Stage =
  | 'created'
  | 'ingesting'
  | 'peers_proposed'
  | 'extracting'
  | 'valued'
  | 'diffed'
  | 'review'
  | 'export_ready'
  | 'exported';

export type RunMode = 'backtest' | 'live';
export type FormType = 'S-1' | 'S-1/A' | '424B4' | '10-K' | '10-Q';
export type MetricStatus = 'ok' | 'needs_review' | 'approved' | 'rejected';
export type PeerDecision = 'proposed' | 'approved' | 'rejected';
export type ValuationMethod = 'ev_revenue' | 'ev_ebitda' | 'price_book' | 'unsupported';
export type DiffKind = 'changed' | 'tie_out_fail' | 'inconsistent';
export type ReviewKind = 'peer' | 'metric' | 'diff';
export type ReviewStatus = 'open' | 'resolved';

export interface Run {
  id: string;
  company: string;
  cik: string;
  asOf: string; // ISO date
  mode: RunMode;
  stage: Stage;
}

export interface Filing {
  id: string;
  cik: string;
  form: FormType;
  filedAt: string; // ISO date
  url: string;
}

export interface Passage {
  id: string;
  filingId: string;
  section?: string;
  text: string;
  charStart: number;
  charEnd: number;
}

export interface Source {
  filingId: string;
  passageId: string;
  quote: string; // must appear verbatim in the cited Passage.text
}

export interface Metric {
  id: string;
  entity: string;
  name: string;
  value: number;
  unit: string;
  period: string;
  source: Source;
  verified: boolean;
  status: MetricStatus;
}

export interface Citation {
  title: string;
  url: string;
}

export interface Peer {
  id: string;
  company: string;
  cik: string;
  ipoDate: string; // ISO date
  reason: string;
  citations: Citation[];
  decision: PeerDecision;
}

export interface Range {
  low: number;
  median: number;
  high: number;
}

export interface PeerMultiple {
  peerId: string;
  multiple: number;
  inputs: Metric[];
}

export interface Valuation {
  method: ValuationMethod;
  unsupportedReason?: string;
  multiples?: Range;
  impliedPricePerShare?: Range;
  peerMultiples: PeerMultiple[];
  actualIpoPrice?: number;
}

export interface DiffVersion {
  filingId: string;
  value: number;
  source: Source;
}

export interface DiffItem {
  id: string;
  metricName: string;
  kind: DiffKind;
  note: string;
  versions: DiffVersion[];
}

export interface ReviewItem {
  id: string;
  runId: string;
  kind: ReviewKind;
  refId: string;
  reason: string;
  status: ReviewStatus;
  resolvedBy?: string;
  resolvedAt?: string; // ISO datetime
}

// Shape of a full run snapshot, e.g. shared/fixtures/run_demo.json.
export interface RunBundle {
  run: Run;
  filings: Filing[];
  passages: Passage[];
  metrics: Metric[];
  peers: Peer[];
  valuation: Valuation;
  diffItems: DiffItem[];
  reviewItems: ReviewItem[];
}
