import { Fragment, useEffect, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import AuthShell from "./AuthShell";
import { supabase } from "../lib/supabase";

interface AuthGuardProps {
  children: ReactNode;
}

export default function AuthGuard({ children }: AuthGuardProps) {
  const location = useLocation();
  const [accountId, setAccountId] = useState<string | null | undefined>();

  useEffect(() => {
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      setAccountId(session?.user.id ?? null);
    });
    return () => subscription.unsubscribe();
  }, []);

  if (accountId === undefined) {
    return (
      <AuthShell title="Signing you in" subtitle="Restoring your session…">
        <div className="flex justify-center py-8">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-rule border-t-accent" />
        </div>
      </AuthShell>
    );
  }

  if (accountId === null) {
    const next = encodeURIComponent(`${location.pathname}${location.search}`);
    return <Navigate to={`/login?next=${next}`} replace />;
  }

  return <Fragment key={accountId}>{children}</Fragment>;
}
