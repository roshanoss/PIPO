// The only module that talks to the backend. With NEXT_PUBLIC_API_URL unset it
// serves shared/fixtures/run_demo.json; switching to the API changes nothing else.
import { z } from "zod";
import type {
  Passage,
  Peer,
  PeerDecision,
  ReviewItem,
  Run,
  RunBundle,
  RunMode,
  Stage,
} from "@shared/schemas";
import demoFixture from "@shared/fixtures/run_demo.json";
import figFixture from "@shared/fixtures/run_fig.json";
import {
  PassageSchema,
  PeerSchema,
  ReviewItemSchema,
  RunBundleSchema,
  RunSchema,
  StageSchema,
} from "@/lib/schemas";

const API_URL = process.env.NEXT_PUBLIC_API_URL;

export const isFixtureMode = !API_URL;

export type ApiErrorKind =
  | "not_found"
  | "conflict"
  | "network"
  | "invalid_response";

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status?: number;
  readonly body?: unknown;

  constructor(
    kind: ApiErrorKind,
    message: string,
    options: { status?: number; body?: unknown } = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = options.status;
    this.body = options.body;
  }
}

function parse<T>(schema: z.ZodType<T>, data: unknown): T {
  const result = schema.safeParse(data);
  if (!result.success) {
    throw new ApiError(
      "invalid_response",
      `Unexpected data from the server: ${z.prettifyError(result.error)}`,
    );
  }
  return result.data;
}

const fixtures: Record<string, unknown> = { run_demo: demoFixture, run_fig: figFixture };
const fixtureBundles = new Map<string, RunBundle>();

function fixtureRun(runId: string): RunBundle {
  const raw = fixtures[runId];
  if (!raw) throw new ApiError("not_found", "Run not found");
  let bundle = fixtureBundles.get(runId);
  if (!bundle) {
    bundle = parse(RunBundleSchema, raw);
    if (bundle.run.id !== runId) throw new ApiError("invalid_response", "Fixture run ID mismatch");
    fixtureBundles.set(runId, bundle);
  }
  return bundle;
}

function fixtureContaining(find: (bundle: RunBundle) => boolean): RunBundle | undefined {
  for (const runId of Object.keys(fixtures)) {
    const bundle = fixtureRun(runId);
    if (find(bundle)) return bundle;
  }
}

interface RequestOptions {
  method?: "GET" | "POST";
  body?: unknown;
}

// FastAPI puts error payloads under `detail`; prefer its message when present.
function detailMessage(body: unknown): string | undefined {
  if (typeof body !== "object" || body === null || !("detail" in body)) return;
  const detail = (body as { detail: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (typeof detail === "object" && detail !== null && "message" in detail) {
    const message = (detail as { message: unknown }).message;
    if (typeof message === "string") return message;
  }
}

async function request<T>(
  path: string,
  schema: z.ZodType<T>,
  { method = "GET", body }: RequestOptions = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers: {
        Accept: "application/json",
        ...(body !== undefined && { "Content-Type": "application/json" }),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("network", "Could not reach the server");
  }

  const payload: unknown = await response.json().catch(() => undefined);

  if (!response.ok) {
    const status = response.status;
    const message = detailMessage(payload);
    if (status === 404) {
      throw new ApiError("not_found", message ?? "Not found", { status, body: payload });
    }
    if (status === 409) {
      throw new ApiError("conflict", message ?? "Request blocked", { status, body: payload });
    }
    throw new ApiError("network", message ?? `Server error (${status})`, {
      status,
      body: payload,
    });
  }

  return parse(schema, payload);
}

export async function getRunBundle(runId: string): Promise<RunBundle> {
  if (isFixtureMode) return fixtureRun(runId);
  return request(`/runs/${encodeURIComponent(runId)}`, RunBundleSchema);
}

const RunEventSchema = z.object({
  id: z.string(), runId: z.string(), stage: StageSchema,
  message: z.string(), at: z.string(),
});

export function subscribeRun(runId: string, receive: (message: string) => void, refresh: () => void) {
  if (!API_URL) return;
  const seen = new Set<string>();
  let source: EventSource;
  let retry: ReturnType<typeof setTimeout>;
  function connect() {
    source = new EventSource(`${API_URL}/runs/${encodeURIComponent(runId)}/events`);
    let terminal = false;
    source.onmessage = ({ data }) => {
      let raw: unknown;
      try { raw = JSON.parse(data); } catch { return; }
      const parsed = RunEventSchema.safeParse(raw);
      if (!parsed.success || parsed.data.runId !== runId) return;
      const event = parsed.data;
      terminal = ["review", "export_ready", "exported"].includes(event.stage);
      if (seen.has(event.id)) return;
      seen.add(event.id);
      receive(event.message);
      refresh();
    };
    source.addEventListener("done", () => {
      source.close();
      refresh();
      if (!terminal) retry = setTimeout(connect, 1500);
    });
  }
  connect();
  return () => { clearTimeout(retry); source.close(); };
}

export async function getPassage(passageId: string): Promise<Passage> {
  if (isFixtureMode) {
    const passage = fixtureContaining((bundle) => bundle.passages.some((p) => p.id === passageId))
      ?.passages.find((p) => p.id === passageId);
    if (!passage) throw new ApiError("not_found", "Passage not found");
    return passage;
  }
  return request(`/passages/${encodeURIComponent(passageId)}`, PassageSchema);
}

// ---- Mutations -------------------------------------------------------------
// Fixture mode mirrors backend/core/app.py in memory (reset on reload), with
// immutable updates so the query cache sees new objects.

const ANALYST = "analyst";

function updateFixture(runId: string, update: (bundle: RunBundle) => RunBundle): void {
  fixtureBundles.set(runId, update(fixtureRun(runId)));
}

function refreshFixtureStage(bundle: RunBundle): RunBundle {
  const frozen: Stage[] = ["created", "ingesting", "exported"];
  if (frozen.includes(bundle.run.stage)) return bundle;
  if (bundle.reviewItems.some((item) => item.status === "open")) return bundle;
  return { ...bundle, run: { ...bundle.run, stage: "export_ready" } };
}

function blockedMessage(openCount: number): string {
  return `Export blocked: ${openCount} review ${openCount === 1 ? "item" : "items"} still open.`;
}

export async function resolveReviewItem(itemId: string): Promise<ReviewItem> {
  if (!isFixtureMode) {
    return request(`/queue/${encodeURIComponent(itemId)}/resolve`, ReviewItemSchema, {
      method: "POST",
      body: { resolvedBy: ANALYST },
    });
  }
  const owner = fixtureContaining((bundle) => bundle.reviewItems.some((item) => item.id === itemId));
  const current = owner?.reviewItems.find((item) => item.id === itemId);
  if (!owner || !current) throw new ApiError("not_found", "Review item not found");
  if (current.status === "resolved") return current;

  const resolved: ReviewItem = {
    ...current,
    status: "resolved",
    resolvedBy: ANALYST,
    resolvedAt: new Date().toISOString(),
  };
  updateFixture(owner.run.id, (bundle) =>
    refreshFixtureStage({
      ...bundle,
      reviewItems: bundle.reviewItems.map((item) => (item.id === itemId ? resolved : item)),
    }),
  );
  return resolved;
}

const ExportResultSchema = z.object({ ok: z.boolean(), stage: StageSchema });
export type ExportResult = z.infer<typeof ExportResultSchema>;

export async function exportRun(runId: string): Promise<ExportResult> {
  if (!isFixtureMode) {
    return request(`/runs/${encodeURIComponent(runId)}/export`, ExportResultSchema, {
      method: "POST",
    });
  }
  const bundle = fixtureRun(runId);
  const openCount = bundle.reviewItems.filter((item) => item.status === "open").length;
  if (openCount > 0) {
    const message = blockedMessage(openCount);
    throw new ApiError("conflict", message, {
      status: 409,
      body: { detail: { openCount, message } },
    });
  }
  updateFixture(runId, (b) => ({ ...b, run: { ...b.run, stage: "exported" } }));
  return { ok: true, stage: "exported" };
}

export async function decidePeer(
  peerId: string,
  decision: Exclude<PeerDecision, "proposed">,
  reason = "",
): Promise<Peer> {
  if (!isFixtureMode) {
    return request(`/peers/${encodeURIComponent(peerId)}/decision`, PeerSchema, {
      method: "POST",
      body: { decision, reason, resolvedBy: ANALYST },
    });
  }
  const owner = fixtureContaining((bundle) => bundle.peers.some((p) => p.id === peerId));
  const current = owner?.peers.find((p) => p.id === peerId);
  if (!owner || !current) throw new ApiError("not_found", "Peer not found");

  const updated: Peer = { ...current, decision };
  const resolvedAt = new Date().toISOString();
  updateFixture(owner.run.id, (bundle) =>
    refreshFixtureStage({
      ...bundle,
      peers: bundle.peers.map((p) => (p.id === peerId ? updated : p)),
      reviewItems: bundle.reviewItems.map((item) =>
        item.refId === peerId && item.status === "open"
          ? { ...item, status: "resolved", resolvedBy: ANALYST, resolvedAt }
          : item,
      ),
    }),
  );
  return updated;
}

export interface CreateRunInput {
  company: string;
  asOf: string;
  mode: RunMode;
}

export async function createRun(input: CreateRunInput): Promise<Run> {
  if (!isFixtureMode) {
    return request("/runs", RunSchema, { method: "POST", body: input });
  }
  return fixtureRun(input.company.toLowerCase().includes("fig") ? "run_fig" : "run_demo").run;
}
