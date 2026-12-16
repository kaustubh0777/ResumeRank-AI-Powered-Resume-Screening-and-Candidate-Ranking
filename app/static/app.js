const $ = (id) => document.getElementById(id);
const MAX_BYTES = 4 * 1024 * 1024;
let files = [];
let results = [];
let running = false;
let config = {};
let apiKey = "";
try { apiKey = sessionStorage.getItem("groq-key") || ""; } catch { /* storage is blocked */ }

// Text from resumes is always set with textContent, never as HTML.
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function setStatus(text, bad = false) {
  $("status").textContent = text;
  $("status").classList.toggle("bad", bad);
  if (bad && text) $("status").scrollIntoView({ block: "nearest" });
}

function addFiles(list) {
  if (running) return;
  const rejected = [];
  for (const file of list) {
    if (!/\.(pdf|docx)$/i.test(file.name)) rejected.push(`${file.name} is not a PDF or DOCX`);
    else if (file.size > MAX_BYTES) rejected.push(`${file.name} is larger than 4 MB`);
    else if (!files.some((f) => f.name === file.name && f.size === file.size)) files.push(file);
  }
  setStatus(rejected.join(". "), true);
  renderFiles();
}

function renderFiles() {
  $("count").textContent = files.length ? `(${files.length} added)` : "";
  $("file-list").replaceChildren(...files.map((file) => {
    const item = el("li", null);
    const remove = el("button", "Remove", "remove");
    remove.type = "button";
    remove.disabled = running;
    remove.setAttribute("aria-label", `Remove ${file.name}`);
    remove.onclick = () => { files = files.filter((f) => f !== file); renderFiles(); };
    item.append(el("span", file.name), remove);
    return item;
  }));
}

async function api(path, options) {
  options.headers = { ...options.headers, "X-Access-Code": encodeURIComponent($("code").value) };
  if (apiKey) options.headers["X-Groq-Key"] = apiKey;
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("Could not reach the server.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body && typeof body.detail === "string" ? body.detail : "Request failed. Please try again.";
    throw Object.assign(new Error(detail), { status: response.status });
  }
  return body;
}

// Large batches can hit the AI rate limit, so wait for it to reset and try again.
async function apiWithRetry(path, options) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await api(path, options);
    } catch (error) {
      if (error.status !== 429 || attempt === 4) throw error;
      const message = $("status").textContent;
      setStatus("AI rate limit reached. Continuing in 30 seconds...");
      await new Promise((resolve) => setTimeout(resolve, 30_000));
      setStatus(message);
    }
  }
}

function renderJob(job) {
  const facts = [];
  if (job.minimum_experience != null) facts.push(`${job.minimum_experience}+ years experience`);
  if (job.required_skills.length) facts.push(`Required: ${job.required_skills.join(", ")}`);
  $("job-summary").replaceChildren(el("h2", job.role), el("p", facts.join(". "), "meta"));
  $("job-summary").hidden = false;
}

// Let cards slide to their new rank where the browser supports it.
function showResults() {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (document.startViewTransition && !reduced) document.startViewTransition(renderResults).ready.catch(() => {});
  else renderResults();
}

function skillRow(label, skills, className) {
  const row = el("div", null, "skills");
  const list = el("ul");
  list.append(...skills.map((skill) => el("li", skill, className)));
  row.append(el("span", label), list);
  return row;
}

function renderResults() {
  results.sort((a, b) => b.score - a.score);
  $("results").replaceChildren(...results.map((r, index) => {
    const item = el("li");
    item.style.viewTransitionName = `card-${r.id}`;
    const score = el("div", null, "score");
    score.append(el("span", `${Math.round(r.score)}%`), el("small", `Rank ${index + 1}`));

    const body = el("div");
    const meta = [r.email, r.phone];
    if (r.total_experience_years != null) meta.push(`${r.total_experience_years} years experience`);
    if (r.experience_met != null) meta.push(r.experience_met ? "Meets experience requirement" : "Below experience requirement");
    body.append(
      el("h3", r.name || r.file),
      el("p", meta.filter(Boolean).join(" | "), "meta"),
      el("p", r.verdict, "verdict"),
    );
    if (r.matching_skills.length) body.append(skillRow("Matches", r.matching_skills, "has"));
    if (r.missing_skills.length) body.append(skillRow("Missing", r.missing_skills, "lacks"));
    body.append(el("p", r.file, "meta file"));
    item.append(score, body);
    return item;
  }));
  $("toolbar").hidden = $("disclaimer").hidden = !results.length;
}

function setRunning(value) {
  running = value;
  for (const id of ["submit", "files", "job", "export", "key-open"]) $(id).disabled = value;
  renderFiles();
}

$("form").onsubmit = async (event) => {
  event.preventDefault();
  if (running) return;
  if (!files.length) return setStatus("Add at least one resume.", true);
  if (config.api_key_required && !apiKey) return openKeyDialog();

  results = [];
  renderResults();
  $("errors").replaceChildren();
  $("job-summary").hidden = true;
  $("progress").value = 0;
  $("progress").max = files.length;
  $("progress").hidden = false;
  setRunning(true);
  $("output").scrollIntoView({ block: "start" });
  try {
    setStatus("Reading the job description...");
    const job = await apiWithRetry("/api/job", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: $("job").value.trim() }),
    });
    renderJob(job);

    // One at a time keeps us inside Groq's rate limits and shows progress.
    for (const [index, file] of files.entries()) {
      setStatus(`Checking resume ${index + 1} of ${files.length}...`);
      const form = new FormData();
      form.append("job", JSON.stringify(job));
      form.append("file", file);
      try {
        results.push({ ...(await apiWithRetry("/api/evaluate", { method: "POST", body: form })), file: file.name, id: index });
        showResults();
      } catch (error) {
        $("errors").append(el("li", `${file.name}: ${error.message}`));
      }
      $("progress").value = index + 1;
    }
    setStatus(`Done. Ranked ${results.length} of ${files.length} resumes.`);
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    $("progress").hidden = true;
    setRunning(false);
  }
};

$("files").onchange = (event) => { addFiles(event.target.files); event.target.value = ""; };
$("drop").ondragover = (event) => { event.preventDefault(); $("drop").classList.add("over"); };
$("drop").ondragleave = () => $("drop").classList.remove("over");
$("drop").ondrop = (event) => {
  event.preventDefault();
  $("drop").classList.remove("over");
  addFiles(event.dataTransfer.files);
};

$("export").onclick = () => {
  const cell = (value) => {
    let text = String(value ?? "");
    if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`; // stop spreadsheets running it as a formula
    return `"${text.replaceAll('"', '""')}"`;
  };
  const rows = [["Rank", "Name", "Score", "Email", "Phone", "Years", "Matching skills", "Missing skills", "Verdict", "File"]];
  results.forEach((r, i) => rows.push([
    i + 1, r.name, r.score, r.email, r.phone, r.total_experience_years,
    r.matching_skills.join("; "), r.missing_skills.join("; "), r.verdict, r.file,
  ]));
  const csv = "﻿" + rows.map((row) => row.map(cell).join(",")).join("\r\n");
  const link = el("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  link.download = "resume-ranking.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};

function openKeyDialog() {
  $("key").value = apiKey;
  $("key-error").textContent = "";
  $("key-remove").hidden = !apiKey;
  $("key-dialog").showModal();
}

function renderKey() {
  $("key-open").textContent = apiKey ? "Using your key" : "Add API key";
  $("access").hidden = !config.access_code_required || Boolean(apiKey);
}

function setKey(value) {
  apiKey = value;
  try {
    if (value) sessionStorage.setItem("groq-key", value);
    else sessionStorage.removeItem("groq-key");
  } catch { /* storage is blocked, so the key lasts until the page reloads */ }
  renderKey();
  $("key-dialog").close();
}

$("key-open").onclick = openKeyDialog;
$("key-cancel").onclick = () => $("key-dialog").close();
$("key-remove").onclick = () => setKey("");
$("key-form").onsubmit = (event) => {
  event.preventDefault();
  const value = $("key").value.trim();
  if (/^gsk_[A-Za-z0-9]{20,200}$/.test(value)) setKey(value);
  else $("key-error").textContent = "Enter a full Groq key. It starts with gsk_.";
};

renderKey();
fetch("/api/config").then((r) => r.json()).then((value) => { config = value; renderKey(); }).catch(() => {});
