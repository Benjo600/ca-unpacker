import { type FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import AuthShell from "../components/AuthShell";
import { Alert } from "../components/ui";
import { recoveryCompletionNotice } from "../lib/recoveryCompletion";
import {
  getRecoveryAccountId,
  getRecoveryClient,
  subscribeToRecovery,
  supabase,
} from "../lib/supabase";

export default function ResetPassword() {
  const [accountId, setAccountId] = useState(getRecoveryAccountId);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [passwordChanged, setPasswordChanged] = useState(false);

  useEffect(() => subscribeToRecovery(setAccountId), []);

  async function sendLink(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const { error: requestError } = await supabase.auth.resetPasswordForEmail(
        email.trim(),
        { redirectTo: `${window.location.origin}/reset-password` },
      );
      if (requestError && (!requestError.status || requestError.status === 429 || requestError.status >= 500)) {
        setError("Could not request a reset link. Try again in a few minutes.");
      } else {
        // Keep the same result for unknown accounts to avoid revealing membership.
        setNotice("If that email has an account, a reset link is on its way.");
      }
    } catch {
      setError("Could not request a reset link. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  async function setNewPassword(e: FormEvent) {
    e.preventDefault();
    if (!accountId || busy || passwordChanged) return;
    setError("");
    setNotice("");
    if (password.length < 8 || password !== confirmation) {
      setError("Use at least 8 characters and enter the same password twice.");
      return;
    }
    setBusy(true);
    try {
      const client = getRecoveryClient();
      const { data, error: sessionError } = await client.auth.getSession();
      if (sessionError || data.session?.user.id !== accountId || getRecoveryAccountId() !== accountId) {
        setError("This reset session is no longer active. Request a fresh link.");
        return;
      }
      const { error: updateError } = await client.auth.updateUser({ password });
      if (updateError) {
        setError("Could not change the password. Try a different password or request a new link.");
        return;
      }
      setPasswordChanged(true);
      setPassword("");
      setConfirmation("");
      setNotice(await recoveryCompletionNotice(() => client.auth.signOut()));
    } catch {
      setError("Could not finish the reset. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Reset your password"
      subtitle={passwordChanged
        ? "Your password was changed."
        : accountId ? "Choose a new password for your account." : "Request an email link to set a new password."}
      footer={<Link to="/login" className="font-semibold text-accent">Back to log in</Link>}
    >
      {passwordChanged ? null : accountId ? (
        <form className="space-y-4" onSubmit={setNewPassword}>
          <label className="block">
            New password
            <input className="block w-full rounded border border-rule px-3 py-2" autoComplete="new-password" type="password" required minLength={8} disabled={busy} value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <label className="block">
            Confirm password
            <input className="block w-full rounded border border-rule px-3 py-2" autoComplete="new-password" type="password" required minLength={8} disabled={busy} value={confirmation} onChange={(e) => setConfirmation(e.target.value)} />
          </label>
          <button className="btn btn-ink" disabled={busy} type="submit">Set new password</button>
        </form>
      ) : (
        <form className="space-y-4" onSubmit={sendLink}>
          <label className="block">
            Account email
            <input className="block w-full rounded border border-rule px-3 py-2" autoComplete="email" type="email" required disabled={busy} value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <button className="btn btn-ink" disabled={busy} type="submit">Send reset link</button>
        </form>
      )}
      {error && <Alert variant="error">{error}</Alert>}
      {notice && <p className="mt-3" role="status">{notice}</p>}
    </AuthShell>
  );
}
