"use strict";
// TCL Threat Monitor dashboard. Everything rendered from scan data is escaped:
// hostnames, headers and DNS records come from the internet and are untrusted.
(function () {
  const $ = (id) => document.getElementById(id);
  // No fallback: a staging build must never talk to the production API.
  if (!window.TCL_SOFTWARE_API) {
    const m = $("loginMsg");
    if (m) m.innerHTML = '<div class="notice error">Threat Monitor API configuration unavailable.</div>';
    const btn = $("connectBtn");
    if (btn) btn.disabled = true;
    throw new Error("Threat Monitor API configuration unavailable");
  }
  const API = String(window.TCL_SOFTWARE_API).replace(/\/$/, "");
  const SEV = ["critical", "high", "medium", "low", "info"];
  let key = sessionStorage.getItem("tcl_crm_key") || "";
  let current = null;
  const polling = new Map();

  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const when = (d) => (d ? new Date(d).toLocaleString() : "—");
  const msg = (text, type = "notice", target = "msg") => { $(target).innerHTML = text ? `<div class="notice ${type}">${esc(text)}</div>` : ""; };

  async function api(path, options = {}) {
    const res = await fetch(API + path, { ...options, headers: { "Content-Type": "application/json", "X-Admin-Key": key, ...(options.headers || {}) } });
    if (res.status === 204) return null;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(" ") : `Request failed (${res.status}).`);
    return data;
  }

  function gradeBox(scan) {
    const g = scan && scan.status === "done" ? scan.grade : null;
    const label = scan && (scan.status === "queued" || scan.status === "running") ? "…" : g || "–";
    return `<span class="grade g-${esc(g || "x")}" title="${scan && scan.score != null ? esc(scan.score) + "/100" : ""}">${esc(label)}</span>`;
  }

  function pills(counts, newCount) {
    if (!counts) return '<span class="muted">—</span>';
    const p = SEV.slice(0, 4).filter((s) => counts[s]).map((s) => `<span class="pill ${s}">${counts[s]} ${s}</span>`).join("");
    return (p || '<span class="pill info">clear</span>') + (newCount ? `<span class="pill new">${newCount} new</span>` : "");
  }

  async function load() {
    const [ov, domains] = await Promise.all([api("/api/threat/overview"), api("/api/threat/domains")]);
    $("cDomains").textContent = ov.domains; $("cMonitored").textContent = ov.monitored; $("cClients").textContent = ov.clients;
    $("cCritical").textContent = ov.open_findings.critical; $("cHigh").textContent = ov.open_findings.high; $("cMedium").textContent = ov.open_findings.medium;
    $("rows").innerHTML = domains.map((d) => `<tr>
      <td>${gradeBox(d.last_scan)}</td>
      <td><strong>${esc(d.domain)}</strong>${d.authorised ? ' <span class="pill low" title="Written authorisation recorded">authorised</span>' : ""}</td>
      <td>${esc(d.organisation || "")}${d.lead_id ? `<div class="muted">CRM lead #${esc(d.lead_id)}</div>` : ""}</td>
      <td>${esc(d.relationship)}</td>
      <td>${pills(d.last_scan && d.last_scan.counts, d.last_scan && d.last_scan.new_findings)}</td>
      <td>${d.monitor_enabled ? `Every ${esc(d.interval_hours >= 720 ? "month" : d.interval_hours >= 168 ? "week" : d.interval_hours + "h")}<div class="muted">Next ${esc(when(d.next_scan_at))}</div>` : '<span class="muted">Off</span>'}</td>
      <td class="muted">${esc(when(d.last_scan && (d.last_scan.finished_at || d.last_scan.created_at)))}</td>
      <td><div class="actions">
        <button class="secondary" data-act="view" data-id="${d.last_scan ? d.last_scan.id : ""}" ${d.last_scan && d.last_scan.status === "done" ? "" : "disabled"}>Report</button>
        <button class="secondary" data-act="scan" data-id="${d.id}">Scan now</button>
        <button class="secondary" data-act="monitor" data-id="${d.id}" data-on="${d.monitor_enabled}">${d.monitor_enabled ? "Stop monitoring" : "Monitor"}</button>
        <button class="danger" data-act="delete" data-id="${d.id}" data-domain="${esc(d.domain)}">Delete</button>
      </div></td></tr>`).join("") || '<tr><td colspan="8" class="muted">No domains yet. Add one above.</td></tr>';
    domains.forEach((d) => { if (d.last_scan && ["queued", "running"].includes(d.last_scan.status)) poll(d.last_scan.id); });
  }

  function poll(scanId) {
    if (polling.has(scanId)) return;
    const t = setInterval(async () => {
      try {
        const s = await api(`/api/threat/scans/${scanId}`);
        if (s.status === "done" || s.status === "failed") {
          clearInterval(t); polling.delete(scanId);
          msg(s.status === "done" ? `Scan of ${s.domain} finished: grade ${s.grade} (${s.score}/100).` : `Scan of ${s.domain} failed: ${s.error || "unknown error"}`, s.status === "done" ? "ok" : "error");
          await load();
        }
      } catch (e) { clearInterval(t); polling.delete(scanId); }
    }, 4000);
    polling.set(scanId, t);
  }

  function findingHtml(f, isNew) {
    return `<div class="finding"><span class="pill ${esc(f.severity)}">${esc(f.severity)}</span><span class="pill info">${esc(f.category)}</span>${isNew ? '<span class="pill new">new</span>' : ""}
      <h4>${esc(f.title)}</h4><p>${esc(f.detail)}</p>${f.recommendation ? `<p class="fix"><strong>Fix:</strong> ${esc(f.recommendation)}</p>` : ""}
      ${f.evidence && f.evidence.accounts ? `<details><summary>${esc(f.evidence.accounts.length)} affected account(s)</summary><p class="mono">${f.evidence.accounts.map(esc).join("<br>")}</p></details>` : ""}
      ${f.evidence && f.evidence.cves ? `<p class="mono">${f.evidence.cves.map(esc).join(", ")}</p>` : ""}</div>`;
  }

  async function view(scanId) {
    const s = await api(`/api/threat/scans/${scanId}`);
    current = s;
    const isNew = new Set(s.new_finding_keys);
    const sm = s.summary || {};
    const surface = sm.surface || {}, look = sm.lookalike || {}, breach = sm.breach || {}, dark = sm.darkweb || {}, vuln = sm.vulnerability || {};
    $("rTitle").textContent = `${s.domain} — threat assessment`;
    $("report").innerHTML = `
      <div class="report-head">${gradeBox(s)}<div><strong>${esc(s.score)}/100</strong> · ${pills(s.counts, s.new_finding_keys.length)}
      <div class="muted">${esc(s.organisation || "")} · scanned ${esc(when(s.finished_at))} · ${esc(s.trigger)} scan</div></div></div>
      ${s.findings.length ? s.findings.map((f) => findingHtml(f, isNew.has(f.key))).join("") : '<p class="notice ok">No issues found.</p>'}
      <details open><summary>Attack surface (${esc(surface.hosts_live || 0)} live hosts from ${esc(surface.ct_source || "n/a")})</summary>
        <p class="mono">${(surface.hosts || []).map((h) => esc(h.host) + (h.cname && h.cname.length ? " → " + esc(h.cname[0]) : "")).join("<br>") || "—"}</p></details>
      <details><summary>Lookalike domains (${esc((look.registered || []).length)} registered of ${esc(look.candidates_checked || 0)} checked)</summary>
        <p class="mono">${(look.registered || []).map((h) => esc(h.domain) + (h.mx ? " [mail]" : "") + (h.web ? " [web]" : "")).join("<br>") || "None found."}</p></details>
      <details><summary>Dark-web exposure (free sources): ${esc(dark.status || "n/a")}</summary><p>Info-stealer infections: ${esc(dark.stealer_employees ?? "n/a")} staff device(s), ${esc(dark.stealer_users ?? "n/a")} user account(s). Breaches of the organisation's own service: ${esc(dark.service_breaches ?? "n/a")}. Sources: ${esc((dark.sources || []).join(", ") || "none available")}.</p></details>
      <details><summary>Staff account breaches (HIBP subscription): ${esc(breach.status || "n/a")}</summary><p>${esc(breach.message || (breach.accounts != null ? breach.accounts + " exposed account(s) in " + (breach.breaches || 0) + " breach(es)." : ""))}</p></details>
      <details><summary>Technology detected</summary><p class="mono">${Object.entries(vuln.technologies || {}).map(([k, v]) => esc(k) + (v.versions.length ? " " + v.versions.map(esc).join(", ") : "") + " — " + v.hosts.map(esc).join(", ")).join("<br>") || "Nothing identifiable."}</p></details>`;
    $("modal").classList.remove("hidden");
  }

  function printReport() {
    if (!current) return;
    const s = current;
    const rows = s.findings.map((f) => `<tr><td class="sev ${esc(f.severity)}">${esc(f.severity.toUpperCase())}</td><td><strong>${esc(f.title)}</strong><br>${esc(f.detail)}${f.recommendation ? `<br><em>Recommended action: ${esc(f.recommendation)}</em>` : ""}</td></tr>`).join("");
    const c = s.counts || {};
    const html = `<!doctype html><html><head><meta charset="utf-8"><title>${esc(s.domain)} external threat assessment</title><style>
      body{font-family:Arial,sans-serif;color:#173247;margin:44px;line-height:1.5}.brand{border-bottom:3px solid #0d9fcc;padding-bottom:14px;margin-bottom:24px}
      h1{font-size:26px;color:#0b2b43;margin:0 0 6px}.score{display:flex;gap:18px;align-items:center;margin:22px 0}.g{font-size:44px;font-weight:700;color:#fff;background:#0b2b43;border-radius:12px;width:80px;height:80px;display:grid;place-items:center}
      table{width:100%;border-collapse:collapse;margin-top:16px}td{border-bottom:1px solid #dbe6ec;padding:10px;vertical-align:top;font-size:13px}.sev{font-weight:700;width:90px}
      .critical{color:#a01b32}.high{color:#a54200}.medium{color:#8a6200}.low{color:#2c5f8a}.info{color:#5c7486}.note{background:#f3f7fa;padding:14px;border-radius:8px;font-size:12px;margin-top:26px}
      .cta{margin-top:24px;padding:16px;border:2px solid #0d9fcc;border-radius:10px}.footer{margin-top:36px;border-top:1px solid #ccd9e1;padding-top:12px;font-size:11px;color:#667f90}</style></head><body>
      <div class="brand"><strong>Thueman Coke Limited</strong> · Cyber Defence<br><span>Technology solutions for a smarter tomorrow.</span></div>
      <h1>External threat assessment: ${esc(s.domain)}</h1><div>${esc(s.organisation || "")} · ${esc(new Date(s.finished_at || Date.now()).toLocaleDateString())}</div>
      <div class="score"><div class="g">${esc(s.grade)}</div><div><strong>${esc(s.score)}/100</strong><br>Critical ${c.critical || 0} · High ${c.high || 0} · Medium ${c.medium || 0} · Low ${c.low || 0}</div></div>
      <p>This assessment shows what an attacker can learn about your organisation from public sources: internet-facing systems, email spoofing protection, website security, lookalike domains used for phishing, known-exploited software and breach exposure.</p>
      <table>${rows || '<tr><td colspan="2">No issues were found in this assessment.</td></tr>'}</table>
      <div class="cta"><strong>Next step:</strong> Thueman Coke Limited can fix these issues and monitor your organisation continuously, alerting you when new threats appear. Reply to this report or visit thuemancokelimited.com/cyber-security.html.</div>
      <div class="note">Method: passive, non-intrusive checks of public DNS, certificate-transparency logs, public web pages, the CISA Known Exploited Vulnerabilities catalogue and breach intelligence. No systems were accessed, tested or modified. Findings reflect the date shown and should be verified before remediation.</div>
      <div class="footer">Thueman Coke Limited · https://thuemancokelimited.com · Confidential: prepared for ${esc(s.organisation || s.domain)}</div></body></html>`;
    const w = window.open("", "_blank");
    if (!w) { msg("Allow pop-ups to open the client report.", "error"); return; }
    w.document.open(); w.document.write(html); w.document.close(); w.focus(); setTimeout(() => w.print(), 300);
  }

  async function connect() {
    key = $("adminKey").value.trim() || key;
    if (!key) return;
    try {
      await api("/api/threat/overview");
      sessionStorage.setItem("tcl_crm_key", key);
      $("loginPanel").classList.add("hidden"); $("app").classList.remove("hidden"); $("lockBtn").classList.remove("hidden");
      $("status").textContent = "Connected";
      prefill();
      await load();
    } catch (e) { msg(e.message, "error", "loginMsg"); sessionStorage.removeItem("tcl_crm_key"); key = ""; }
  }

  function prefill() {
    const p = new URLSearchParams(location.search);
    const f = $("addForm");
    if (p.get("domain")) f.domain.value = p.get("domain");
    if (p.get("org")) f.organisation.value = p.get("org");
    if (p.get("lead")) f.lead_id.value = p.get("lead");
  }

  $("addForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.currentTarget;
    const payload = {
      domain: f.domain.value, organisation: f.organisation.value || null, relationship: f.relationship.value,
      lead_id: f.lead_id.value ? Number(f.lead_id.value) : null, allowlist: f.allowlist.value || null,
      interval_hours: Number(f.interval_hours.value), monitor_enabled: f.monitor_enabled.checked, authorised: f.authorised.checked,
    };
    try {
      const d = await api("/api/threat/domains", { method: "POST", body: JSON.stringify(payload) });
      f.reset(); msg(`Scanning ${d.domain}. This usually takes under a minute.`, "ok");
      await load(); if (d.queued_scan_id) poll(d.queued_scan_id);
    } catch (err) { msg(err.message, "error"); }
  });

  $("rows").addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-act]");
    if (!b) return;
    const id = b.dataset.id;
    try {
      if (b.dataset.act === "view") await view(id);
      if (b.dataset.act === "scan") { const s = await api(`/api/threat/domains/${id}/scan`, { method: "POST" }); msg("Scan started.", "ok"); await load(); poll(s.id); }
      if (b.dataset.act === "monitor") { await api(`/api/threat/domains/${id}`, { method: "PATCH", body: JSON.stringify({ monitor_enabled: b.dataset.on !== "true" }) }); await load(); }
      if (b.dataset.act === "delete" && confirm(`Delete ${b.dataset.domain} and all its scan history? This cannot be undone.`)) { await api(`/api/threat/domains/${id}`, { method: "DELETE" }); await load(); }
    } catch (err) { msg(err.message, "error"); }
  });

  $("connectBtn").addEventListener("click", connect);
  $("adminKey").addEventListener("keydown", (e) => { if (e.key === "Enter") connect(); });
  $("refreshBtn").addEventListener("click", () => load().catch((e) => msg(e.message, "error")));
  $("lockBtn").addEventListener("click", () => { sessionStorage.removeItem("tcl_crm_key"); location.reload(); });
  $("closeBtn").addEventListener("click", () => $("modal").classList.add("hidden"));
  $("printBtn").addEventListener("click", printReport);
  let fixPlan = null;
  async function openFixes() {
    if (!current) return;
    $("fixMsg").innerHTML = ""; $("fixList").innerHTML = "<p class='muted'>Building the fix plan…</p>";
    $("fixModal").classList.remove("hidden");
    try {
      fixPlan = await api(`/api/threat/scans/${current.id}/fixes`);
    } catch (err) { $("fixList").innerHTML = ""; $("fixMsg").innerHTML = `<div class="notice error">${esc(err.message)}</div>`; return; }
    const p = fixPlan;
    const autos = p.actions.filter((a) => a.mode === "auto");
    $("fTitle").textContent = `Fix plan: ${p.domain}`;
    $("fixIntro").innerHTML = p.auto_available
      ? `<p>DNS for ${esc(p.domain)} is on <strong>Cloudflare</strong>: ${autos.length} fix(es) can be applied in one click. The rest need the steps shown.</p>`
      : `<p>DNS for ${esc(p.domain)} is hosted by <strong>${esc(p.provider)}</strong>, so one-click fixes are not available. Download the fix pack and apply the exact values with the client or their IT provider (or move their DNS to Cloudflare to unlock one-click fixes).</p>`;
    if (p.auto_available && !p.authorised) $("fixMsg").innerHTML = `<div class="notice error">Tick "Written client authorisation on file" for this domain before applying changes to it.</div>`;
    $("fixList").innerHTML = p.actions.map((a) => `<div class="fixrow">${a.mode === "auto" ? `<input type="checkbox" class="fixChk" value="${esc(a.id)}" checked>` : '<span class="pill info">manual</span>'}
      <div><strong>${esc(a.title)}</strong> ${a.mode === "auto" ? '<span class="pill low">one-click</span>' : ""}<ul>${a.steps.map((st) => `<li class="${st.startsWith("  ") ? "mono" : ""}">${esc(st)}</li>`).join("")}</ul></div></div>`).join("") || "<p>No fixes needed.</p>";
    $("fixApply").classList.toggle("hidden", !(p.auto_available && autos.length));
    $("fixHistory").innerHTML = p.history.length ? "<h3>Previous fixes</h3>" + p.history.map((h) => `<p>${esc(when(h.created_at))}: ${h.results.map((r) => `${esc(r.id)} ${r.ok ? "✓" : "✗ " + esc(r.error || r.skipped || "")}`).join(", ")}</p>`).join("") : "";
  }
  async function applyFixes() {
    const ids = [...document.querySelectorAll(".fixChk:checked")].map((c) => c.value);
    const token = $("cfToken").value.trim();
    if (!ids.length) { $("fixMsg").innerHTML = '<div class="notice error">Select at least one fix.</div>'; return; }
    if (!token) { $("fixMsg").innerHTML = '<div class="notice error">Enter the Cloudflare API token.</div>'; return; }
    if (!confirm(`Apply ${ids.length} change(s) to ${fixPlan.domain}'s live DNS / website configuration?`)) return;
    $("applyBtn").disabled = true;
    try {
      const r = await api(`/api/threat/domains/${fixPlan.domain_id}/fixes/apply`, { method: "POST", body: JSON.stringify({ scan_id: fixPlan.scan_id, action_ids: ids, cloudflare_token: token, confirm: true }) });
      $("cfToken").value = "";
      const ok = r.results.filter((x) => x.ok).length;
      $("fixMsg").innerHTML = `<div class="notice ${ok ? "ok" : "error"}">${ok} of ${r.results.length} fix(es) applied.${r.results.filter((x) => !x.ok).map((x) => ` ${esc(x.id)}: ${esc(x.error || x.skipped)}`).join("")}${r.rescan_id ? " Re-scanning now; the new grade appears in the domain list in about a minute." : ""}</div>`;
      if (r.rescan_id) poll(r.rescan_id);
    } catch (err) { $("fixMsg").innerHTML = `<div class="notice error">${esc(err.message)}</div>`; }
    finally { $("applyBtn").disabled = false; }
  }
  function downloadPack() {
    if (!fixPlan) return;
    const lines = [`Security fix pack for ${fixPlan.domain}`, `Prepared by Thueman Coke Limited (TCL Threat Monitor) on ${new Date().toLocaleDateString()}`, `DNS provider: ${fixPlan.provider}`, ""];
    fixPlan.actions.forEach((a, i) => { lines.push(`${i + 1}. ${a.title}`); a.steps.forEach((st) => lines.push(`   - ${st.trim()}`)); lines.push(""); });
    lines.push("Questions: https://thuemancokelimited.com/#contact");
    const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/plain" }));
    const link = document.createElement("a"); link.href = url; link.download = `fix-pack-${fixPlan.domain}.txt`; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  $("fixBtn").addEventListener("click", openFixes);
  $("fixClose").addEventListener("click", () => { $("cfToken").value = ""; $("fixModal").classList.add("hidden"); });
  $("applyBtn").addEventListener("click", applyFixes);
  $("packBtn").addEventListener("click", downloadPack);
  if (key) connect();
})();
