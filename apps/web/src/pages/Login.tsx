import { FormEvent, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { pathAfterAuth } from "../lib/postAuth";
import { supabase } from "../lib/supabase";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const submitting = useRef(false);
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const wantsDesktop = searchParams.get("redirect") === "desktop";

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    setError(null);
    setLoading(true);

    try {
      const { error: signInError } = await supabase.auth.signInWithPassword({ email, password });
      if (signInError) {
        setError("Could not sign in. Check your email and password, or reset your password.");
        return;
      }

      const next = await pathAfterAuth(searchParams);
      navigate(next, { replace: true });
    } catch {
      setError("Could not sign in. Check your connection and try again.");
    } finally {
      submitting.current = false;
      setLoading(false);
    }
  }

  return (
    <div className="center-page">
      <header className="top">
        <div className="wrap">
          <Link to="/" className="brand">
            CA Unpacker
          </Link>
        </div>
      </header>
      <main>
        <div className="docket">
          <h1>Log in</h1>
          <p className="muted">{wantsDesktop ? "Open CA Unpacker on Windows and sign in there with your email and password. This page signs you in to the web dashboard only." : "Sign in to your CA Unpacker account."}</p>
          <form onSubmit={handleSubmit}>
            <div className="field">
              <label htmlFor="email">Email</label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            {error && <p className="error" role="alert">{error}</p>}
            <button type="submit" className="btn btn-ink" disabled={loading}>
              {loading ? "Signing in…" : "Log in"}
            </button>
          </form>
          <p className="muted" style={{ marginTop: 20 }}>
            <Link to="/reset-password">Forgot password?</Link><br />
            New firm? <Link to="/signup">Create account</Link>
          </p>
        </div>
      </main>
    </div>
  );
}
