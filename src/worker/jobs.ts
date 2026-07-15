import type { Env } from "./types";
import type { Role } from "./auth";
import { json, err, clean, newJobId } from "./util";
import * as db from "./db";
import { fileStore } from "./files";
import { notify } from "./email";

const ALLOWED_EXT = ["docx", "pdf", "txt", "md"];
const MAX_BYTES = 15 * 1024 * 1024;

export async function list(env: Env): Promise<Response> {
  return json(await db.listJobs(env));
}

export async function get(id: string, env: Env): Promise<Response> {
  const job = await db.getJob(env, id);
  return job ? json(job) : err(404, "Job not found.");
}

export async function create(
  request: Request, env: Env, ctx: ExecutionContext,
): Promise<Response> {
  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return err(400, "Expected a multipart form upload.");
  }
  const file = form.get("file");
  if (!(file instanceof File)) return err(400, "Please attach a document.");

  const ext = (file.name.split(".").pop() || "").toLowerCase();
  if (!ALLOWED_EXT.includes(ext)) {
    return err(400, `Unsupported file type. Allowed: ${ALLOWED_EXT.join(", ")}.`);
  }
  if (file.size === 0) return err(400, "The file is empty.");
  if (file.size > MAX_BYTES) return err(400, "File is larger than 15 MB.");

  const title = clean(form.get("title"), 200) || file.name.replace(/\.[^.]+$/, "");
  const store = fileStore(env);
  const key = await store.put(
    file.name, file.type || "application/octet-stream", await file.arrayBuffer(),
  );

  const id = newJobId();
  await db.createJob(env, {
    id,
    title,
    sourceName: file.name,
    sourceKey: key,
    sourceBackend: store.backend,
    audience: clean(form.get("audience"), 300),
    slideCount: clean(form.get("slideCount"), 40),
    tone: clean(form.get("tone"), 40),
    notes: clean(form.get("notes"), 4000),
  });

  ctx.waitUntil(
    notify(env, env.OPERATOR_EMAIL, "New presentation request",
      `A new document "${title}" was uploaded and is waiting.`),
  );
  return json({ id }, 201);
}

export async function message(
  id: string, request: Request, env: Env, r: Role, ctx: ExecutionContext,
): Promise<Response> {
  const body = await readJson(request);
  const text = clean(body.text, 4000);
  if (!text) return err(400, "Message text is required.");
  const job = await db.getJob(env, id);
  if (!job) return err(404, "Job not found.");

  await db.addMessage(env, id, r, text);
  if (r === "operator") {
    ctx.waitUntil(notify(env, env.UNCLE_EMAIL, "Your presentation has a question", text));
  } else {
    ctx.waitUntil(notify(env, env.OPERATOR_EMAIL, `Reply on "${job.title}"`, text));
  }
  return json(await db.getJob(env, id));
}

export async function stage(id: string, request: Request, env: Env): Promise<Response> {
  const body = await readJson(request);
  const key = clean(body.key, 40);
  const ok = await db.advanceStage(env, id, key);
  if (!ok) return err(400, "Unknown job or stage.");
  return json(await db.getJob(env, id));
}

export async function result(
  id: string, request: Request, env: Env, ctx: ExecutionContext,
): Promise<Response> {
  const body = await readJson(request);
  const url = clean(body.slidesUrl, 2000);
  if (!/^https?:\/\//i.test(url)) return err(400, "A valid https link is required.");
  const job = await db.getJob(env, id);
  if (!job) return err(404, "Job not found.");

  await db.setResult(env, id, url, clean(body.note, 1000));
  ctx.waitUntil(notify(env, env.UNCLE_EMAIL, "Your presentation is ready", url));
  return json(await db.getJob(env, id));
}

export async function fail(id: string, request: Request, env: Env): Promise<Response> {
  const body = await readJson(request);
  const ok = await db.failJob(env, id, clean(body.note, 1000));
  if (!ok) return err(404, "Job not found.");
  return json(await db.getJob(env, id));
}

export async function file(id: string, env: Env): Promise<Response> {
  const row = await db.getJobRow(env, id);
  if (!row || !row.source_key) return err(404, "No source file.");
  const f = await fileStore(env).get(row.source_key);
  if (!f) return err(404, "File not found in storage.");
  const headers = new Headers();
  headers.set("content-type", f.contentType);
  headers.set(
    "content-disposition",
    `attachment; filename="${String(row.source_name || "document").replace(/"/g, "")}"`,
  );
  return new Response(f.body as BodyInit, { headers });
}

async function readJson(request: Request): Promise<Record<string, any>> {
  try {
    return (await request.json()) as Record<string, any>;
  } catch {
    return {};
  }
}
