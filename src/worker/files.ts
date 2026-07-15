import type { Env } from "./types";

export interface FetchedFile {
  body: ReadableStream | ArrayBuffer;
  contentType: string;
  name?: string;
}

export interface FileStore {
  backend: "r2" | "drive";
  put(name: string, contentType: string, data: ArrayBuffer): Promise<string>;
  get(key: string): Promise<FetchedFile | null>;
}

// Drive when Google creds are configured (production, per plan), else R2
// (local dev + fallback — works with zero external accounts).
export function fileStore(env: Env): FileStore {
  if (env.GOOGLE_REFRESH_TOKEN && env.GOOGLE_CLIENT_ID && env.GOOGLE_CLIENT_SECRET) {
    return new DriveStore(env);
  }
  return new R2Store(env);
}

class R2Store implements FileStore {
  backend = "r2" as const;
  constructor(private env: Env) {}

  async put(name: string, contentType: string, data: ArrayBuffer): Promise<string> {
    const key = `${crypto.randomUUID()}-${name}`.slice(0, 200);
    await this.env.FILES.put(key, data, { httpMetadata: { contentType } });
    return key;
  }

  async get(key: string): Promise<FetchedFile | null> {
    const obj = await this.env.FILES.get(key);
    if (!obj) return null;
    return {
      body: obj.body,
      contentType: obj.httpMetadata?.contentType || "application/octet-stream",
    };
  }
}

class DriveStore implements FileStore {
  backend = "drive" as const;
  constructor(private env: Env) {}

  private async accessToken(): Promise<string> {
    const res = await fetch("https://oauth2.googleapis.com/token", {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        client_id: this.env.GOOGLE_CLIENT_ID!,
        client_secret: this.env.GOOGLE_CLIENT_SECRET!,
        refresh_token: this.env.GOOGLE_REFRESH_TOKEN!,
        grant_type: "refresh_token",
      }),
    });
    if (!res.ok) throw new Error(`Google token refresh failed (${res.status}).`);
    return ((await res.json()) as { access_token: string }).access_token;
  }

  async put(name: string, contentType: string, data: ArrayBuffer): Promise<string> {
    const token = await this.accessToken();
    const metadata: Record<string, unknown> = { name };
    if (this.env.DRIVE_ROOT_FOLDER_ID) metadata.parents = [this.env.DRIVE_ROOT_FOLDER_ID];

    const boundary = "portal" + crypto.randomUUID();
    const enc = new TextEncoder();
    const head = enc.encode(
      `--${boundary}\r\ncontent-type: application/json; charset=UTF-8\r\n\r\n` +
        `${JSON.stringify(metadata)}\r\n` +
        `--${boundary}\r\ncontent-type: ${contentType}\r\n\r\n`,
    );
    const tail = enc.encode(`\r\n--${boundary}--`);
    const bytes = new Uint8Array(head.byteLength + data.byteLength + tail.byteLength);
    bytes.set(head, 0);
    bytes.set(new Uint8Array(data), head.byteLength);
    bytes.set(tail, head.byteLength + data.byteLength);

    const res = await fetch(
      "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
      {
        method: "POST",
        headers: {
          authorization: `Bearer ${token}`,
          "content-type": `multipart/related; boundary=${boundary}`,
        },
        body: bytes,
      },
    );
    if (!res.ok) throw new Error(`Drive upload failed (${res.status}).`);
    return ((await res.json()) as { id: string }).id;
  }

  async get(key: string): Promise<FetchedFile | null> {
    const token = await this.accessToken();
    const metaRes = await fetch(
      `https://www.googleapis.com/drive/v3/files/${key}?fields=name,mimeType`,
      { headers: { authorization: `Bearer ${token}` } },
    );
    const meta = metaRes.ok ? ((await metaRes.json()) as { name?: string; mimeType?: string }) : {};
    const res = await fetch(`https://www.googleapis.com/drive/v3/files/${key}?alt=media`, {
      headers: { authorization: `Bearer ${token}` },
    });
    if (!res.ok || !res.body) return null;
    return {
      body: res.body,
      contentType: meta.mimeType || "application/octet-stream",
      name: meta.name,
    };
  }
}
