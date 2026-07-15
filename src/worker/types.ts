/// <reference types="@cloudflare/workers-types" />

export interface Env {
  ASSETS: Fetcher;
  DB: D1Database;
  FILES: R2Bucket;

  // Link tokens (secrets)
  UPLOADER_TOKEN: string;
  OPERATOR_TOKEN: string;

  // Google Drive (optional — when present, uploaded files go to Drive)
  DRIVE_ROOT_FOLDER_ID?: string;
  GOOGLE_CLIENT_ID?: string;
  GOOGLE_CLIENT_SECRET?: string;
  GOOGLE_REFRESH_TOKEN?: string;

  // Email (optional, Phase 4)
  RESEND_API_KEY?: string;
  UNCLE_EMAIL?: string;
  OPERATOR_EMAIL?: string;
}
