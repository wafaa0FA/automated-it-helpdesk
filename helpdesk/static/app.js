"use strict";
const $ = (id) => document.getElementById(id);
const msg = (t, cls = "") => { const m = $("msg"); m.textContent = t; m.className = cls; };
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
const cell = (tr, text, cls = "") => { const td = el("td", cls, text == null ? "-" : String(text)); tr.appendChild(td); return td; };
let selected = null;

async function api(url, opts) {
  const r = await fetch(url, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : (data.detail || ("HTTP " + r.status));
    throw new Error(detail);
  }
  return data;
}
const post = (url, body) => api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

async function refresh() {
  const status = $("filter").value;
  const rows = await api("/api/tickets" + (status ? "?status=" + encodeURIComponent(status) : ""));
  const body = $("tickets"); body.replaceChildren();
  rows.forEach((t) => {
    const tr = document.createElement("tr");
    tr.tabIndex = 0;
    tr.style.cursor = "pointer";
    cell(tr, t.id);
    cell(tr, t.subject);
    cell(tr, t.category);
    cell(tr, "P" + t.priority, t.priority === 1 ? "bad" : "");
    cell(tr, t.status);
    tr.addEventListener("click", () => show(t.id));
    tr.addEventListener("keydown", (e) => { if (e.key === "Enter") show(t.id); });
    body.appendChild(tr);
  });
  const m = await api("/api/metrics");
  $("metrics").textContent = `Total ${m.total} · open P1 ${m.open_p1} · statuses: ${Object.entries(m.by_status).map(([k, v]) => k + " " + v).join(", ") || "none"}`;
}

function drawDetail(t) {
  const box = $("detail"); box.replaceChildren(); box.hidden = false; $("detail-empty").hidden = true;
  box.appendChild(el("h3", "", `#${t.id} ${t.subject}`));
  box.appendChild(el("p", "legend", `Requester ${t.requester} · ${t.category} · P${t.priority} · route ${t.route} · status ${t.status}`));
  box.appendChild(el("p", "", t.body));
  const reasons = el("ul", "legend");
  (t.audit.find((a) => a.action === "triaged")?.detail || "").split("; ").forEach((r) => reasons.appendChild(el("li", "", r)));
  box.appendChild(el("strong", "", "Triage reasons"));
  box.appendChild(reasons);

  if (t.steps.length === 0) {
    box.appendChild(el("p", "legend", t.route === "security" ? "Routed to the security team. No automated runbook." : "No runbook for this category. A person should read the ticket."));
  } else {
    box.appendChild(el("strong", "", "Runbook"));
    t.steps.forEach((s) => {
      const div = el("div", "step " + s.kind);
      div.appendChild(el("div", "", `${s.step_key} (${s.kind}) - ${s.state}`));
      div.appendChild(el("div", "legend", s.text));
      if (s.kind === "approval" && s.state === "pending") {
        const b = el("button", "", "Approve as helper");
        b.addEventListener("click", () => act(`/api/tickets/${t.id}/approve`, s.step_key, "approver"));
        div.appendChild(b);
      }
      const canComplete = s.state !== "done" && (s.kind !== "approval" || s.state === "approved");
      if (canComplete) {
        const b = el("button", "", "Mark done");
        b.addEventListener("click", () => act(`/api/tickets/${t.id}/complete`, s.step_key, "helper"));
        div.appendChild(b);
      }
      box.appendChild(div);
    });
  }
  if (!["resolved", "escalated"].includes(t.status)) {
    const row = el("div", "row");
    const reason = el("input"); reason.placeholder = "Escalation reason"; reason.maxLength = 300; reason.setAttribute("aria-label", "Escalation reason");
    const b = el("button", "", "Escalate");
    b.addEventListener("click", async () => {
      try { await post(`/api/tickets/${t.id}/escalate`, { reason: reason.value, actor: "helper" }); msg("Escalated.", "ok"); await show(t.id); await refresh(); }
      catch (e) { msg(e.message, "bad"); }
    });
    row.append(reason, b);
    box.appendChild(row);
  }
  box.appendChild(el("strong", "", "Audit trail"));
  const ul = el("ul", "audit");
  t.audit.forEach((a) => ul.appendChild(el("li", "", `${a.at} · ${a.actor} · ${a.action} · ${a.detail}`)));
  box.appendChild(ul);
}

async function show(id) {
  selected = id;
  try { drawDetail(await api(`/api/tickets/${id}`)); } catch (e) { msg(e.message, "bad"); }
}

async function act(url, step, who) {
  // The approver/helper names are typed in the requester box for this demo; the server enforces separation of duties.
  const name = who === "approver" ? "approver.lab" : "helper.lab";
  try { await post(url, { step, actor: name }); msg(`${step} recorded.`, "ok"); await show(selected); await refresh(); }
  catch (e) { msg(e.message, "bad"); }
}

$("submit").addEventListener("click", async () => {
  try {
    const t = await post("/api/tickets", { requester: $("requester").value, subject: $("subject").value, body: $("body").value });
    msg(`Ticket #${t.id} triaged as ${t.category}, P${t.priority}, route ${t.route}.`, "ok");
    await refresh(); await show(t.id);
  } catch (e) { msg(e.message, "bad"); }
});
$("refresh").addEventListener("click", () => refresh().catch((e) => msg(e.message, "bad")));
$("filter").addEventListener("change", () => refresh().catch((e) => msg(e.message, "bad")));

refresh().catch(() => msg("Could not load tickets.", "bad"));
