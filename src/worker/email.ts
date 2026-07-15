import type { Env } from "./types";

// Fire-and-forget email via Resend. A failure here must never fail the request,
// so everything is wrapped and swallowed. No-op unless RESEND_API_KEY + a
// recipient are configured.
export async function notify(
  env: Env,
  to: string | undefined,
  subject: string,
  text: string,
): Promise<void> {
  try {
    if (!env.RESEND_API_KEY || !to) return;
    await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: {
        authorization: `Bearer ${env.RESEND_API_KEY}`,
        "content-type": "application/json",
      },
      body: JSON.stringify({
        from: "Presentation Portal <onboarding@resend.dev>",
        to,
        subject,
        text,
      }),
    });
  } catch {
    // intentionally ignored
  }
}
