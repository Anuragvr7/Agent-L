const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
async function api(path, opts = {}) {
  const r = await fetch(path, { headers: opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}, ...opts });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || r.statusText);
  return data;
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden"); setTimeout(() => t.classList.add("hidden"), 4500); }
const statusPill = (s) => `<span class="status ${esc(s)}">${esc(String(s).replace("_", " "))}</span>`;

document.querySelectorAll("nav button").forEach((b) => b.onclick = () => {
  document.querySelectorAll("nav button, .tab").forEach((x) => x.classList.remove("active"));
  b.classList.add("active"); $("#" + b.dataset.tab).classList.add("active");
  ({ dashboard: loadStatus, batch: loadBatch, jobs: loadJobs, apps: loadApps, profile: loadProfile })[b.dataset.tab]();
});

async function loadStatus() {
  const s = await api("/api/status");
  $("#mode").textContent = s.submit_enabled ? "LIVE" : "DRY RUN";
  $("#mode").className = "pill" + (s.submit_enabled ? " live" : "");
  const stat = (n, l) => `<div class="card stat"><div class="n">${esc(n)}</div><div class="l">${esc(l)}</div></div>`;
  $("#stats").innerHTML = stat(s.jobs, "jobs tracked") + stat(s.submitted, "submitted") +
    stat(`${s.submitted_today}/${s.max_per_day}`, "submitted today") + stat(s.needs_you, "need you") +
    stat(s.has_resume ? "yes" : "no", "resume uploaded") + stat(s.whatsapp ? "on" : "off", "WhatsApp") +
    stat(s.next_run ? new Date(s.next_run).toLocaleString() : "-", "next daily run");
  $("#pauseBtn").textContent = s.paused ? "Resume schedule" : "Pause schedule";
  $("#pauseBtn").onclick = async () => { const f = new FormData(); f.append("paused", !s.paused); await api("/api/pause", { method: "POST", body: f }); loadStatus(); };
  $("#events").innerHTML = s.events.map((e) => `<li><span class="muted">${esc(e.at)}</span> <b>${esc(e.kind)}</b> ${esc(e.message)}</li>`).join("") || "<li class='muted'>No activity yet.</li>";
}
$("#runBtn").onclick = async () => { const r = await api("/api/run", { method: "POST" }); $("#runMsg").textContent = r.message; setTimeout(loadStatus, 3000); };

async function loadBatch() {
  const { batch, items } = await api("/api/batch");
  if (!batch) { $("#batchHead").innerHTML = "<p class='muted'>No batch yet. Click “Find jobs now” on the dashboard.</p>"; $("#batchItems").innerHTML = ""; return; }
  const pending = batch.status === "pending";
  $("#batchHead").innerHTML = `<h2 style="margin:0">Batch #${batch.id} · ${esc(batch.day)} · ${statusPill(batch.status)}</h2>` +
    (pending ? `<span style="flex:1"></span><button id="approveSel" class="primary">Approve selected &amp; submit</button><button id="rejectAll" class="danger">Reject batch</button>` : "");
  $("#batchItems").innerHTML = items.map((a) => `
    <div class="card item">
      <div>${pending ? `<input type="checkbox" class="pick" value="${a.position}" checked>` : statusPill(a.status)}</div>
      <div>
        <h3>${a.position}. ${esc(a.title)} — ${esc(a.company)} <span class="muted">(${Math.round(a.score)})</span></h3>
        <div class="muted">${esc(a.location)} · via <b>${esc(a.apply_method)}</b>${a.apply_email ? " → " + esc(a.apply_email) : ""} · <a href="${esc(a.url)}" target="_blank" rel="noopener">posting</a></div>
        <div class="muted" style="font-size:13px">${esc(a.score_reasons)}</div>
        ${pending ? `<textarea data-id="${a.id}" class="note">${esc(a.note)}</textarea>` : `<details><summary>Note</summary><pre style="white-space:pre-wrap">${esc(a.note)}</pre></details>`}
        ${a.detail ? `<div>${esc(a.detail)}</div>` : ""}
      </div>
    </div>`).join("");
  document.querySelectorAll("textarea.note").forEach((t) => t.onchange = async () => { await api(`/api/applications/${t.dataset.id}/note`, { method: "PUT", body: JSON.stringify({ note: t.value }) }); toast("Note saved"); });
  if (pending) {
    $("#approveSel").onclick = async () => {
      const picks = [...document.querySelectorAll(".pick:checked")].map((x) => +x.value);
      if (!picks.length) return toast("Select at least one job, or reject the batch.");
      if (!confirm(`Approve ${picks.length} application(s) and start submitting?`)) return;
      const r = await api(`/api/batches/${batch.id}/approve`, { method: "POST", body: JSON.stringify({ positions: picks }) });
      toast(r.message); loadBatch();
    };
    $("#rejectAll").onclick = async () => { if (!confirm("Reject the whole batch?")) return; toast((await api(`/api/batches/${batch.id}/reject`, { method: "POST" })).message); loadBatch(); };
  }
}

async function loadJobs() {
  const jobs = await api(`/api/jobs?q=${encodeURIComponent($("#jobQ").value)}&min_score=${+$("#jobMin").value || 0}`);
  $("#jobTable").innerHTML = "<tr><th>Score</th><th>Job</th><th>Location</th><th>Channel</th><th>Status</th></tr>" + jobs.map((j) => `
    <tr><td>${j.score == null ? "-" : Math.round(j.score)}</td>
    <td><a href="${esc(j.url)}" target="_blank" rel="noopener">${esc(j.title)}</a><br><span class="muted">${esc(j.company)} · ${esc(j.source)}</span></td>
    <td>${esc(j.location)}</td><td>${esc(j.apply_method)}</td><td>${statusPill(j.status)}</td></tr>`).join("");
}
$("#jobSearch").onclick = loadJobs;
$("#addJobBtn").onclick = () => $("#addJob").classList.toggle("hidden");
$("#addJob").onsubmit = async (e) => {
  e.preventDefault();
  const r = await api("/api/jobs", { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(e.target))) });
  toast(r.note); e.target.reset(); loadJobs();
};

async function loadApps() {
  const apps = await api(`/api/applications?status=${$("#appFilter").value}`);
  $("#appTable").innerHTML = "<tr><th>Batch</th><th>Job</th><th>Status</th><th>Details</th><th></th></tr>" + apps.map((a) => `
    <tr><td>#${a.batch_id}.${a.position}</td>
    <td><a href="${esc(a.url)}" target="_blank" rel="noopener">${esc(a.title)}</a><br><span class="muted">${esc(a.company)} · ${esc(a.apply_method)}</span></td>
    <td>${statusPill(a.status)}</td><td style="font-size:13px">${esc(a.detail)}</td>
    <td>${a.status === "needs_you" ? `<button data-done="${a.id}">I applied</button>` : ""}</td></tr>`).join("");
  document.querySelectorAll("[data-done]").forEach((b) => b.onclick = async () => { await api(`/api/applications/${b.dataset.done}/done`, { method: "POST" }); loadApps(); });
}
$("#appFilter").onchange = loadApps;

async function loadProfile() {
  const p = await api("/api/profile");
  $("#profileJson").value = JSON.stringify(p.profile, null, 2);
  $("#resumeInfo").textContent = p.resume_file ? `Current: ${p.resume_file} (${p.resume_chars} characters of text extracted)` : "No resume uploaded yet.";
}
$("#saveProfile").onclick = async () => {
  try { await api("/api/profile", { method: "PUT", body: JSON.stringify(JSON.parse($("#profileJson").value)) }); $("#profileMsg").textContent = "Saved."; }
  catch (e) { $("#profileMsg").textContent = "Error: " + e.message; }
};
$("#uploadResume").onclick = async () => {
  const f = $("#resumeFile").files[0]; if (!f) return toast("Choose a file first");
  const fd = new FormData(); fd.append("file", f);
  try { const r = await api("/api/resume", { method: "POST", body: fd }); toast(`Resume uploaded (${r.chars} characters)`); loadProfile(); }
  catch (e) { toast(e.message); }
};

loadStatus();
setInterval(() => { if ($("#dashboard").classList.contains("active")) loadStatus(); }, 15000);
