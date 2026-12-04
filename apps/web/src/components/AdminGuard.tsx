import { Fragment, useEffect, useState, type ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import AuthShell from "./AuthShell";
import { Alert } from "./ui";
import { AdminForbiddenError, AdminMfaRequiredError, fetchAdminOrgs } from "../lib/admin";
import { supabase } from "../lib/supabase";

interface AdminGuardProps {
  children: ReactNode;
}

export default function AdminGuard({ children }: AdminGuardProps) {
  const location = useLocation();
  const [status, setStatus] = useState<
    "loading" | "ok" | "forbidden" | "mfa" | "anon" | "error"
  >("loading");
  const [adminId, setAdminId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let generation = 0;
    let verifiedAccount: string | null = null;

    async function verify(accountId: string, started: number) {
      try {
        await fetchAdminOrgs();
        if (started !== generation) return;
        verifiedAccount = accountId;
        setAdminId(accountId);
        setStatus("ok");
      } catch (err) {
        if (started !== generation) return;
        verifiedAccount = null;
        setAdminId(null);
        if (err instanceof AdminMfaRequiredError) {
          setStatus("mfa");
          return;
        }
        if (err instanceof AdminForbiddenError) {
          setStatus("forbidden");
          return;
        }
        setError(err instanceof Error ? err.message : "Could not verify admin access.");
        setStatus("error");
      }
    }

    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      const accountId = session?.user.id ?? null;
      const started = ++generation;
      if (!accountId) {
        verifiedAccount = null;
        setAdminId(null);
        setStatus("anon");
        return;
      }
      if (accountId !== verifiedAccount) {
        setAdminId(null);
        setStatus("loading");
      }
      void verify(accountId, started);
    });

    return () => {
      generation += 1;
      subscription.unsubscribe();
    };
  }, []);

  if (status === "mfa") return <Navigate to="/admin-mfa" replace />;

  if (status === "loading") {
    return (
      <AuthShell title="Verifying access" subtitle="Checking operator credentials…">
        <div className="flex justify-center py-8">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-rule border-t-accent" />
        </div>
      </AuthShell>
    );
  }

  if (status === "anon") {
    const next = encodeURIComponent(location.pathname);
    return <Navigate to={`/login?next=${next}`} replace />;
  }

  if (status === "error") {
    return (
      <AuthShell
        title="Could not reach the console"
        subtitle="Your session is valid, but the admin API did not respond."
        footer={
          <Link to="/login" className="font-semibold text-accent no-underline">
            Try signing in again
          </Link>
        }
      >
        <Alert variant="error">{error}</Alert>
      </AuthShell>
    );
  }

  if (status === "forbidden") {
    return (
      <AuthShell
        title="Access denied"
        subtitle="This console is restricted to CA Unpacker operators."
        footer={
          <Link to="/app" className="font-semibold text-accent no-underline">
            Open your firm dashboard
          </Link>
        }
      >
        <Alert variant="error">
          This account does not have operator access.
        </Alert>
      </AuthShell>
    );
  }

  return <Fragment key={adminId}>{children}</Fragment>;
}
