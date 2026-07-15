#!/usr/bin/env node
// One-time helper: get a Google Drive refresh token for the Worker.
//
// Prereq (see README §Google Drive): a Google Cloud OAuth client of type
// "Web application" with this exact authorized redirect URI:
//     http://localhost:5590/callback
//
// Run:  GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... npm run token
// (or just `npm run token` and paste them when prompted)

import http from "node:http";
import { createInterface } from "node:readline/promises";
import { stdin, stdout, env, exit } from "node:process";

const PORT = 5590;
const REDIRECT = `http://localhost:${PORT}/callback`;
const SCOPE = "https://www.googleapis.com/auth/drive.file";

const rl = createInterface({ input: stdin, output: stdout });
const clientId = env.GOOGLE_CLIENT_ID || (await rl.question("Google client ID: ")).trim();
const clientSecret = env.GOOGLE_CLIENT_SECRET || (await rl.question("Google client secret: ")).trim();

const authUrl =
  "https://accounts.google.com/o/oauth2/v2/auth?" +
  new URLSearchParams({
    client_id: clientId,
    redirect_uri: REDIRECT,
    response_type: "code",
    scope: SCOPE,
    access_type: "offline",
    prompt: "consent",
  });

console.log(`\nMake sure your OAuth client lists this redirect URI:\n   ${REDIRECT}`);
console.log(`\nOpen this URL, approve, and return here:\n\n   ${authUrl}\n`);

const code = await new Promise((resolve) => {
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, `http://localhost:${PORT}`);
    if (u.pathname === "/callback") {
      res.end("Done — close this tab and return to the terminal.");
      server.close();
      resolve(u.searchParams.get("code"));
    } else {
      res.end("waiting for Google…");
    }
  });
  server.listen(PORT);
});

const res = await fetch("https://oauth2.googleapis.com/token", {
  method: "POST",
  headers: { "content-type": "application/x-www-form-urlencoded" },
  body: new URLSearchParams({
    code,
    client_id: clientId,
    client_secret: clientSecret,
    redirect_uri: REDIRECT,
    grant_type: "authorization_code",
  }),
});
const tok = await res.json();
rl.close();

if (!tok.refresh_token) {
  console.error("\nNo refresh_token returned:", tok);
  console.error(
    "Revoke prior access at https://myaccount.google.com/permissions and rerun.",
  );
  exit(1);
}

console.log(`\n✅ GOOGLE_REFRESH_TOKEN:\n\n   ${tok.refresh_token}\n`);
console.log("Store it:  npx wrangler secret put GOOGLE_REFRESH_TOKEN\n");
