export const json = (data: unknown, status = 200): Response =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });

export const err = (status: number, message: string): Response =>
  json({ error: message }, status);

export const now = (): string => new Date().toISOString();

// Defense-in-depth: strip ASCII control chars (keep tab/newline/return) and cap
// length. The SPA additionally renders every value as text, never HTML — that's
// the real XSS guard.
export function clean(input: unknown, max = 4000): string {
  const s = typeof input === "string" ? input : "";
  return s.replace(/[\x00-\x08\x0B\x0C\x0E-\x1F]/g, "").trim().slice(0, max);
}

export function newJobId(): string {
  const d = new Date();
  const stamp =
    `${d.getUTCFullYear()}` +
    `${String(d.getUTCMonth() + 1).padStart(2, "0")}` +
    `${String(d.getUTCDate()).padStart(2, "0")}`;
  const rand = Math.random().toString(36).slice(2, 8);
  return `job_${stamp}_${rand}`;
}
