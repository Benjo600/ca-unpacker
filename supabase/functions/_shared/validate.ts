import { errorResponse } from "./cors.ts";

/** Largest JSON body any function accepts. Generous for these endpoints. */
export const MAX_JSON_BODY_BYTES = 64 * 1024;

/**
 * Read at most `limit` bytes of a request body.
 *
 * `await req.json()` buffers whatever the client sent before any check can run.
 * Reading the stream and stopping at the cap keeps a huge or endless body from
 * becoming memory pressure inside the function.
 */
async function readBoundedText(req: Request, limit: number): Promise<string> {
  const reader = req.body?.getReader();
  if (!reader) return "";
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (!value) continue;
      total += value.byteLength;
      if (total > limit) {
        throw errorResponse("Request body is too large", 413);
      }
      chunks.push(value);
    }
  } finally {
    try {
      await reader.cancel();
    } catch {
      // The reader may already be closed; nothing to do.
    }
  }
  const merged = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    merged.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return new TextDecoder().decode(merged);
}

export function rejectExtraKeys(
  body: Record<string, unknown>,
  allowedKeys: string[],
): void {
  for (const key of Object.keys(body)) {
    if (!allowedKeys.includes(key)) {
      throw errorResponse(`Unexpected field: ${key}`, 400);
    }
  }
}

export async function parseJsonBody(req: Request): Promise<Record<string, unknown>> {
  const declared = Number(req.headers.get("content-length") ?? "0");
  if (Number.isFinite(declared) && declared > MAX_JSON_BODY_BYTES) {
    throw errorResponse("Request body is too large", 413);
  }
  const text = await readBoundedText(req, MAX_JSON_BODY_BYTES);
  try {
    const body = JSON.parse(text);
    if (typeof body !== "object" || body === null || Array.isArray(body)) {
      throw errorResponse("Invalid JSON body", 400);
    }
    return body as Record<string, unknown>;
  } catch (err) {
    if (err instanceof Response) throw err;
    throw errorResponse("Invalid JSON body", 400);
  }
}

export function requirePositiveInt(value: unknown, field: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value <= 0) {
    throw errorResponse(`${field} must be a positive integer`, 400);
  }
  return value;
}

export function requireNonNegativeInt(value: unknown, field: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
    throw errorResponse(`${field} must be a non-negative integer`, 400);
  }
  return value;
}

export function requireString(value: unknown, field: string): string {
  if (typeof value !== "string" || value.trim() === "") {
    throw errorResponse(`${field} must be a non-empty string`, 400);
  }
  return value;
}

export function requireUuid(value: unknown, field: string): string {
  if (typeof value !== "string" || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value)) {
    throw errorResponse(`${field} must be a UUID`, 400);
  }
  return value;
}
