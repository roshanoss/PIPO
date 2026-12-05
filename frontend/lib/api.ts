// The only module that talks to the backend. With NEXT_PUBLIC_API_URL unset it
// serves shared/fixtures/run_demo.json; switching to the API changes nothing else.
import { z } from "zod";
import type { Passage, RunBundle } from "@shared/schemas";
import fixture from "@shared/fixtures/run_demo.json";
import { PassageSchema, RunBundleSchema } from "@/lib/schemas";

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

let fixtureBundle: RunBundle | undefined;

function loadFixture(): RunBundle {
  fixtureBundle ??= parse(RunBundleSchema, fixture);
  return fixtureBundle;
}

function fixtureRun(runId: string): RunBundle {
  const bundle = loadFixture();
  if (runId !== bundle.run.id) {
    throw new ApiError("not_found", "Run not found");
  }
  return bundle;
}

async function request<T>(path: string, schema: z.ZodType<T>): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new ApiError("network", "Could not reach the server");
  }

  const body: unknown = await response.json().catch(() => undefined);

  if (!response.ok) {
    const status = response.status;
    if (status === 404) {
      throw new ApiError("not_found", "Not found", { status, body });
    }
    if (status === 409) {
      throw new ApiError("conflict", "Request blocked", { status, body });
    }
    throw new ApiError("network", `Server error (${status})`, { status, body });
  }

  return parse(schema, body);
}

export async function getRunBundle(runId: string): Promise<RunBundle> {
  if (isFixtureMode) return fixtureRun(runId);
  return request(`/runs/${encodeURIComponent(runId)}`, RunBundleSchema);
}

export async function getPassage(passageId: string): Promise<Passage> {
  if (isFixtureMode) {
    const passage = loadFixture().passages.find((p) => p.id === passageId);
    if (!passage) throw new ApiError("not_found", "Passage not found");
    return passage;
  }
  return request(`/passages/${encodeURIComponent(passageId)}`, PassageSchema);
}
