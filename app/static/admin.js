"use strict";

let adminData = { items: [], claims: [] };

function switchAdminTab(tab) {
  $$("[data-admin-tab]").forEach((b) => b.classList.toggle("active", b.dataset.adminTab === tab));
  $("#adminClaimsTab").classList.toggle("hidden", tab !== "claims");
  $("#adminInventoryTab").classList.toggle("hidden", tab !== "inventory");
}

async function loadAdminDashboard() {
  try {
    const data = await apiFetch("/api/admin/dashboard");
    adminData = data;
    $("#adminLoginCard").classList.add("hidden");
    $("#adminPanel").classList.remove("hidden");
    renderAdminClaims();
    renderAdminInventory();
  } catch (err) {
    setAdminToken("");
    $("#adminLoginCard").classList.remove("hidden");
    $("#adminPanel").classList.add("hidden");
  }
}

function renderAdminClaims() {
  const container = $("#adminClaimsTab");
  const claims = adminData.claims || [];
  if (!claims.length) {
    container.innerHTML = `<div class="card"><p class="muted">Aucune réquisition reçue pour le moment.</p></div>`;
    return;
  }

  container.innerHTML = `<div class="admin-list">${claims
    .map((c) => {
      const thumb = c.item_photo_url
        ? `<img class="admin-thumb" src="${esc(c.item_photo_url)}" alt="${esc(c.item_title)}"/>`
        : `<div class="admin-thumb item-no-photo">Sans photo</div>`;
      const isClosed = c.status === "completed" || c.status === "rejected";
      const emailBadge = EMAIL_STATUS_LABELS[c.email_status] || c.email_status || "En attente";
      return `
        <div class="admin-row">
          ${thumb}
          <div>
            <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
              <a href="/objet/${c.item_id}" style="color:inherit; text-decoration:none;">
                <strong>${esc(c.item_title)}</strong>
              </a>
              <span class="custody-chip">${esc(c.claim_code)}</span>
              <span class="custody-chip status-${
                c.status === "completed"
                  ? "returned"
                  : c.status === "approved"
                  ? "available"
                  : c.status === "rejected"
                  ? "searching"
                  : "claimed"
              }">${esc(CLAIM_STATUS_LABELS[c.status] || c.status)}</span>
              <span class="custody-chip">✉ ${esc(emailBadge)}</span>
            </div>
            <div style="font-size:0.9rem; margin-top:6px;">
              <strong>Personne qui réquisitionne :</strong> ${esc(c.claimant_name)} (${esc(
                c.claimant_class
              )})
              ${c.claimant_contact ? ` — ${esc(c.claimant_contact)}` : ""}
              · <span class="muted">${formatRelativeDate(c.created_at)}</span>
            </div>
            <div class="requisition-msg-box">
              <strong>Message de réquisition :</strong> ${esc(c.proof_description)}
            </div>
            ${
              c.item_secret_detail
                ? `<div class="secret-compare">🔒 <strong>Détail secret du dépôt :</strong> ${esc(
                    c.item_secret_detail
                  )}</div>`
                : ""
            }
          </div>
          <div class="admin-row-actions">
            ${
              !isClosed
                ? `
                <button class="btn btn-success" data-claim-action="complete" data-claim-id="${c.id}">
                  Confirmer remise
                </button>
                ${
                  c.status === "pending"
                    ? `<button class="btn btn-secondary" data-claim-action="approve" data-claim-id="${c.id}">
                        Approuver retrait
                       </button>`
                    : ""
                }
                <button class="btn btn-danger" data-claim-action="reject" data-claim-id="${c.id}">
                  Refuser
                </button>`
                : `<span class="muted small-note">Traitée</span>`
            }
          </div>
        </div>
      `;
    })
    .join("")}</div>`;

  container.querySelectorAll("[data-claim-action]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await apiFetch(`/api/admin/claims/${btn.dataset.claimId}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: btn.dataset.claimAction }),
        });
        showToast("Réquisition mise à jour.");
        await loadAdminDashboard();
      } catch (err) {
        showToast(err.message);
      }
    });
  });
}

function renderAdminInventory() {
  const container = $("#adminInventoryTab");
  const items = adminData.items || [];
  if (!items.length) {
    container.innerHTML = `<div class="card"><p class="muted">Aucun objet enregistré.</p></div>`;
    return;
  }

  container.innerHTML = `<div class="admin-list">${items
    .map((item) => {
      const thumb = item.photo_url
        ? `<img class="admin-thumb" src="${esc(item.photo_url)}" alt="${esc(item.title)}"/>`
        : `<div class="admin-thumb item-no-photo">Sans photo</div>`;
      return `
        <div class="admin-row">
          ${thumb}
          <div>
            <a href="/objet/${item.id}" style="color:inherit; text-decoration:none;">
              <strong>${esc(item.title)}</strong>
            </a>
            <div class="muted small-note">
              ${esc(item.zone)} · ${esc(item.custody_location)} · Statut :
              <strong>${esc(STATUS_LABELS[item.status] || item.status)}</strong>
            </div>
            ${
              item.secret_detail
                ? `<div class="secret-compare">🔒 ${esc(item.secret_detail)}</div>`
                : ""
            }
          </div>
          <div class="admin-row-actions">
            ${
              item.custody_location !== "Dépôt principal" && item.report_type === "found"
                ? `<button class="btn btn-secondary" data-move-depot="${item.id}">
                    Transférer au Dépôt
                   </button>`
                : ""
            }
            ${
              item.status !== "returned" && item.report_type === "found"
                ? `<button class="btn btn-success" data-mark-returned="${item.id}">
                    Marquer restitué
                   </button>`
                : ""
            }
            <button class="btn btn-danger" data-delete-item="${item.id}">Supprimer</button>
          </div>
        </div>
      `;
    })
    .join("")}</div>`;

  container.querySelectorAll("[data-move-depot]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await apiFetch(`/api/admin/items/${btn.dataset.moveDepot}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ custody_location: "Dépôt principal" }),
      });
      showToast("Emplacement mis à jour : Dépôt principal.");
      await loadAdminDashboard();
    });
  });

  container.querySelectorAll("[data-mark-returned]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await apiFetch(`/api/admin/items/${btn.dataset.markReturned}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: "returned", returned_to: "Remise directe au dépôt" }),
      });
      showToast("Objet marqué comme restitué.");
      await loadAdminDashboard();
    });
  });

  container.querySelectorAll("[data-delete-item]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await apiFetch(`/api/admin/items/${btn.dataset.deleteItem}`, { method: "DELETE" });
      showToast("Objet supprimé du catalogue.");
      await loadAdminDashboard();
    });
  });
}

function bindAdminEvents() {
  $("#adminLoginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("#adminLoginError").textContent = "";
    try {
      const res = await apiFetch("/api/admin/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin: $("#adminPinInput").value }),
      });
      setAdminToken(res.token);
      $("#adminPinInput").value = "";
      await loadAdminDashboard();
    } catch (err) {
      $("#adminLoginError").textContent = err.message;
    }
  });

  $("#adminLogoutBtn").addEventListener("click", () => {
    setAdminToken("");
    $("#adminPanel").classList.add("hidden");
    $("#adminLoginCard").classList.remove("hidden");
  });

  $("#adminRefreshBtn").addEventListener("click", loadAdminDashboard);

  $$("[data-admin-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchAdminTab(btn.dataset.adminTab));
  });
}

async function bootstrapAdmin() {
  bindAdminEvents();
  if (getAdminToken()) {
    await loadAdminDashboard();
  }
  connectLiveEvents(async (payload) => {
    if (!getAdminToken()) return;
    await loadAdminDashboard();
    if (payload.type === "claim_created") {
      showToast(`Nouvelle réquisition reçue (${payload.claim_code || ""}) !`);
    }
  });
}

bootstrapAdmin();
