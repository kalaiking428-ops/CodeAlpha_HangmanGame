const adminAlert = document.getElementById("adminAlert");
const tabBtns = document.querySelectorAll("[data-admtab]");
const sections = {
  words: document.getElementById("admTabWords"),
  matches: document.getElementById("admTabMatches"),
  users: document.getElementById("admTabUsers"),
  audit: document.getElementById("admTabAudit"),
};

function showAlert(msg, isError = true) {
  adminAlert.textContent = msg;
  adminAlert.className = `alert ${isError ? "alert-error" : "alert-success"}`;
}

document.getElementById("logoutBtn").onclick = async () => {
  await fetch("/api/auth/logout", { method: "POST" });
  window.location.href = "/login";
};

tabBtns.forEach((b) => {
  b.onclick = () => {
    tabBtns.forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    Object.entries(sections).forEach(([k, el]) => el.classList.toggle("hidden", k !== b.dataset.admtab));
    adminAlert.classList.add("hidden");
  };
});

async function loadOverview() {
  const res = await fetch("/api/admin/overview");
  if (!res.ok) return;
  const data = await res.json();
  const s = data.stats;
  document.getElementById("admUsersCount").textContent = s.total_users;
  document.getElementById("admActiveUsers").textContent = `${s.active_users} active`;
  document.getElementById("admGamesCount").textContent = s.total_games;
  document.getElementById("admWinRate").textContent = `Win Rate: ${(s.win_rate * 100).toFixed(1)}%`;
  document.getElementById("admWordsCount").textContent = s.active_words;

  const wb = document.getElementById("wordsTableBody");
  wb.innerHTML = "";
  (data.words || []).forEach((w) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td><strong>${w.word.toUpperCase()}</strong></td><td>${w.category}</td><td>${w.pack}</td><td class="muted">${w.hint}</td><td><button class="btn btn-sm btn-danger" data-delword="${w.id}">Delete</button></td>`;
    wb.appendChild(tr);
  });
  wb.querySelectorAll("[data-delword]").forEach((btn) => {
    btn.onclick = async () => { await fetch(`/api/admin/words/${btn.dataset.delword}`, { method: "DELETE" }); loadOverview(); };
  });

  const gb = document.getElementById("admGamesBody");
  gb.innerHTML = "";
  (data.games || []).forEach((g) => {
    gb.innerHTML += `<tr><td>#${g.id}</td><td><strong>${g.username}</strong></td><td>${g.secret_word.toUpperCase()}</td><td>${g.pack}</td><td>${g.wrong_guesses}/6</td><td><span class="status-pill ${g.status}">${g.status}</span></td><td>${g.score}</td><td class="muted">${g.created_at}</td></tr>`;
  });

  const ub = document.getElementById("admUsersBody");
  ub.innerHTML = "";
  (data.users || []).forEach((u) => {
    const active = Boolean(u.is_active);
    const nextRole = u.role === "admin" ? "user" : "admin";
    const tr = document.createElement("tr");
    tr.innerHTML = `<td><strong>${u.username}</strong></td><td>${u.full_name}</td><td><span class="role-badge ${u.role}">${u.role}</span></td><td><span class="status-pill ${active ? "active" : "inactive"}">${active ? "Active" : "Disabled"}</span></td><td style="display:flex;gap:6px;"><button class="btn btn-sm" data-act="${u.id}" data-next="${!active}">${active ? "Disable" : "Enable"}</button><button class="btn btn-sm" data-role="${u.id}" data-next="${nextRole}">Make ${nextRole}</button><button class="btn btn-sm btn-danger" data-delu="${u.id}">Delete</button></td>`;
    ub.appendChild(tr);
  });
  ub.querySelectorAll("[data-act]").forEach((b) => { b.onclick = async () => { const r = await fetch(`/api/admin/users/${b.dataset.act}`, { method: "PATCH", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ is_active: b.dataset.next === "true" }) }); if (!r.ok) showAlert((await r.json()).detail); else loadOverview(); }; });
  ub.querySelectorAll("[data-role]").forEach((b) => { b.onclick = async () => { const r = await fetch(`/api/admin/users/${b.dataset.role}`, { method: "PATCH", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ role: b.dataset.next }) }); if (!r.ok) showAlert((await r.json()).detail); else loadOverview(); }; });
  ub.querySelectorAll("[data-delu]").forEach((b) => { b.onclick = async () => { const r = await fetch(`/api/admin/users/${b.dataset.delu}`, { method: "DELETE" }); if (!r.ok) showAlert((await r.json()).detail); else loadOverview(); }; });

  const ab = document.getElementById("admAuditBody");
  ab.innerHTML = "";
  (data.audit_logs || []).forEach((a) => { ab.innerHTML += `<tr><td>#${a.id}</td><td><strong>${a.actor}</strong></td><td><span class="role-badge user">${a.action}</span></td><td>${a.details}</td><td class="muted">${a.created_at}</td></tr>`; });
}

document.getElementById("addWordForm").onsubmit = async (e) => {
  e.preventDefault();
  const r = await fetch("/api/admin/words", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ word: document.getElementById("newWord").value, category: document.getElementById("newCategory").value, hint: document.getElementById("newHint").value, pack: document.getElementById("newPack").value }) });
  const d = await r.json();
  if (!r.ok) showAlert(d.detail || "Failed"); else { showAlert(`Added '${d.word}'.`, false); e.target.reset(); loadOverview(); }
};

document.getElementById("adminCreateUserForm").onsubmit = async (e) => {
  e.preventDefault();
  const r = await fetch("/api/admin/users", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ full_name: document.getElementById("newFullName").value, username: document.getElementById("newUsername").value, email: document.getElementById("newEmail").value, password: document.getElementById("newPassword").value, role: document.getElementById("newRole").value }) });
  const d = await r.json();
  if (!r.ok) showAlert(d.detail || "Failed"); else { showAlert(`Created '${d.user.username}'.`, false); e.target.reset(); loadOverview(); }
};

loadOverview();
