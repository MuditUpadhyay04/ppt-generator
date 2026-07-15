import type { Env } from "./types";

export type Role = "uploader" | "operator";

// The SPA reads the token from the URL hash and sends it as a Bearer header.
export function role(request: Request, env: Env): Role | null {
  const h = request.headers.get("authorization") || "";
  const token = h.startsWith("Bearer ") ? h.slice(7) : "";
  if (!token) return null;
  if (env.OPERATOR_TOKEN && timingSafeEqual(token, env.OPERATOR_TOKEN)) return "operator";
  if (env.UPLOADER_TOKEN && timingSafeEqual(token, env.UPLOADER_TOKEN)) return "uploader";
  return null;
}

function timingSafeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}
