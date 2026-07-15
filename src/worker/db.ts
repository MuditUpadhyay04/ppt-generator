import type { Env } from "./types";
import { now } from "./util";

// The six named stages, in order. Advance only by operator action.
const STAGES: [string, string][] = [
  ["uploaded", "Uploaded"],
  ["reading", "Reading the document"],
  ["designing", "Designing the layout"],
  ["building", "Building slides"],
  ["reviewing", "Reviewing"],
  ["ready", "Ready"],
];

export interface NewJob {
  id: string;
  title: string;
  sourceName: string;
  sourceKey: string;
  sourceBackend: string;
  audience: string;
  slideCount: string;
  tone: string;
  notes: string;
}

export async function createJob(env: Env, j: NewJob): Promise<void> {
  const ts = now();
  await env.DB.batch([
    env.DB.prepare(
      `INSERT INTO jobs
         (id, created_at, title, source_name, source_key, source_backend,
          audience, slide_count, tone, notes, status, needs_info)
       VALUES (?,?,?,?,?,?,?,?,?,?, 'uploaded', 0)`,
    ).bind(
      j.id, ts, j.title, j.sourceName, j.sourceKey, j.sourceBackend,
      j.audience, j.slideCount, j.tone, j.notes,
    ),
    ...STAGES.map(([key, label], i) =>
      env.DB.prepare(
        `INSERT INTO stages (job_id, ord, key, label, at) VALUES (?,?,?,?,?)`,
      ).bind(j.id, i, key, label, i === 0 ? ts : null),
    ),
  ]);
}

export async function getJobRow(env: Env, id: string): Promise<Record<string, any> | null> {
  return await env.DB.prepare("SELECT * FROM jobs WHERE id = ?").bind(id).first();
}

export async function getJob(env: Env, id: string): Promise<Record<string, any> | null> {
  const job = await getJobRow(env, id);
  if (!job) return null;
  const stages = (
    await env.DB.prepare(
      "SELECT key, label, at FROM stages WHERE job_id = ? ORDER BY ord",
    ).bind(id).all()
  ).results as any[];
  const messages = (
    await env.DB.prepare(
      "SELECT sender, text, at FROM messages WHERE job_id = ? ORDER BY id",
    ).bind(id).all()
  ).results as any[];

  return {
    id: job.id,
    createdAt: job.created_at,
    title: job.title,
    sourceFile: { name: job.source_name, hasFile: !!job.source_key },
    context: {
      audience: job.audience,
      slideCount: job.slide_count,
      tone: job.tone,
      notes: job.notes,
    },
    status: job.status,
    needsInfo: !!job.needs_info,
    stages: stages.map((s) => ({ key: s.key, label: s.label, at: s.at })),
    messages: messages.map((m) => ({ from: m.sender, text: m.text, at: m.at })),
    result: { slidesUrl: job.result_url, note: job.result_note },
  };
}

export async function listJobs(env: Env): Promise<any[]> {
  const rows = (
    await env.DB.prepare(
      "SELECT id, title, status, needs_info, created_at FROM jobs ORDER BY created_at DESC",
    ).all()
  ).results as any[];
  return rows.map((r) => ({
    id: r.id,
    title: r.title,
    status: r.status,
    needsInfo: !!r.needs_info,
    createdAt: r.created_at,
  }));
}

export async function addMessage(
  env: Env, id: string, sender: string, text: string,
): Promise<void> {
  const needs = sender === "operator" ? 1 : 0;
  await env.DB.batch([
    env.DB.prepare(
      "INSERT INTO messages (job_id, sender, text, at) VALUES (?,?,?,?)",
    ).bind(id, sender, text, now()),
    env.DB.prepare("UPDATE jobs SET needs_info = ? WHERE id = ?").bind(needs, id),
  ]);
}

export async function advanceStage(env: Env, id: string, key: string): Promise<boolean> {
  const res = await env.DB.prepare(
    "UPDATE stages SET at = ? WHERE job_id = ? AND key = ?",
  ).bind(now(), id, key).run();
  if (!res.meta || res.meta.changes === 0) return false;
  await env.DB.prepare("UPDATE jobs SET status = ? WHERE id = ?").bind(key, id).run();
  return true;
}

export async function setResult(
  env: Env, id: string, url: string, note: string,
): Promise<void> {
  const ts = now();
  await env.DB.batch([
    env.DB.prepare("UPDATE stages SET at = ? WHERE job_id = ? AND at IS NULL").bind(ts, id),
    env.DB.prepare(
      "UPDATE jobs SET result_url = ?, result_note = ?, status = 'ready', needs_info = 0 WHERE id = ?",
    ).bind(url, note, id),
  ]);
}

export async function failJob(env: Env, id: string, note: string): Promise<boolean> {
  const res = await env.DB.prepare(
    "UPDATE jobs SET status = 'failed', result_note = ? WHERE id = ?",
  ).bind(note, id).run();
  return !!res.meta && res.meta.changes > 0;
}
