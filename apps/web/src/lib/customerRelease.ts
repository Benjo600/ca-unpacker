import { withReleaseCheckDeadline } from "./customerReleaseDeadline";
import { supabase } from "./supabase";
import { parseCustomerRelease, type CustomerRelease } from "./customerReleaseManifest";
export type { CustomerRelease } from "./customerReleaseManifest";

export async function fetchCustomerRelease(signal: AbortSignal): Promise<CustomerRelease | null> {
  return withReleaseCheckDeadline(signal, async (requestSignal) => {
    const { data: { session }, error } = await supabase.auth.getSession();
    requestSignal.throwIfAborted();
    if (error || !session?.access_token) throw new Error("Sign in to see Windows downloads.");
    const res = await fetch(`${import.meta.env.VITE_SUPABASE_URL}/functions/v1/latest-release`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${session.access_token}`,
        apikey: import.meta.env.VITE_SUPABASE_ANON_KEY ?? "",
      },
      cache: "no-store",
      signal: requestSignal,
    });
    if (!res.ok) throw new Error("Could not check the published Windows release.");
    return parseCustomerRelease((await res.json())?.release);
  });
}
