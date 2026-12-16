import { supabase } from "./supabase";
import { withReleaseCheckDeadline } from "./customerReleaseDeadline";

export type PlanType = "starter" | "pro" | "suspended";

export interface AdminOrg {
  id: string;
  name: string;
  plan: PlanType;
  email: string;
  files_used: number;
  file_limit: number | null;
  last_active_at: string | null;
  device_count: number;
  created_at: string;
}

export interface AdminListResponse {
  orgs: AdminOrg[];
}

export interface AdminDevice {
  id: string;
  app_version: string;
  last_seen_at: string;
  active: boolean;
}

export interface PlanHistoryEntry {
  id: string;
  previous_plan: PlanType;
  new_plan: PlanType;
  actor_email: string;
  created_at: string;
}

export interface AdminFirmDetail {
  org: AdminOrg & { plan_paid_through: string | null };
  devices: AdminDevice[];
  plan_history: PlanHistoryEntry[];
  history_truncated: boolean;
}

export interface AdminUpdatePlanResponse {
  ok: boolean;
  plan: PlanType;
}

function functionsBaseUrl(): string {
  return `${import.meta.env.VITE_SUPABASE_URL}/functions/v1`;
}

async function authHeaders(): Promise<HeadersInit> {
  const {
    data: { session },
  } = await supabase.auth.getSession();

  if (!session?.access_token) {
    throw new Error("Not signed in");
  }

  return {
    Authorization: `Bearer ${session.access_token}`,
    apikey: import.meta.env.VITE_SUPABASE_ANON_KEY ?? "",
    "Content-Type": "application/json",
  };
}

export async function fetchAdminOrgs(): Promise<AdminOrg[]> {
  const res = await fetch(`${functionsBaseUrl()}/admin-list-orgs`, {
    headers: await authHeaders(),
  });

  if (res.status === 403) {
    if (await readErrorMessage(res) === "MFA required") throw new AdminMfaRequiredError();
    throw new AdminForbiddenError();
  }

  if (!res.ok) {
    const body = await res.text();
    throw new Error(body || `Failed to load organizations (${res.status})`);
  }

  const data = (await res.json()) as AdminListResponse;
  return data.orgs;
}

export async function fetchAdminFirm(id: string, signal?: AbortSignal): Promise<AdminFirmDetail> {
  const query = new URLSearchParams({ org_id: id });
  const res = await fetch(`${functionsBaseUrl()}/admin-get-org?${query}`, {
    headers: await authHeaders(),
    signal,
    cache: "no-store",
  });

  if (res.status === 403) throw new AdminForbiddenError();
  if (!res.ok) {
    const message = await readErrorMessage(res);
    throw new Error(message || `Failed to load firm (${res.status})`);
  }
  return (await res.json()) as AdminFirmDetail;
}

export class PlanConflictError extends Error {
  constructor() {
    super("Another admin changed this plan. Review the current plan before saving again.");
    this.name = "PlanConflictError";
  }
}

export async function updateOrgPlan(
  orgId: string,
  plan: PlanType,
  expectedPlan: PlanType,
): Promise<AdminUpdatePlanResponse> {
  const res = await fetch(`${functionsBaseUrl()}/admin-update-plan`, {
    method: "POST",
    headers: await authHeaders(),
    body: JSON.stringify({ org_id: orgId, plan, expected_plan: expectedPlan }),
  });

  if (res.status === 403) {
    throw new AdminForbiddenError();
  }

  if (res.status === 409) throw new PlanConflictError();

  if (!res.ok) {
    const body = await readErrorMessage(res);
    throw new Error(body || `Failed to update plan (${res.status})`);
  }

  return (await res.json()) as AdminUpdatePlanResponse;
}

export class PlanDateConflictError extends Error {}

export async function updateOrgPlanDate(orgId: string, paidThrough: string | null, expected: string | null) {
  const res = await fetch(`${functionsBaseUrl()}/admin-update-plan`, {
    method: "POST", headers: await authHeaders(),
    body: JSON.stringify({ org_id: orgId, paid_through: paidThrough, expected_paid_through: expected }),
  });
  if (res.status === 403) throw new AdminForbiddenError();
  if (res.status === 409) throw new PlanDateConflictError("The date changed. Reload the firm before saving.");
  if (!res.ok) throw new Error(await readErrorMessage(res) || "Could not save the paid-through date.");
  const data = (await res.json()) as { plan_paid_through: string | null };
  return data.plan_paid_through;
}

export class AdminMfaRequiredError extends Error {}

export class AdminForbiddenError extends Error {
  constructor() {
    super("Not an admin");
    this.name = "AdminForbiddenError";
  }
}

export function formatFileLimit(limit: number | null): string {
  return limit === null ? "unlimited" : String(limit);
}

export function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function isActiveWithinDays(
  lastActiveAt: string | null,
  days: number,
): boolean {
  if (!lastActiveAt) return false;
  const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
  return new Date(lastActiveAt).getTime() >= cutoff;
}

export function currentMonthLabel(): string {
  const d = new Date();
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

export async function probeIsAdmin(): Promise<boolean> {
  try {
    await fetchAdminOrgs();
    return true;
  } catch (err) {
    if (err instanceof AdminMfaRequiredError) return true;
    if (err instanceof AdminForbiddenError) return false;
    if (err instanceof Error && err.message === "Not signed in") return false;
    throw err;
  }
}

export function isSafeNextPath(value: string | null): value is string {
  return Boolean(
    value &&
      value.startsWith("/") &&
      !value.startsWith("//") &&
      !value.startsWith("/\\"),
  );
}

export async function defaultSignedInPath(): Promise<string> {
  try {
    return (await probeIsAdmin()) ? "/admin" : "/app";
  } catch {
    return "/app";
  }
}

export const PLAN_LIMITS: Record<PlanType, number | null> = {
  starter: 100,
  pro: null,
  suspended: 0,
};

export function fileLimitForPlan(plan: PlanType): number | null {
  return PLAN_LIMITS[plan];
}

export type ReleaseStatus = "draft" | "published" | "withdrawn";

export interface AppRelease {
  id: string;
  revision: string;
  version: string;
  title: string;
  release_notes: string;
  installer_url: string;
  installer_sha256: string;
  installer_size: number;
  status: ReleaseStatus;
  mandatory: boolean;
  minimum_supported_version: string | null;
  created_by: string | null;
  created_at: string;
  published_by: string | null;
  published_at: string | null;
  withdrawn_by: string | null;
  withdrawn_at: string | null;
}

export interface ReleaseDraft {
  version: string;
  title: string;
  release_notes: string;
  installer_url: string;
  installer_sha256: string;
  installer_size: number;
  mandatory: boolean;
  minimum_supported_version: string | null;
}

export interface AdminListReleasesResponse {
  releases: AppRelease[];
}

export interface AdminReleaseMutationResponse {
  ok: boolean;
  release_id: string;
  status: ReleaseStatus;
}

export class ReleaseConflictError extends Error {
  detail: string | null;

  constructor(detail?: string) {
    super(
      "This release changed since you loaded it, so the action was rejected as a conflict. Reload the releases list and try again.",
    );
    this.name = "ReleaseConflictError";
    this.detail = detail ?? null;
  }
}

async function readErrorMessage(res: Response): Promise<string> {
  const raw = await res.text();
  if (!raw) return "";
  try {
    const parsed = JSON.parse(raw) as { error?: unknown };
    if (typeof parsed?.error === "string") return parsed.error;
  } catch {
    // Not JSON — fall through to the raw body.
  }
  return raw;
}

async function postAdminFunction<T>(
  name: string,
  body: unknown,
  fallbackError: string,
): Promise<T> {
  const res = await fetch(`${functionsBaseUrl()}/${name}`, {
    method: "POST",
    headers: await authHeaders(),
    body: JSON.stringify(body ?? {}),
  });

  if (res.status === 403) {
    throw new AdminForbiddenError();
  }

  if (res.status === 409) {
    throw new ReleaseConflictError(await readErrorMessage(res));
  }

  if (!res.ok) {
    const message = await readErrorMessage(res);
    throw new Error(message || `${fallbackError} (${res.status})`);
  }

  return (await res.json()) as T;
}

export async function fetchReleases(): Promise<AppRelease[]> {
  const data = await postAdminFunction<AdminListReleasesResponse>(
    "admin-list-releases",
    {},
    "Failed to load releases",
  );
  return data.releases;
}

export async function saveReleaseDraft(
  draft: ReleaseDraft,
  id?: string,
): Promise<AdminReleaseMutationResponse> {
  return postAdminFunction<AdminReleaseMutationResponse>(
    "admin-save-release",
    id ? { id, ...draft } : draft,
    "Failed to save the release",
  );
}

export async function publishRelease(
  id: string,
  revision: string,
): Promise<AdminReleaseMutationResponse> {
  return postAdminFunction<AdminReleaseMutationResponse>(
    "admin-publish-release",
    { release_id: id, revision },
    "Failed to publish the release",
  );
}

export async function withdrawRelease(
  id: string,
): Promise<AdminReleaseMutationResponse> {
  return postAdminFunction<AdminReleaseMutationResponse>(
    "admin-withdraw-release",
    { release_id: id },
    "Failed to withdraw the release",
  );
}

export function formatDateTime(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  const rounded = unit === 0 ? String(Math.round(value)) : value.toFixed(1);
  return `${rounded} ${units[unit]}`;
}

export function checksumPrefix(checksum: string | null, length = 10): string {
  if (!checksum) return "—";
  return checksum.slice(0, length);
}

export function installerHost(url: string | null): string {
  if (!url) return "—";
  try {
    return new URL(url).hostname;
  } catch {
    return "—";
  }
}

export interface ReleaseHealthSummary {
  as_of: string;
  window_days: number;
  published_version: string | null;
  recent_devices: number;
  published_devices: number;
  unknown_version_devices: number;
  versions_truncated: boolean;
  versions: Array<{ version: string; devices: number }>;
}

export async function fetchReleaseHealth(signal: AbortSignal): Promise<ReleaseHealthSummary> {
  return withReleaseCheckDeadline(signal, async (requestSignal) => {
    const headers = await authHeaders();
    requestSignal.throwIfAborted();
    const res = await fetch(`${functionsBaseUrl()}/admin-release-health`, {
      headers, signal: requestSignal, cache: "no-store",
    });
    if (res.status === 403) throw new AdminForbiddenError();
    if (!res.ok) throw new Error(await readErrorMessage(res) || "Could not load release adoption");
    return (await res.json()) as ReleaseHealthSummary;
  });
}

export interface AdminSessionIp {
  account_email: string | null;
  session_started_at: string;
  ip_address: string;
}

export async function fetchAdminSessionIps(orgId: string, signal: AbortSignal) {
  const query = new URLSearchParams({ org_id: orgId });
  const res = await fetch(`${functionsBaseUrl()}/admin-session-ips?${query}`, {
    headers: await authHeaders(),
    cache: "no-store",
    signal,
  });
  if (!res.ok) throw new Error(res.status === 401 || res.status === 403
    ? "An admin sign-in with two-factor authentication is required."
    : "Could not load session IPs. Try again.");
  return (await res.json()) as { enabled: boolean; sessions: AdminSessionIp[] };
}
