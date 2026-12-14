// The password change has already succeeded when this runs. A failed sign-out
// must never turn that success into an invitation to reset the password again.
export async function recoveryCompletionNotice(
  signOut: () => Promise<{ error: unknown }>,
): Promise<string> {
  const signInNotice = "Password updated. Sign in with your new password.";
  const cleanupNotice = "Password updated, but automatic sign-out could not be confirmed. Sign out before sharing this browser.";
  try {
    const { error } = await signOut();
    return error ? cleanupNotice : signInNotice;
  } catch {
    return cleanupNotice;
  }
}
