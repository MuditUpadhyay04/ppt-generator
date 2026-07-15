import type { Env } from "./types";
import { role } from "./auth";
import { err } from "./util";
import * as jobs from "./jobs";

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname;

    // Non-API paths: serve the static SPA (hash routing handles the rest).
    if (!path.startsWith("/api/")) {
      return env.ASSETS.fetch(request);
    }

    // Every API call needs a valid link token.
    const r = role(request, env);
    if (!r) return err(401, "Missing or invalid access token.");

    const method = request.method;

    try {
      if (path === "/api/jobs") {
        if (method === "GET") return jobs.list(env);
        if (method === "POST") return jobs.create(request, env, ctx);
        return err(405, "Method not allowed.");
      }

      const m = path.match(/^\/api\/jobs\/([A-Za-z0-9_]+)(\/[a-z]+)?$/);
      if (m) {
        const id = m[1];
        const sub = m[2] || "";

        if (sub === "" && method === "GET") return jobs.get(id, env);
        if (sub === "/messages" && method === "POST") return jobs.message(id, request, env, r, ctx);

        // Operator-only from here down.
        const operatorOnly = ["/file", "/stage", "/result", "/fail"];
        if (operatorOnly.includes(sub) && r !== "operator") {
          return err(403, "Operator only.");
        }
        if (sub === "/file" && method === "GET") return jobs.file(id, env);
        if (sub === "/stage" && method === "POST") return jobs.stage(id, request, env);
        if (sub === "/result" && method === "POST") return jobs.result(id, request, env, ctx);
        if (sub === "/fail" && method === "POST") return jobs.fail(id, request, env);
      }

      return err(404, "Not found.");
    } catch (e) {
      return err(500, e instanceof Error ? e.message : "Server error.");
    }
  },
};
