import { createClient } from "https://esm.sh/@supabase/supabase-js@2";
import { errorResponse } from "./cors.ts";

export function userClient(req: Request) {
  const auth = req.headers.get("Authorization") ?? "";
  return createClient(
    Deno.env.get("SUPABASE_URL")!,
    Deno.env.get("SUPABASE_ANON_KEY")!,
    { global: { headers: { Authorization: auth } } },
  );
}

export function serviceClient() {
  return createClient(
    Deno.env.get("SUPABASE_URL")!,
    Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,
  );
}

export async function requireUser(req: Request) {
  const supabase = userClient(req);
  const { data, error } = await supabase.auth.getUser();
  if (error || !data.user) {
    throw errorResponse("Unauthorized", 401);
  }
  return { supabase, user: data.user };
}

export async function requireAdmin(req: Request) {
  const token = /^Bearer ([^\s]+)$/i.exec(req.headers.get("Authorization") ?? "")?.[1];
  if (!token) throw errorResponse("Unauthorized", 401);
  const { supabase, user } = await requireUser(req);
  if (!user.email || !user.email_confirmed_at) throw errorResponse("Forbidden", 403);
  const { data: jwt, error: jwtError } = await supabase.auth.getClaims(token);
  if (jwtError || !jwt || jwt.claims.sub !== user.id || jwt.claims.role !== "authenticated") {
    throw errorResponse("Forbidden", 403);
  }
  const { data: grant, error } = await serviceClient()
    .from("admin_account_grants").select("user_id").eq("user_id", user.id).maybeSingle();
  if (error || !grant) throw errorResponse("Forbidden", 403);
  if (jwt.claims.aal !== "aal2") throw errorResponse("MFA required", 403);
  return user;
}

export async function loadUserOrg(userId: string) {
  const admin = serviceClient();
  const { data: profile, error: profileError } = await admin
    .from("profiles")
    .select("org_id")
    .eq("id", userId)
    .single();

  if (profileError || !profile) {
    throw errorResponse("Profile not found", 404);
  }

  const { data: org, error: orgError } = await admin
    .from("organizations")
    .select("plan, plan_paid_through")
    .eq("id", profile.org_id)
    .single();

  if (orgError || !org) {
    throw errorResponse("Organization not found", 404);
  }

  return {
    orgId: profile.org_id as string,
    plan: org.plan as string,
    paidThrough: org.plan_paid_through as string | null,
  };
}
