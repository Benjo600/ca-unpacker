import { useEffect, useState } from "react";
import { fetchReleaseHealth, formatDateTime, type ReleaseHealthSummary } from "../../lib/admin";

export default function ReleaseHealth() {
  const [summary, setSummary] = useState<ReleaseHealthSummary | null>(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const request = new AbortController();
    setLoading(true);
    setError(false);
    fetchReleaseHealth(request.signal)
      .then((value) => { if (!request.signal.aborted) setSummary(value); })
      .catch(() => { if (!request.signal.aborted) { setSummary(null); setError(true); } })
      .finally(() => { if (!request.signal.aborted) setLoading(false); });
    return () => request.abort();
  }, [refresh]);

  return (
    <section className="docket docket-wide" style={{ margin: "24px 0" }} aria-label="Release adoption">
      <div className="page-head">
        <div>
          <h2>Release adoption</h2>
          <p className="muted">Versions reported at check-in. These counts do not measure update failures or live connections.</p>
        </div>
        <button type="button" className="btn" disabled={loading} onClick={() => setRefresh((n) => n + 1)}>Refresh adoption</button>
      </div>
      {loading && <p role="status" className="muted">Loading device check-ins…</p>}
      {error && <p role="alert" className="error">Release adoption is unavailable. Select Refresh adoption to try again. Release controls still work.</p>}
      {!loading && summary && (
        <>
          <p>Devices seen in the last {summary.window_days} days: <strong>{summary.recent_devices}</strong></p>
          {summary.published_version
            ? <p>On published v{summary.published_version}: <strong>{summary.published_devices} of {summary.recent_devices}</strong></p>
            : <p>No release is currently published.</p>}
          {summary.unknown_version_devices > 0 && <p>Version not reported or unrecognized: {summary.unknown_version_devices}</p>}
          {summary.versions.length > 0 && (
            <table className="w-full text-left">
              <thead><tr><th scope="col">Reported version</th><th scope="col">Devices</th></tr></thead>
              <tbody>
                {summary.versions.map((row) => <tr key={row.version}><td>v{row.version}</td><td>{row.devices}</td></tr>)}
              </tbody>
            </table>
          )}
          {summary.versions_truncated && <p className="muted">Showing the 25 most common versions.</p>}
          <p className="muted">Checked {formatDateTime(summary.as_of)}.</p>
        </>
      )}
    </section>
  );
}
