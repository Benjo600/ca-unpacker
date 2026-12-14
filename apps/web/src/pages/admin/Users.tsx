import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import PlanBadge from "../../components/PlanBadge";
import {
  fetchAdminOrgs,
  formatDate,
  formatFileLimit,
  type AdminOrg,
} from "../../lib/admin";

export default function Users() {
  const [orgs, setOrgs] = useState<AdminOrg[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    fetchAdminOrgs()
      .then((rows) => {
        if (active) setOrgs(rows);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load firms");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [attempt]);

  return (
    <div>
      <header className="mb-8">
        <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-accent">
          Accounts
        </p>
        <h1 className="font-display mt-2 text-4xl tracking-tight text-ink">
          Firms
        </h1>
        <p className="mt-2 text-sm text-mute">
          Open a firm to see devices, plan controls, and change history.
        </p>
      </header>

      {loading ? (
        <p role="status" className="px-5 py-8 text-sm text-mute">Loading firms…</p>
      ) : error !== null ? (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3">
          <p role="alert" className="text-sm text-bad">{error}</p>
          <button type="button" className="btn btn-tab btn-small mt-3" onClick={() => {
            setError(null);
            setLoading(true);
            setAttempt((prior) => prior + 1);
          }}>
            Retry loading firms
          </button>
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-rule/80 bg-white shadow-card">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead>
                <tr className="border-b border-rule bg-paper-bright text-[10px] font-bold uppercase tracking-wider text-mute">
                  <th className="px-5 py-3.5">Firm</th>
                  <th className="px-5 py-3.5">Email</th>
                  <th className="px-5 py-3.5">Plan</th>
                  <th className="px-5 py-3.5">Usage</th>
                  <th className="px-5 py-3.5">Last active</th>
                  <th className="px-5 py-3.5">Devices</th>
                  <th className="px-5 py-3.5" />
                </tr>
              </thead>
              <tbody className="divide-y divide-rule/80">
                {orgs.map((org) => (
                  <tr
                    key={org.id}
                    className="group transition hover:bg-paper-bright/80"
                  >
                    <td className="px-5 py-4">
                      <Link className="font-semibold text-ink hover:text-accent" to={`/admin/users/${org.id}`}>{org.name}</Link>
                    </td>
                    <td className="px-5 py-4 text-mute">{org.email || "—"}</td>
                    <td className="px-5 py-4">
                      <PlanBadge plan={org.plan} />
                    </td>
                    <td className="tabular-nums px-5 py-4 text-mute">
                      {org.files_used} / {formatFileLimit(org.file_limit)}
                    </td>
                    <td className="px-5 py-4 text-mute">
                      {formatDate(org.last_active_at)}
                    </td>
                    <td className="tabular-nums px-5 py-4 text-mute">
                      {org.device_count}
                    </td>
                    <td className="px-5 py-4 text-mute">
                      <Link to={`/admin/users/${org.id}`} className="inline-flex text-mute hover:text-accent"
                        aria-label={`View ${org.name}`}>
                        <ChevronRight className="h-4 w-4" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {orgs.length === 0 ? (
            <p className="px-5 py-16 text-center text-sm text-mute">
              No firms registered yet.
            </p>
          ) : null}
        </div>
      )}
    </div>
  );
}
