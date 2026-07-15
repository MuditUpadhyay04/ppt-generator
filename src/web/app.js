"use strict";

// Presentation Portal SPA. Two views (uploader / operator), hash-token auth,
// polling. Every piece of user text is rendered via textContent / text nodes —
// never innerHTML — so uploaded titles and messages can't inject markup.

const state = { role: null, token: "", jobId: null, poll: null };
const app = () => document.getElementById("app");

const STATUS_LABEL = {
  uploaded: "Uploaded",
  reading: "Reading the document",
  designing: "Designing the layout",
  building: "Building slides",
  reviewing: "Reviewing",
  ready: "Ready",
  failed: "Couldn't complete",
};

function el(tag, props, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null) continue;
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on") && typeof v === "function") n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  for (const c of kids.flat()) {
    if (c == null || c === false) continue;
    n.appendChild(typeof c === "object" ? c : document.createTextNode(String(c)));
  }
  return n;
}

async function api(path, opts) {
  opts = opts || {};
  const headers = { authorization: "Bearer " + state.token };
  let body;
  if (opts.form) {
    body = opts.form;
  } else if (opts.body !== undefined) {
    headers["content-type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const res = await fetch("/api" + path, { method: opts.method || "GET", headers, body });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Request failed (" + res.status + ").");
  return data;
}

function parseHash() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const role = parts[0] === "o" ? "operator" : parts[0] === "u" ? "uploader" : null;
  const token = parts[1] ? decodeURIComponent(parts[1]) : "";
  const jobId = parts[2] === "j" ? parts[3] || null : null;
  return { role, token, jobId };
}

const base = () => "#/" + (state.role === "operator" ? "o" : "u") + "/" + encodeURIComponent(state.token);
const fmtDate = (iso) => { try { return new Date(iso).toLocaleString(); } catch { return iso || ""; } };
const isTyping = () => {
  const a = document.activeElement;
  return !!a && ["INPUT", "TEXTAREA", "SELECT"].includes(a.tagName);
};
function clearPoll() { if (state.poll) { clearInterval(state.poll); state.poll = null; } }
function showMessage(msg) { app().replaceChildren(el("div", { class: "notice", text: msg })); }

async function render() {
  clearPoll();
  const { role, token, jobId } = parseHash();
  if (!role || !token) return showMessage("This link is missing its access code. Ask for a fresh link.");
  state.role = role; state.token = token; state.jobId = jobId;
  document.getElementById("role-badge").textContent = role === "operator" ? "Operator view" : "";
  if (jobId) renderDetail(); else renderList();
}

async function renderList() {
  let jobs;
  try { jobs = await api("/jobs"); }
  catch (e) { return showMessage(/token/i.test(e.message) ? "This link isn't valid." : e.message); }

  const root = el("div", { class: "list" });
  if (state.role === "uploader") root.appendChild(newPresentationForm());
  if (!jobs.length) {
    root.appendChild(el("div", { class: "empty", text: "No presentations yet — upload a document to get started." }));
  } else {
    for (const j of jobs) root.appendChild(jobCard(j));
  }
  app().replaceChildren(root);
  state.poll = setInterval(() => { if (!isTyping()) renderList(); }, 15000);
}

function jobCard(j) {
  return el("a", { class: "card", href: base() + "/j/" + j.id },
    el("div", { class: "card-title", text: j.title }),
    el("div", { class: "card-meta", text: fmtDate(j.createdAt) }),
    el("div", { class: "card-row" },
      el("span", { class: "pill pill-" + j.status, text: STATUS_LABEL[j.status] || j.status }),
      j.needsInfo ? el("span", { class: "badge", text: "1 question waiting" }) : null,
    ),
  );
}

function field(labelText, control) {
  return el("label", { class: "field" }, el("span", { class: "field-label", text: labelText }), control);
}

function newPresentationForm() {
  const file = el("input", { type: "file", accept: ".docx,.pdf,.txt,.md" });
  const title = el("input", { type: "text", placeholder: "Optional" });
  const audience = el("input", { type: "text", placeholder: "e.g. Potential sponsors" });
  const slide = el("select", {},
    el("option", { value: "operator decides" }, "Let the operator decide"),
    el("option", { value: "<5" }, "Under 5"),
    el("option", { value: "5-10" }, "5–10"),
    el("option", { value: "10-20" }, "10–20"),
  );
  const tone = el("select", {},
    el("option", { value: "formal" }, "Formal"),
    el("option", { value: "friendly" }, "Friendly"),
    el("option", { value: "fun" }, "Fun"),
  );
  const notes = el("textarea", { rows: "3", placeholder: "Optional" });
  const status = el("div", { class: "form-status" });
  const submit = el("button", { class: "btn btn-primary", type: "submit", text: "Create presentation" });

  return el("form", {
    class: "card new-form",
    onsubmit: async (e) => {
      e.preventDefault();
      if (!file.files[0]) { status.textContent = "Please choose a document."; return; }
      const fd = new FormData();
      fd.append("file", file.files[0]);
      fd.append("title", title.value);
      fd.append("audience", audience.value);
      fd.append("slideCount", slide.value);
      fd.append("tone", tone.value);
      fd.append("notes", notes.value);
      submit.disabled = true; status.textContent = "Uploading…";
      try {
        const { id } = await api("/jobs", { method: "POST", form: fd });
        location.hash = base() + "/j/" + id;
      } catch (err) { status.textContent = err.message; submit.disabled = false; }
    },
  },
    el("div", { class: "form-title", text: "New presentation" }),
    field("Document (.docx, .pdf, .txt, .md — max 15 MB)", file),
    field("Title", title),
    field("Who is this presentation for?", audience),
    field("Roughly how many slides?", slide),
    field("Tone", tone),
    field("Anything else I should know?", notes),
    submit, status,
  );
}

async function renderDetail() {
  let job;
  try { job = await api("/jobs/" + state.jobId); }
  catch (e) { return showMessage(e.message); }

  const root = el("div", { class: "detail" });
  root.appendChild(el("a", { class: "back", href: base(), text: "‹ All presentations" }));
  root.appendChild(el("h1", { class: "detail-title", text: job.title }));
  root.appendChild(el("div", { class: "detail-meta", text: "Started " + fmtDate(job.createdAt) }));

  if (job.status === "ready" && job.result.slidesUrl) {
    root.appendChild(el("a", {
      class: "btn btn-open", href: job.result.slidesUrl, target: "_blank", rel: "noopener",
      text: "Open Presentation ↗",
    }));
  }
  if (job.status === "failed") {
    root.appendChild(el("div", { class: "failed-note", text: "Couldn't complete this one. " + (job.result.note || "") }));
  }

  root.appendChild(stepper(job.stages, job.status));
  if (state.role === "operator") root.appendChild(operatorControls(job));
  root.appendChild(thread(job));

  app().replaceChildren(root);
  state.poll = setInterval(() => { if (!isTyping()) renderDetail(); }, 10000);
}

function stepper(stages, status) {
  const lastDone = stages.reduce((acc, s, i) => (s.at ? i : acc), -1);
  const ol = el("ol", { class: "stepper" });
  stages.forEach((s, i) => {
    const done = !!s.at;
    const current = i === lastDone && status !== "ready" && status !== "failed";
    ol.appendChild(el("li", { class: "step" + (done ? " done" : "") + (current ? " current" : "") },
      el("span", { class: "dot", text: done ? "✓" : "" }),
      el("span", { class: "step-label", text: s.label }),
      s.at ? el("span", { class: "step-at", text: fmtDate(s.at) }) : null,
    ));
  });
  return ol;
}

function operatorControls(job) {
  const box = el("div", { class: "ops" });

  const next = job.stages.find((s) => !s.at);
  if (next) {
    box.appendChild(el("button", {
      class: "btn", text: "Advance → " + next.label,
      onclick: () => act(() => api("/jobs/" + job.id + "/stage", { method: "POST", body: { key: next.key } })),
    }));
  }

  box.appendChild(el("button", {
    class: "btn btn-ghost", text: "Download source document",
    onclick: () => downloadSource(job),
  }));

  const url = el("input", { type: "url", placeholder: "https://docs.google.com/presentation/…" });
  box.appendChild(el("div", { class: "ops-row" }, url,
    el("button", {
      class: "btn btn-primary", text: "Attach result & mark Ready",
      onclick: () => { if (url.value.trim()) act(() => api("/jobs/" + job.id + "/result", { method: "POST", body: { slidesUrl: url.value.trim() } })); },
    })));

  const reason = el("input", { type: "text", placeholder: "Reason (optional)" });
  box.appendChild(el("div", { class: "ops-row" }, reason,
    el("button", {
      class: "btn btn-danger", text: "Mark failed",
      onclick: () => act(() => api("/jobs/" + job.id + "/fail", { method: "POST", body: { note: reason.value.trim() } })),
    })));

  return box;
}

function thread(job) {
  const box = el("div", { class: "thread" });
  box.appendChild(el("div", { class: "thread-title", text: "Messages" }));

  const msgs = el("div", { class: "msgs" });
  if (!job.messages.length) msgs.appendChild(el("div", { class: "muted", text: "No messages yet." }));
  for (const m of job.messages) {
    msgs.appendChild(el("div", { class: "msg" + (m.from === state.role ? " mine" : "") },
      el("div", { class: "msg-from", text: m.from === "operator" ? "Operator" : "Uploader" }),
      el("div", { class: "msg-text", text: m.text }),
      el("div", { class: "msg-at", text: fmtDate(m.at) }),
    ));
  }
  box.appendChild(msgs);

  const input = el("textarea", { rows: "2", placeholder: state.role === "operator" ? "Ask a question…" : "Write a reply…" });
  const send = el("button", {
    class: "btn btn-primary", text: "Send",
    onclick: async () => {
      const text = input.value.trim();
      if (!text) return;
      send.disabled = true;
      try { await api("/jobs/" + job.id + "/messages", { method: "POST", body: { text } }); input.value = ""; renderDetail(); }
      catch (e) { alert(e.message); send.disabled = false; }
    },
  });
  box.appendChild(el("div", { class: "composer" }, input, send));
  return box;
}

async function act(fn) {
  try { await fn(); renderDetail(); }
  catch (e) { alert(e.message); }
}

async function downloadSource(job) {
  try {
    const res = await fetch("/api/jobs/" + job.id + "/file", { headers: { authorization: "Bearer " + state.token } });
    if (!res.ok) throw new Error("Download failed.");
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = (job.sourceFile && job.sourceFile.name) || "document";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  } catch (e) { alert(e.message); }
}

window.addEventListener("hashchange", render);
render();
