import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import AuthShell from "../components/AuthShell";
import { defaultSignedInPath } from "../lib/admin";
import { supabase } from "../lib/supabase";

export default function HomeRedirect() {
  const [to, setTo] = useState<string | null>(null);

  useEffect(() => {
    let generation = 0;

    async function resolve(hasSession: boolean) {
      const started = ++generation;
      if (!hasSession) {
        if (started === generation) setTo("/login");
        return;
      }
      try {
        const path = await defaultSignedInPath();
        if (started === generation) setTo(path);
      } catch {
        if (started === generation) setTo("/app");
      }
    }

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, session) => {
      void resolve(Boolean(session));
    });

    return () => {
      generation += 1;
      subscription.unsubscribe();
    };
  }, []);

  if (!to) {
    return (
      <AuthShell title="CA Unpacker" subtitle="Checking your session…">
        <div className="flex justify-center py-8">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-rule border-t-accent" />
        </div>
      </AuthShell>
    );
  }

  return <Navigate to={to} replace />;
}
