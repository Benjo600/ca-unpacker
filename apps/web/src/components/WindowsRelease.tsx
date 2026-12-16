import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { fetchCustomerRelease, type CustomerRelease } from "../lib/customerRelease";

const CHECK_INTERVAL = 5 * 60 * 1000;

export default function WindowsRelease() {
  const [release, setRelease] = useState<CustomerRelease | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active: AbortController | null = null;
    function refresh() {
      if (active || document.visibilityState === "hidden") return;
      const request = new AbortController();
      active = request;
      fetchCustomerRelease(request.signal)
        .then((data) => {
          if (request.signal.aborted) return;
          setRelease(data);
          setStatus("ready");
        })
        .catch(() => {
          if (request.signal.aborted) return;
          setRelease(null); // never keep offering an installer we could not reconfirm
          setStatus("error");
        })
        .finally(() => { if (active === request) active = null; });
    }
    refresh();
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    const timer = window.setInterval(refresh, CHECK_INTERVAL);
    return () => {
      active?.abort();
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
      window.clearInterval(timer);
    };
  }, [attempt]);

  return (
    <section aria-labelledby="windows-release" className="mb-5 rounded-xl border border-rule/80 bg-white p-6 shadow-card">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 id="windows-release" className="font-bold text-ink">CA Unpacker for Windows</h2>
          {release && <p className="mt-1 text-sm text-mute">Version {release.version} · {release.title}</p>}
          {status === "loading" && <p className="mt-1 text-sm text-mute" role="status">Checking the published release…</p>}
          {status === "ready" && !release && <p className="mt-1 text-sm text-mute" role="status">No Windows installer is available for download yet.</p>}
          {status === "error" && <p className="mt-1 text-sm text-mute" role="status">Windows downloads could not be checked.</p>}
        </div>
        {release && (
          <a href={release.installer_url} rel="noreferrer" className="inline-flex items-center gap-2 rounded-md bg-accent px-4 py-2 text-sm font-semibold text-white">
            <Download size={16} aria-hidden="true" /> Download Windows installer
          </a>
        )}
        {status === "error" && (
          <button type="button" className="rounded-md border border-rule px-4 py-2 text-sm" onClick={() => {
            setStatus("loading");
            setAttempt((x) => x + 1);
          }}>Try again</button>
        )}
      </div>
      {release && (
        <div className="mt-4 text-sm text-mute">
          <p>Already installed? Open the Windows app while signed in to check for updates.</p>
          {release.release_notes && <details className="mt-3">
            <summary>Release notes</summary>
            <p className="mt-2 whitespace-pre-wrap break-words">{release.release_notes}</p>
          </details>}
          <details className="mt-2">
            <summary>Installer size and checksum</summary>
            <p className="mt-2">{release.installer_size.toLocaleString()} bytes</p>
            <p className="break-all font-mono">SHA-256: {release.installer_sha256}</p>
          </details>
        </div>
      )}
    </section>
  );
}
