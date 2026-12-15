import { FormEvent, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import AdminSessionIps from "../../components/AdminSessionIps";
import PlanBadge from "../../components/PlanBadge";
import { Alert, FieldLabel, PrimaryButton, SelectInput, TextInput } from "../../components/ui";
import {
  currentMonthLabel,
  fetchAdminFirm,
  fileLimitForPlan,
  PlanConflictError,
  PlanDateConflictError,
  updateOrgPlanDate,
  formatDate,
  formatFileLimit,
  updateOrgPlan,
  type AdminFirmDetail,
  type PlanType,
} from "../../lib/admin";

function formatDateTime(value: string | null) {
  if (!value) return "Not reported";
  const parsed = new Date(value);
  if (!Number.isFinite(parsed.getTime())) return "Not reported";
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" }).format(parsed);
}

export default function UserDetail() {
  const { id } = useParams<{ id: string }>();
  return id ? <FirmDetail key={id} id={id} /> : <Alert variant="error">Firm not found.</Alert>;
}

function FirmDetail({ id }: { id: string }) {
  const [detail, setDetail] = useState<AdminFirmDetail | null>(null);
  const [plan, setPlan] = useState<PlanType>("starter");
  const [paidThrough, setPaidThrough] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const org = detail?.org;

  function applyDetail(data: AdminFirmDetail) {
    setDetail(data);
    setPlan(data.org.plan);
    setPaidThrough(data.org.plan_paid_through ?? "");
  }

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setMessage(null);
    fetchAdminFirm(id, controller.signal)
      .then((data) => { if (!controller.signal.aborted) applyDetail(data); })
      .catch((err) => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "Failed to load firm.");
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [id, refresh]);

  async function handlePlanSubmit(e: FormEvent) {
    e.preventDefault();
    if (!org || saving || plan === org.plan) return;
    if ((plan === "suspended" || org.plan === "suspended") &&
      !window.confirm(`Change ${org.name} from ${org.plan} to ${plan}?`)) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const saved = await updateOrgPlan(org.id, plan, org.plan);
      setDetail((prev) => prev && {
        ...prev,
        org: { ...prev.org, plan: saved.plan, file_limit: fileLimitForPlan(saved.plan) },
      });
      setPlan(saved.plan);
      setMessage("Plan updated.");
      try {
        applyDetail(await fetchAdminFirm(id));
      } catch {
        setError("Plan saved, but history could not refresh. Reload this firm to see the latest history.");
      }
    } catch (err) {
      if (err instanceof PlanConflictError) {
        try {
          applyDetail(await fetchAdminFirm(id));
        } catch {
          setError("The plan changed. Reload this firm before trying again.");
          return;
        }
      }
      setError(err instanceof Error ? err.message : "Failed to update plan.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDateSubmit(e: FormEvent) {
    e.preventDefault();
    if (!org || saving || (paidThrough || null) === org.plan_paid_through) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const saved = await updateOrgPlanDate(org.id, paidThrough || null, org.plan_paid_through);
      setDetail((prev) => prev && { ...prev, org: { ...prev.org, plan_paid_through: saved } });
      setPaidThrough(saved ?? "");
      setMessage(saved ? "Paid-through date saved." : "Paid-through date cleared.");
    } catch (err) {
      if (err instanceof PlanDateConflictError) {
        try {
          applyDetail(await fetchAdminFirm(id));
          setError("Another admin changed the date. Review the updated value before saving again.");
        } catch { setError(err.message); }
      } else {
        setError(err instanceof Error ? err.message : "Could not save the paid-through date.");
      }
    } finally { setSaving(false); }
  }

  if (loading) {
    return <div className="h-64 animate-pulse rounded-xl bg-rule/40" />;
  }

  if (!org || !detail) {
    return (
      <div>
        <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-bad">
          {error ?? "Firm not found."}
        </p>
        <Link
          to="/admin/users"
          className="mt-4 inline-flex items-center gap-2 text-sm font-semibold text-mute no-underline hover:text-accent"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to firms
        </Link>
      </div>
    );
  }

  const month = currentMonthLabel();

  return (
    <div>
      <Link
        to="/admin/users"
        className="mb-6 inline-flex items-center gap-2 text-sm font-semibold text-mute no-underline hover:text-accent"
      >
        <ArrowLeft className="h-4 w-4" />
        All firms
      </Link>

      <header className="mb-8 flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-accent">
            Firm detail
          </p>
          <h1 className="font-display mt-2 text-4xl tracking-tight text-ink">
            {org.name}
          </h1>
          <p className="mt-1 text-sm text-mute">{org.email}</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <PlanBadge plan={org.plan} />
          <button type="button" disabled={saving} onClick={() => setRefresh((n) => n + 1)}
            className="rounded-lg border border-rule px-3 py-2 text-sm text-mute hover:text-accent">
            Refresh
          </button>
        </div>
      </header>

      {error ? <Alert variant="error">{error}</Alert> : null}
      {message ? (
        <div className="mb-4">
          <Alert variant="success">{message}</Alert>
        </div>
      ) : null}

      <AdminSessionIps orgId={org.id} />

      <div className="grid gap-5 lg:grid-cols-3">
        <section className="rounded-xl border border-rule/80 bg-white p-6 shadow-card lg:col-span-2">
          <h2 className="text-sm font-bold uppercase tracking-wider text-mute">
            Usage · {month}
          </h2>
          <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3">
            <div>
              <p className="text-xs text-mute">Files processed</p>
              <p className="font-display tabular-nums mt-1 text-3xl text-ink">
                {org.files_used}
              </p>
            </div>
            <div>
              <p className="text-xs text-mute">Monthly limit</p>
              <p className="font-display tabular-nums mt-1 text-3xl text-ink">
                {formatFileLimit(org.file_limit)}
              </p>
            </div>
            <div>
              <p className="text-xs text-mute">Devices</p>
              <p className="font-display tabular-nums mt-1 text-3xl text-ink">
                {org.device_count}
              </p>
            </div>
          </div>
        </section>

        <section className="rounded-xl border border-rule/80 bg-white p-6 shadow-card">
          <h2 className="text-sm font-bold uppercase tracking-wider text-mute">
            Account
          </h2>
          <dl className="mt-4 space-y-3 text-sm">
            <div>
              <dt className="text-xs text-mute">Joined</dt>
              <dd className="mt-0.5 font-medium">{formatDate(org.created_at)}</dd>
            </div>
            <div>
              <dt className="text-xs text-mute">Last active</dt>
              <dd className="mt-0.5 font-medium">
                {formatDate(org.last_active_at)}
              </dd>
            </div>
          </dl>
        </section>

        <section className="rounded-xl border border-rule/80 bg-white p-6 shadow-card lg:col-span-3">
          <h2 className="text-sm font-bold uppercase tracking-wider text-mute">
            Plan controls
          </h2>
          <form className="mt-5 max-w-md space-y-5" onSubmit={handlePlanSubmit}>
            <div>
              <FieldLabel htmlFor="plan">Subscription plan</FieldLabel>
              <SelectInput
                id="plan"
                disabled={saving}
                value={plan}
                onChange={(e) => setPlan(e.target.value as PlanType)}
              >
                <option value="starter">Starter</option>
                <option value="pro">Pro</option>
                <option value="suspended">Suspended</option>
              </SelectInput>
            </div>
            <div className="flex flex-wrap gap-3">
              <PrimaryButton
                type="submit"
                disabled={saving || plan === org.plan}
                className="!w-auto px-6"
              >
                {saving ? "Saving…" : "Save plan"}
              </PrimaryButton>

            </div>
          </form>
          <form className="mt-7 max-w-md space-y-4 border-t border-rule pt-5" onSubmit={handleDateSubmit}>
            <div>
              <FieldLabel htmlFor="plan-paid-through">Paid through (UTC)</FieldLabel>
              <TextInput id="plan-paid-through" type="date" min="2000-01-01" max="9999-12-31"
                value={paidThrough} onChange={(e) => setPaidThrough(e.target.value)} disabled={saving}
                aria-describedby="plan-date-help" />
              <p id="plan-date-help" className="mt-2 text-sm text-mute">
                Customers see a notice in the last seven days. Clear the date to turn off notices.
                This does not change access or monthly usage.
              </p>
            </div>
            <PrimaryButton type="submit" disabled={saving || (paidThrough || null) === org.plan_paid_through}
              className="!w-auto px-6">Save date</PrimaryButton>
          </form>
        </section>
        <section className="rounded-xl border border-rule/80 bg-white p-6 shadow-card lg:col-span-3">
          <h2 className="text-sm font-bold uppercase tracking-wider text-mute">Installed devices</h2>
          <p className="mt-2 text-sm text-mute">
            Based on the desktop app’s last check-in, not live online status.
          </p>
          {detail.devices.length === 0 ? <p className="mt-4 text-sm">No devices have checked in.</p> : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[28rem] text-left text-sm">
                <thead className="text-mute">
                  <tr><th scope="col" className="py-2">Device ID</th><th scope="col">Reported version</th>
                    <th scope="col">Last seen</th><th scope="col">Registration</th></tr>
                </thead>
                <tbody>
                  {detail.devices.map((device) => (
                    <tr className="border-t border-rule" key={device.id}>
                      <td className="py-3 font-mono" title={device.id}>{device.id.slice(0, 8)}</td>
                      <td>{device.app_version || "Not reported"}</td>
                      <td>{formatDateTime(device.last_seen_at)}</td>
                      <td>{device.active ? "Check-in recorded" : "No active check-in"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {org.device_count > detail.devices.length && (
                <p className="mt-2 text-xs text-mute">Showing the {detail.devices.length} most recent of {org.device_count} devices.</p>
              )}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-rule/80 bg-white p-6 shadow-card lg:col-span-3">
          <h2 className="text-sm font-bold uppercase tracking-wider text-mute">Plan-change history</h2>
          {detail.plan_history.length === 0 ? (
            <p className="mt-4 text-sm">No recorded changes yet. History starts when this feature is deployed.</p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[30rem] text-left text-sm">
                <thead className="text-mute">
                  <tr><th scope="col" className="py-2">Previous plan</th><th scope="col">New plan</th>
                    <th scope="col">Changed by</th><th scope="col">Time</th></tr>
                </thead>
                <tbody>
                  {detail.plan_history.map((event) => (
                    <tr className="border-t border-rule" key={event.id}>
                      <td className="py-3 capitalize">{event.previous_plan}</td>
                      <td className="capitalize">{event.new_plan}</td>
                      <td>{event.actor_email}</td>
                      <td>{formatDateTime(event.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {detail.history_truncated && <p className="mt-2 text-xs text-mute">Showing the latest {detail.plan_history.length} changes.</p>}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
