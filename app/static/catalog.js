"use strict";

const PAGE_SIZE = 24;

const catalogState = {
  filters: { q: "", report_type: "found", category: "all", zone: "all", status: "all" },
  items: [],
  hasMore: false,
};

async function loadMetaAndStats() {
  const [meta, stats] = await Promise.all([apiFetch("/api/meta"), apiFetch("/api/stats")]);
  populateSelect($("#filterCategory"), meta.categories, "Toutes les catégories");
  populateSelect($("#filterZone"), meta.zones, "Toutes les zones");

  $("#statAvailable").textContent = stats.available;
  $("#statClaimed").textContent = stats.claimed;
  $("#statReturned").textContent = stats.returned;
  $("#statPendingClaims").textContent = stats.pending_claims;
}

async function loadItems({ append = false } = {}) {
  const offset = append ? catalogState.items.length : 0;
  const params = new URLSearchParams();
  Object.entries(catalogState.filters).forEach(([k, v]) => {
    if (v && v !== "all") params.set(k, v);
  });
  params.set("limit", String(PAGE_SIZE));
  params.set("offset", String(offset));

  const data = await apiFetch(`/api/items?${params.toString()}`);
  catalogState.items = append ? [...catalogState.items, ...data.items] : data.items;
  catalogState.hasMore = Boolean(data.has_more);
  renderItemsGrid();
}

function renderItemsGrid() {
  const grid = $("#itemsGrid");
  const empty = $("#emptyState");
  const loadMoreWrap = $("#loadMoreWrap");

  if (!catalogState.items.length) {
    grid.innerHTML = "";
    empty.classList.remove("hidden");
    loadMoreWrap.classList.add("hidden");
    return;
  }

  empty.classList.add("hidden");
  loadMoreWrap.classList.toggle("hidden", !catalogState.hasMore);

  grid.innerHTML = catalogState.items
    .map((item) => {
      const thumb = item.photo_url
        ? `<img src="${esc(item.photo_url)}" alt="${esc(item.title)}" loading="lazy"/>`
        : `<div class="item-no-photo"><span>Pas de photo</span></div>`;

      return `
        <a class="item-card" href="/objet/${item.id}">
          <div class="item-thumb">
            ${thumb}
            <span class="badge-top-left badge-found">Au dépôt</span>
            <span class="badge-top-right status-${esc(item.status)}">
              ${esc(STATUS_LABELS[item.status] || item.status)}
            </span>
          </div>
          <div class="item-body">
            <span class="item-category">${esc(item.category)}</span>
            <h3 class="item-title">${esc(item.title)}</h3>
            <div class="item-meta">
              <span>📍 ${esc(item.zone)}${item.location_detail ? ` — ${esc(item.location_detail)}` : ""}</span>
              <span>🕒 ${formatRelativeDate(item.created_at)}</span>
            </div>
            <div class="item-footer">
              <span class="custody-chip">${esc(item.custody_location)}</span>
              <span>Réquisitionner &rarr;</span>
            </div>
          </div>
        </a>
      `;
    })
    .join("");
}

function bindCatalogEvents() {
  let searchTimer;
  $("#searchInput").addEventListener("input", (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      catalogState.filters.q = e.target.value;
      loadItems();
    }, 180);
  });

  $("#filterCategory").addEventListener("change", (e) => {
    catalogState.filters.category = e.target.value;
    loadItems();
  });
  $("#filterZone").addEventListener("change", (e) => {
    catalogState.filters.zone = e.target.value;
    loadItems();
  });
  $("#filterStatus").addEventListener("change", (e) => {
    catalogState.filters.status = e.target.value;
    loadItems();
  });
  $("#loadMoreBtn").addEventListener("click", () => loadItems({ append: true }));
}

async function bootstrapCatalog() {
  bindCatalogEvents();
  await Promise.all([loadMetaAndStats(), loadItems()]);
  connectLiveEvents(async () => {
    await Promise.all([loadMetaAndStats(), loadItems()]);
  });
}

bootstrapCatalog().catch((err) => {
  console.error(err);
  showToast("Impossible de charger le catalogue.");
});
