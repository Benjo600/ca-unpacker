import { createClient } from "@supabase/supabase-js";

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL;
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;

if (!supabaseUrl || !supabaseAnonKey) {
  console.warn(
    "Missing VITE_SUPABASE_URL or VITE_SUPABASE_ANON_KEY — auth will not work until configured.",
  );
}

// A recovery callback is never a normal login session. Older hosted redirect
// allowlists may fall back to the app root; route the recovery callback before
// creating the normal SDK client, without moving its fragment into a query.
if (typeof window !== "undefined" && window.location.pathname !== "/reset-password"
    && new URLSearchParams(window.location.hash.slice(1)).get("type") === "recovery") {
  window.history.replaceState(null, "", `/reset-password${window.location.hash}`);
}
const onRecoveryPage = typeof window !== "undefined" && window.location.pathname === "/reset-password";

const serviceUrl = supabaseUrl ?? "https://placeholder.supabase.co";
const anonKey = supabaseAnonKey ?? "placeholder";

export const supabase = createClient(serviceUrl, anonKey, {
  auth: { detectSessionInUrl: !onRecoveryPage },
});

let recoveryClient: typeof supabase | null = null;
let recoveryAccountId: string | null = null;
const recoveryListeners = new Set<(accountId: string | null) => void>();

export function getRecoveryClient() {
  if (!recoveryClient) {
    recoveryClient = createClient(serviceUrl, anonKey, {
      auth: {
        storageKey: "ca-unpacker-password-recovery",
        detectSessionInUrl: onRecoveryPage,
        persistSession: false,
        autoRefreshToken: false,
      },
    });
    recoveryClient.auth.onAuthStateChange((event, session) => {
      if (event === "PASSWORD_RECOVERY") {
        recoveryAccountId = session?.user.id ?? null;
      } else if (!session || session.user.id !== recoveryAccountId) {
        recoveryAccountId = null;
      }
      for (const listener of recoveryListeners) listener(recoveryAccountId);
    });
  }
  return recoveryClient;
}

// Initialize before React mounts, while the callback fragment is available.
if (onRecoveryPage) getRecoveryClient();

export function getRecoveryAccountId() {
  return recoveryAccountId;
}

export function subscribeToRecovery(listener: (accountId: string | null) => void) {
  recoveryListeners.add(listener);
  listener(recoveryAccountId);
  return () => { recoveryListeners.delete(listener); };
}
