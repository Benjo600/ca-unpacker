import { defaultSignedInPath, isSafeNextPath } from "./admin";

export async function pathAfterAuth(searchParams: URLSearchParams): Promise<string> {
  const next = searchParams.get("next");
  if (isSafeNextPath(next)) {
    return next;
  }

  return defaultSignedInPath();
}
