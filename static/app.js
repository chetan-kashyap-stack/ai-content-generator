const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

let mode = "login";
let options = { types: [], tones: [], languages: [] };
let current = null; // the generation currently shown in the result box
let historyCache = [];

/* ---------- helpers ---------- */

function esc(s) {
  const d = document.createElement("div");
  d.textContent = s == null ? "" : String(s);
  return d.innerHTML;
}

async function api(path, method = "GET", body) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = {};
  try { data = await res.json(); } catch (_) { /* no body */ }
  if (!res.ok) {
    const e = new Error(data.error || "Something went wrong. Try again.");
    e.status = res.status;
    throw e;
  }
  return data;
}

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.remove("show"), 1800);
}

function typeLabel(id) {
  const t = options.types.find((x) => x.id === id);
  return t ? t.label : id;
}

function formatDate(s) {
  const d = new Date(s.replace(" ", "T") + "Z");
  return isNaN(d) ? s : d.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast("Copied to clipboard");
  } catch (_) {
    toast("Copy failed. Select the text and press Ctrl+C.");
  }
}

function downloadText(text, name) {
  const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/* ---------- auth ---------- */

function setMode(m) {
  mode = m;
  $("#tab-login").classList.toggle("active", m === "login");
  $("#tab-signup").classList.toggle("active", m === "signup");
  $("#name").classList.toggle("hidden", m === "login");
  $("#name").required = m === "signup";
  $("#password").autocomplete = m === "login" ? "current-password" : "new-password";
  $("#auth-submit").textContent = m === "login" ? "Login" : "Create account";
  $("#auth-error").textContent = "";
}

$("#tab-login").addEventListener("click", () => setMode("login"));
$("#tab-signup").addEventListener("click", () => setMode("signup"));

$("#auth-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = { email: $("#email").value, password: $("#password").value };
  if (mode === "signup") body.name = $("#name").value;
  $("#auth-submit").disabled = true;
  try {
    await api(mode === "login" ? "/api/login" : "/api/signup", "POST", body);
    $("#auth-form").reset();
    if (mode === "signup") {
      setMode("login");
      toast("Account created. Please log in.");
      return;
    }
    await boot();
  } catch (err) {
    $("#auth-error").textContent = err.message;
  } finally {
    $("#auth-submit").disabled = false;
  }
});

$("#logout").addEventListener("click", async () => {
  await api("/api/logout", "POST");
  current = null;
  $("#result").classList.add("hidden");
  $("#app").classList.add("hidden");
  $("#auth").classList.remove("hidden");
});

/* ---------- boot + navigation ---------- */

function fillSelects() {
  $("#type").innerHTML = options.types.map((t) => `<option value="${t.id}">${esc(t.label)}</option>`).join("");
  $("#tone").innerHTML = options.tones.map((t) => `<option>${esc(t)}</option>`).join("");
  $("#language").innerHTML = options.languages.map((t) => `<option>${esc(t)}</option>`).join("");
  $("#filter-type").innerHTML =
    `<option value="">All types</option>` +
    options.types.map((t) => `<option value="${t.id}">${esc(t.label)}</option>`).join("");
}

async function boot() {
  try {
    const me = await api("/api/me");
    options = me.options;
    fillSelects();
    $("#user-name").textContent = me.user.name;
    $("#ai-mode").textContent = me.demo_mode ? "Demo mode (no API key)" : "AI connected";
    $("#auth").classList.add("hidden");
    $("#app").classList.remove("hidden");
    switchView("dashboard");
  } catch (_) {
    $("#app").classList.add("hidden");
    $("#auth").classList.remove("hidden");
  }
}

function switchView(name) {
  $$(".view").forEach((v) => v.classList.add("hidden"));
  $(`#view-${name}`).classList.remove("hidden");
  $$(".nav").forEach((n) => n.classList.toggle("active", n.dataset.view === name));
  if (name === "dashboard") loadDashboard();
  if (name === "history") loadHistory();
}

$$(".nav").forEach((n) => n.addEventListener("click", () => switchView(n.dataset.view)));

/* ---------- dashboard / analytics ---------- */

async function loadDashboard() {
  try {
    const a = await api("/api/analytics");
    const top = a.by_type.length ? typeLabel(a.by_type[0].content_type) : "None yet";
    $("#stats").innerHTML = `
      <div class="stat"><b>${a.total}</b><span>Pieces generated</span></div>
      <div class="stat"><b>${a.words.toLocaleString()}</b><span>Words written</span></div>
      <div class="stat"><b>${a.week}</b><span>This week</span></div>
      <div class="stat"><b>${esc(top)}</b><span>Most used type</span></div>`;

    const maxT = Math.max(1, ...a.by_type.map((x) => x.count));
    $("#by-type").innerHTML = a.by_type.length
      ? a.by_type.map((x) => `
          <div class="bar-row">
            <span>${esc(typeLabel(x.content_type))}</span>
            <div class="bar"><i style="width:${(x.count / maxT) * 100}%"></i></div>
            <b>${x.count}</b>
          </div>`).join("")
      : `<p class="empty">Nothing here yet. Open "Create content" to make your first piece.</p>`;

    const maxD = Math.max(1, ...a.daily.map((x) => x.count));
    $("#daily").innerHTML = a.daily.map((d) => `
      <div class="col">
        <span>${d.count}</span>
        <i style="height:${Math.round((d.count / maxD) * 85)}%"></i>
        <span>${esc(d.label)}</span>
      </div>`).join("");
  } catch (err) {
    if (err.status === 401) boot();
  }
}

/* ---------- create / regenerate / edit ---------- */

function showResult(g) {
  current = g;
  $("#output").value = g.output;
  $("#word-count").textContent = `${g.words} words`;
  $("#result").classList.remove("hidden");
}

async function runGenerate(replaceId) {
  const prompt = $("#prompt").value.trim();
  $("#gen-error").textContent = "";
  if (prompt.length < 3) {
    $("#gen-error").textContent = "Describe what you want to write first.";
    return;
  }
  const btns = [$("#generate"), $("#regenerate")];
  btns.forEach((b) => (b.disabled = true));
  const original = $("#generate").textContent;
  $("#generate").textContent = "Writing...";
  try {
    const g = await api("/api/generate", "POST", {
      content_type: $("#type").value,
      tone: $("#tone").value,
      language: $("#language").value,
      prompt,
      replace_id: replaceId || null,
    });
    showResult(g);
    toast(replaceId ? "Regenerated" : "Done");
  } catch (err) {
    if (err.status === 401) return boot();
    $("#gen-error").textContent = err.message;
  } finally {
    btns.forEach((b) => (b.disabled = false));
    $("#generate").textContent = original;
  }
}

$("#generate").addEventListener("click", () => runGenerate(null));
$("#regenerate").addEventListener("click", () => runGenerate(current ? current.id : null));

$("#output").addEventListener("input", () => {
  const n = $("#output").value.trim().split(/\s+/).filter(Boolean).length;
  $("#word-count").textContent = `${n} words`;
});

$("#save-edit").addEventListener("click", async () => {
  if (!current) return;
  try {
    const g = await api(`/api/history/${current.id}`, "PUT", { output: $("#output").value });
    showResult(g);
    toast("Edits saved");
  } catch (err) {
    toast(err.message);
  }
});

$("#copy").addEventListener("click", () => copyText($("#output").value));
$("#download").addEventListener("click", () => {
  if (!current) return;
  downloadText($("#output").value, `${current.content_type}-${current.id}.txt`);
});

/* ---------- history ---------- */

async function loadHistory() {
  const params = new URLSearchParams();
  const q = $("#search").value.trim();
  if (q) params.set("q", q);
  if ($("#filter-type").value) params.set("type", $("#filter-type").value);
  try {
    historyCache = await api(`/api/history?${params}`);
  } catch (err) {
    if (err.status === 401) boot();
    return;
  }
  const list = $("#history-list");
  if (!historyCache.length) {
    list.innerHTML = `<p class="empty">${q || $("#filter-type").value
      ? "No results. Try a different search or filter."
      : "Your saved content will show up here."}</p>`;
    return;
  }
  list.innerHTML = historyCache.map((g) => `
    <article class="item">
      <div class="item-head">
        <span class="badge">${esc(typeLabel(g.content_type))}</span>
        <span class="muted small">${esc(g.tone)} · ${esc(g.language)} · ${g.words} words · ${esc(formatDate(g.created_at))}</span>
      </div>
      <p class="item-prompt">${esc(g.prompt)}</p>
      <p class="item-text">${esc(g.output)}</p>
      <div class="actions">
        <button class="secondary" data-act="open" data-id="${g.id}">Open and edit</button>
        <button class="secondary" data-act="copy" data-id="${g.id}">Copy</button>
        <button class="secondary" data-act="download" data-id="${g.id}">Download</button>
        <button class="secondary danger" data-act="delete" data-id="${g.id}">Delete</button>
      </div>
    </article>`).join("");
}

$("#history-list").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  const id = Number(btn.dataset.id);
  const g = historyCache.find((x) => x.id === id);
  if (!g) return;

  if (btn.dataset.act === "copy") copyText(g.output);
  if (btn.dataset.act === "download") downloadText(g.output, `${g.content_type}-${g.id}.txt`);
  if (btn.dataset.act === "open") {
    $("#type").value = g.content_type;
    $("#tone").value = g.tone;
    $("#language").value = g.language;
    $("#prompt").value = g.prompt;
    showResult(g);
    switchView("create");
  }
  if (btn.dataset.act === "delete" && confirm("Delete this item? This can't be undone.")) {
    await api(`/api/history/${id}`, "DELETE");
    if (current && current.id === id) {
      current = null;
      $("#result").classList.add("hidden");
    }
    toast("Deleted");
    loadHistory();
  }
});

let searchTimer;
$("#search").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadHistory, 300);
});
$("#filter-type").addEventListener("change", loadHistory);

/* ---------- start ---------- */
setMode("login");
boot();
