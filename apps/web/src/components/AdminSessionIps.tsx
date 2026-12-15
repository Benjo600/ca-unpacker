import { useEffect, useState } from "react";
import { fetchAdminSessionIps, type AdminSessionIp } from "../lib/admin";

export default function AdminSessionIps({ orgId }: { orgId: string }) {
  const [show, setShow] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState<"loading" | "ready" | "disabled" | "error">("loading");
  const [error, setError] = useState("");
  const [rows, setRows] = useState<AdminSessionIp[]>([]);

  useEffect(() => {
    if (!show) return;
    const request = new AbortController();
    const timer = setTimeout(() => {
      request.abort();
      setError("The session IP check took too long. Try again.");
      setStatus("error");
    }, 15_000);
    setRows([]);
    setStatus("loading");
    fetchAdminSessionIps(orgId, request.signal).then(({ enabled, sessions }) => {
      if (request.signal.aborted) return;
      setRows(enabled ? sessions : []);
      setStatus(enabled ? "ready" : "disabled");
    }).catch((err) => {
      if (request.signal.aborted) return;
      setError(err instanceof Error ? err.message : "Could not load session IPs.");
      setStatus("error");
    }).finally(() => clearTimeout(timer));
    return () => { clearTimeout(timer); request.abort(); };
  }, [show, orgId, attempt]);

  return (
    <section className="my-5 rounded-xl border border-rule/80 bg-white p-6 shadow-card" aria-labelledby="session-ip-heading">
      <h2 id="session-ip-heading" className="font-bold text-ink">Recent session IPs</h2>
      <p className="mt-1 text-sm text-mute">For sign-in investigations. An IP can be shared or belong to a VPN and does not identify a person on its own.</p>
      <button type="button" className="mt-3 rounded-md border border-rule px-3 py-2 text-sm"
        aria-expanded={show} onClick={() => {
          setRows([]);
          setStatus("loading");
          setShow(!show);
        }}>
        {show ? "Hide session IPs" : "Show session IPs"}
      </button>
      {show && <div className="mt-3">
        {status === "loading" && <p role="status">Checking session IPs…</p>}
        {status === "disabled" && <p role="status">Session IP auditing is not enabled.</p>}
        {status === "error" && <div>
          <p role="alert">{error}</p>
          <button type="button" className="mt-2 underline" onClick={() => setAttempt((n) => n + 1)}>Try again</button>
        </div>}
        {status === "ready" && (rows.length === 0
          ? <p role="status">No recorded IPs for this firm’s recent sessions.</p>
          : <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <caption className="pb-2 text-left text-mute">Up to 20 available sessions started in the last 30 days. Times shown in your local timezone.</caption>
              <thead><tr><th scope="col">Account</th><th scope="col">Session started</th><th scope="col">Reported IP</th></tr></thead>
              <tbody>{rows.map((row, i) => <tr key={i} className="border-t border-rule">
                <td className="px-1 py-2">{row.account_email || "Not reported"}</td>
                <td className="px-1 py-2">{new Date(row.session_started_at).toLocaleString("en-IN")}</td>
                <td className="px-1 py-2 font-mono">{row.ip_address}</td>
              </tr>)}</tbody>
            </table>
          </div>)}
      </div>}
    </section>
  );
}
