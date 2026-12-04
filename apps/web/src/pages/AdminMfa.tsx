import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import AuthShell from "../components/AuthShell";
import { Alert } from "../components/ui";
import { supabase } from "../lib/supabase";

export default function AdminMfa() {
  const navigate = useNavigate();
  const [factors, setFactors] = useState<{id: string; label: string}[]>([]);
  const [factorId, setFactorId] = useState("");
  const [secret, setSecret] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let mounted = true;
    async function load() {
      try {
        const { data, error } = await supabase.auth.mfa.listFactors();
        if (error) throw error;
        if (!mounted) return;
        const verified = data.totp.filter((factor) => factor.status === "verified")
          .map((factor, i) => ({id: factor.id, label: factor.friendly_name || "Authenticator " + (i + 1)}));
        setFactors(verified);
        setFactorId(verified[0]?.id ?? "");
        setReady(true);
      } catch {
        if (mounted) setError("Could not load your authenticator settings. Reload and try again.");
      } finally {
        if (mounted) setBusy(false);
      }
    }
    void load();
    return () => { mounted = false; };
  }, []);

  async function enroll() {
    if (busy || !ready || factorId) return;
    setBusy(true);
    setError("");
    try {
      const { data, error } = await supabase.auth.mfa.enroll({ factorType: "totp", issuer: "CA Unpacker" });
      if (error) throw error;
      setFactorId(data.id);
      setSecret(data.totp.secret);
    } catch {
      setError("Could not set up an authenticator. Check with your CA Unpacker operator.");
    } finally {
      setBusy(false);
    }
  }

  async function verify(event: FormEvent) {
    event.preventDefault();
    if (busy || !ready || !factorId || !/^\d{6}$/.test(code)) return;
    setBusy(true);
    setError("");
    try {
      const { error } = await supabase.auth.mfa.challengeAndVerify({ factorId, code });
      if (error) throw error;
      setCode("");
      setSecret("");
      navigate("/admin", { replace: true });
    } catch {
      setError("That code could not be verified. Wait for a new code and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Verify your sign-in" subtitle="The operator console requires an authenticator."
      footer={<Link to="/app">Back to the firm dashboard</Link>}>
      {error && <Alert variant="error">{error}</Alert>}
      {!ready && busy && <p role="status">Loading authenticator settings…</p>}
      {ready && !factorId && <button type="button" className="btn btn-ink" disabled={busy} onClick={enroll}>Set up an authenticator</button>}
      {secret && <div className="mb-4"><p>Add a time-based account named CA Unpacker in your authenticator app using this setup key. Do not share it.</p><code className="break-all">{secret}</code></div>}
      {factorId && <form className="space-y-4" onSubmit={verify}>
        {factors.length > 1 && <label className="block">Authenticator <select value={factorId} disabled={busy} onChange={(e) => setFactorId(e.target.value)}>{factors.map((factor) => <option key={factor.id} value={factor.id}>{factor.label}</option>)}</select></label>}
        <label className="block">Six-digit code <input className="block w-full rounded border border-rule px-3 py-2" inputMode="numeric" autoComplete="one-time-code" disabled={busy} required pattern="[0-9]{6}" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} /></label>
        <button className="btn btn-ink" type="submit" disabled={busy || code.length !== 6}>Verify</button>
      </form>}
    </AuthShell>
  );
}
