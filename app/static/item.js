"use strict";

function getItemIdFromUrl() {
  const parts = window.location.pathname.split("/").filter(Boolean);
  const raw = parts[parts.length - 1] || "";
  const id = decodeURIComponent(raw).trim();
  return /^[a-zA-Z0-9_-]{4,64}$/.test(id) ? id : null;
}

async function loadItemPage() {
  const itemId = getItemIdFromUrl();
  const container = $("#itemDetailCard");
  if (!itemId) {
    container.innerHTML = `<p class="feedback-msg error">Identifiant d'objet invalide.</p>`;
    return;
  }

  const [{ item }, meta] = await Promise.all([
    apiFetch(`/api/items/${encodeURIComponent(itemId)}`),
    apiFetch("/api/meta"),
  ]);

  document.title = `${item.title} — LostinSchools`;
  const contactEmail = meta.contact_email || DEFAULT_CONTACT_EMAIL;
  const canClaim = item.report_type === "found" && (item.status === "available" || item.status === "claimed");

  const photoHtml = item.photo_url
    ? `<img src="${esc(item.photo_url)}" alt="${esc(item.title)}" class="modal-photo" />`
    : `<div class="modal-photo item-no-photo" style="height:240px;">Aucune photo fournie</div>`;

  const actionHtml = canClaim
    ? `
      <div class="claim-box" id="claimSection">
        <h4>C'est votre objet ? Réquisitionnez-le</h4>
        <p class="muted small-note">
          Votre message sera transmis à l'espace administrateur et notifié à
          <strong>${esc(contactEmail)}</strong>.
        </p>
        <form id="claimForm" class="form-col">
          <div class="field-row">
            <div class="field">
              <label for="claimName">Nom complet *</label>
              <input type="text" id="claimName" required placeholder="Ex: Samuel Laurent" />
            </div>
            <div class="field">
              <label for="claimClass">Classe *</label>
              <input type="text" id="claimClass" required placeholder="Ex: 3e A, NS2..." />
            </div>
          </div>
          <div class="field">
            <label for="claimContact">Téléphone ou e-mail</label>
            <input type="text" id="claimContact" placeholder="Ex: 3712-XXXX ou eleve@..." />
          </div>
          <div class="field">
            <label for="claimProof">Message / Justification de réquisition *</label>
            <textarea id="claimProof" rows="3" required
              placeholder="Expliquez pourquoi cet objet est à vous (signe distinctif, nom écrit, contenu...)"></textarea>
          </div>
          <button type="submit" class="btn btn-primary btn-lg" id="claimSubmitBtn">
            Réquisitionner cet objet
          </button>
          <span id="claimError" class="feedback-msg error"></span>
        </form>
      </div>`
    : item.status === "returned"
    ? `<div class="claim-box"><strong>Objet restitué</strong>${
        item.returned_to ? ` à ${esc(item.returned_to)}` : ""
      }.</div>`
    : "";

  container.innerHTML = `
    <h2 style="margin-top:0;">${esc(item.title)}</h2>
    <div class="modal-grid">
      <div>
        ${photoHtml}
        <div class="detail-list">
          <div><strong>Statut :</strong> <span class="custody-chip status-${esc(item.status)}">${esc(
            STATUS_LABELS[item.status] || item.status
          )}</span></div>
          <div><strong>Catégorie :</strong> ${esc(item.category)}</div>
          <div><strong>Zone :</strong> ${esc(item.zone)}${
            item.location_detail ? ` (${esc(item.location_detail)})` : ""
          }</div>
          <div><strong>Où le récupérer :</strong> ${esc(item.custody_location)}</div>
          <div><strong>Enregistré par :</strong> ${esc(item.reporter_name)} (${esc(
            item.reporter_role
          )}) — ${formatRelativeDate(item.created_at)}</div>
          ${item.description ? `<p style="margin:8px 0 0;">${esc(item.description)}</p>` : ""}
        </div>
      </div>
      <div>
        <label style="font-weight:600; font-size:0.88rem; display:block; margin-bottom:6px;">
          Emplacement indiqué sur le plan du collège
        </label>
        <div class="campus-map-box" id="itemMapBox"></div>
        ${actionHtml}
      </div>
    </div>
  `;

  renderCampusMap($("#itemMapBox"), {
    x: item.map_x,
    y: item.map_y,
    interactive: false,
  });

  if (canClaim) {
    $("#claimForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("#claimError").textContent = "";
      const btn = $("#claimSubmitBtn");
      btn.disabled = true;
      try {
        const res = await apiFetch(`/api/items/${item.id}/claims`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            claimant_name: $("#claimName").value.trim(),
            claimant_class: $("#claimClass").value.trim(),
            claimant_contact: $("#claimContact").value.trim(),
            proof_description: $("#claimProof").value.trim(),
          }),
        });

        const emailNotice =
          res.email_status === "sent"
            ? `<p style="margin:6px 0 0; font-size:0.88rem;">
                 ✅ Un e-mail automatique a été envoyé à <strong>${esc(res.notify_email)}</strong>
                 et votre message apparaît dans l'Espace Admin.
               </p>`
            : `<p style="margin:6px 0 8px; font-size:0.88rem;">
                 ✅ Votre message de réquisition a été enregistré dans l'Espace Admin.
                 Votre messagerie va s'ouvrir pour notifier <strong>${esc(res.notify_email)}</strong> :
               </p>
               <a class="btn btn-primary" href="${esc(res.mailto_url)}">
                 ✉ Envoyer l'e-mail à ${esc(res.notify_email)}
               </a>`;

        $("#claimSection").innerHTML = `
          <div class="claim-success-ticket">
            <strong>Réquisition enregistrée !</strong>
            <div class="ticket-code">${esc(res.claim.claim_code)}</div>
            <p style="margin:0 0 6px; font-size:0.88rem;">
              Présentez ce code au <strong>${esc(item.custody_location)}</strong> pour récupérer
              l'objet après vérification.
            </p>
            ${emailNotice}
          </div>
        `;

        if (res.email_status !== "sent" && res.mailto_url) {
          window.location.href = res.mailto_url;
        }
      } catch (err) {
        $("#claimError").textContent = err.message;
        btn.disabled = false;
      }
    });
  }
}

loadItemPage().catch((err) => {
  $("#itemDetailCard").innerHTML = `<p class="feedback-msg error">${esc(err.message)}</p>`;
});
