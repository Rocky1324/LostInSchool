"use strict";

const DEFAULT_CONTACT_EMAIL = "hadassavolcimus@gmail.com";

const STATUS_LABELS = {
  available: "Disponible au dépôt",
  claimed: "Réquisitionné",
  returned: "Restitué",
  searching: "Avis de perte",
  resolved: "Retrouvé",
  pending_review: "En attente",
};

const CLAIM_STATUS_LABELS = {
  pending: "En attente",
  approved: "Approuvée (prête au retrait)",
  completed: "Remise confirmée",
  rejected: "Refusée",
};

const EMAIL_STATUS_LABELS = {
  sent: "E-mail envoyé",
  not_configured: "Via messagerie",
  failed: "À renvoyer par e-mail",
  pending: "En attente",
};

const MAP_ZONES = [
  { name: "Entrée / Portail", x: 4, y: 74, w: 24, h: 20, color: "#e2e8f0", stroke: "#64748b" },
  { name: "Bâtiment Primaire", x: 4, y: 8, w: 28, h: 32, color: "#dbeafe", stroke: "#2563eb" },
  { name: "Bibliothèque", x: 34, y: 8, w: 24, h: 24, color: "#ccfbf1", stroke: "#0d9488" },
  { name: "Laboratoires & Sciences", x: 60, y: 8, w: 36, h: 24, color: "#ede9fe", stroke: "#7c3aed" },
  { name: "Bâtiment Secondaire", x: 4, y: 44, w: 28, h: 26, color: "#e0e7ff", stroke: "#4338ca" },
  { name: "Cour principale", x: 34, y: 35, w: 28, h: 32, color: "#fef9c3", stroke: "#ca8a04" },
  { name: "Cafétéria / Cantine", x: 34, y: 70, w: 28, h: 24, color: "#ffedd5", stroke: "#ea580c" },
  { name: "Salle informatique", x: 65, y: 35, w: 31, h: 18, color: "#e0f2fe", stroke: "#0284c7" },
  { name: "Terrain de sport", x: 65, y: 56, w: 31, h: 38, color: "#dcfce7", stroke: "#16a34a" },
  { name: "Dépôt principal", x: 4, y: 44, w: 12, h: 10, color: "#fde68a", stroke: "#b45309", badgeOnly: true },
];

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function getAdminToken() {
  return localStorage.getItem("catts_admin_token") || "";
}

function setAdminToken(token) {
  if (token) {
    localStorage.setItem("catts_admin_token", token);
  } else {
    localStorage.removeItem("catts_admin_token");
  }
}

function formatRelativeDate(isoStr) {
  if (!isoStr) return "";
  const date = new Date(isoStr);
  const diffMin = Math.floor((Date.now() - date.getTime()) / 60000);
  if (diffMin < 1) return "À l'instant";
  if (diffMin < 60) return `Il y a ${diffMin} min`;
  const diffH = Math.floor(diffMin / 60);
  if (diffH < 24) return `Il y a ${diffH} h`;
  const diffD = Math.floor(diffH / 24);
  if (diffD === 1) return "Hier";
  if (diffD < 7) return `Il y a ${diffD} jours`;
  return date.toLocaleDateString("fr-FR", { day: "2-digit", month: "short" });
}

function showToast(msg) {
  const el = $("#toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 3800);
}

function formatApiError(detail) {
  if (!detail) return "Une erreur est survenue.";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((err) => {
        if (typeof err === "string") return err;
        const field = Array.isArray(err.loc) ? err.loc[err.loc.length - 1] : "";
        return field ? `${field} : ${err.msg || "champ invalide"}` : err.msg || "Champ invalide";
      })
      .join(" | ");
  }
  if (typeof detail === "object" && detail.message) return String(detail.message);
  return "Une erreur de validation est survenue.";
}

async function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = getAdminToken();
  if (token && !headers.has("X-Admin-Token")) {
    headers.set("X-Admin-Token", token);
  }
  const resp = await fetch(url, { ...options, headers });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(formatApiError(data.detail));
  }
  return data;
}

function populateSelect(el, list, defaultOpt) {
  if (!el) return;
  const prev = el.value;
  el.innerHTML = defaultOpt ? `<option value="all">${defaultOpt}</option>` : "";
  list.forEach((v) => {
    const opt = document.createElement("option");
    opt.value = v;
    opt.textContent = v;
    el.appendChild(opt);
  });
  if (prev && Array.from(el.options).some((o) => o.value === prev)) {
    el.value = prev;
  }
}

function renderCampusMap(container, { x = null, y = null, interactive = false, onPick = null } = {}) {
  if (!container) return;
  const zonesSvg = MAP_ZONES.filter((z) => !z.badgeOnly)
    .map(
      (z) => `
      <g>
        <rect class="map-zone-rect" x="${z.x}" y="${z.y}" width="${z.w}" height="${z.h}"
              rx="2.5" fill="${z.color}" stroke="${z.stroke}" stroke-width="1.2" opacity="0.85"/>
        <text x="${z.x + z.w / 2}" y="${z.y + z.h / 2}" font-size="3.1" font-weight="700"
              text-anchor="middle" dominant-baseline="middle" fill="#0f172a" pointer-events="none">
          ${esc(z.name)}
        </text>
      </g>`
    )
    .join("");

  const pinSvg =
    x !== null && y !== null
      ? `<g class="map-pin" transform="translate(${x}, ${y})">
           <circle r="3.6" fill="#be123c" opacity="0.25"/>
           <circle r="2.1" fill="#be123c" stroke="#ffffff" stroke-width="0.9"/>
         </g>`
      : "";

  container.innerHTML = `
    <svg viewBox="0 0 100 100" class="campus-svg ${interactive ? "" : "readonly"}"
         role="img" aria-label="Plan schématique du Collège Catts Pressoir">
      <rect width="100" height="100" fill="#f8fafc"/>
      ${zonesSvg}
      <rect x="6" y="46" width="14" height="7" rx="1.5" fill="#f59e0b" stroke="#92400e" stroke-width="0.7"/>
      <text x="13" y="49.7" font-size="2.3" font-weight="800" text-anchor="middle" dominant-baseline="middle" fill="#0f2942">DÉPÔT</text>
      ${pinSvg}
    </svg>
  `;

  if (interactive && onPick) {
    const svg = container.querySelector("svg");
    svg.addEventListener("click", (evt) => {
      const rect = svg.getBoundingClientRect();
      const px = Math.max(0, Math.min(100, ((evt.clientX - rect.left) / rect.width) * 100));
      const py = Math.max(0, Math.min(100, ((evt.clientY - rect.top) / rect.height) * 100));
      const matchedZone = MAP_ZONES.find(
        (z) => !z.badgeOnly && px >= z.x && px <= z.x + z.w && py >= z.y && py <= z.y + z.h
      );
      onPick(Number(px.toFixed(1)), Number(py.toFixed(1)), matchedZone ? matchedZone.name : null);
    });
  }
}

function connectLiveEvents(onEvent) {
  if (typeof EventSource === "undefined") return;
  let timer = null;
  const source = new EventSource("/api/events");
  source.onmessage = (evt) => {
    let payload = {};
    try {
      payload = JSON.parse(evt.data);
    } catch {
      return;
    }
    if (!payload.type || payload.type === "connected") return;
    clearTimeout(timer);
    timer = setTimeout(() => onEvent(payload), 150);
  };
}
