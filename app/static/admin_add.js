"use strict";

let compressedPhotoFile = null;
let zonesList = [];

async function compressImageFile(file, maxDim = 1280, quality = 0.82) {
  if (!file || !file.type.startsWith("image/") || file.type === "image/gif") {
    return file;
  }
  return new Promise((resolve) => {
    const img = new Image();
    const objectUrl = URL.createObjectURL(file);
    img.onload = () => {
      URL.revokeObjectURL(objectUrl);
      const scale = Math.min(1, maxDim / Math.max(img.width, img.height));
      const width = Math.max(1, Math.round(img.width * scale));
      const height = Math.max(1, Math.round(img.height * scale));
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        resolve(file);
        return;
      }
      ctx.drawImage(img, 0, 0, width, height);
      canvas.toBlob(
        (blob) => {
          if (!blob || blob.size >= file.size) {
            resolve(file);
            return;
          }
          const baseName = file.name.replace(/\.[^.]+$/, "") || "photo";
          resolve(new File([blob], `${baseName}.jpg`, { type: "image/jpeg" }));
        },
        "image/jpeg",
        quality
      );
    };
    img.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      resolve(file);
    };
    img.src = objectUrl;
  });
}

function initPhotoUpload() {
  const input = $("#photoInput");
  const previewWrap = $("#photoPreviewWrap");
  const placeholder = $("#photoPlaceholder");
  const preview = $("#photoPreview");

  input.addEventListener("change", async () => {
    const file = input.files[0];
    if (!file) return;
    compressedPhotoFile = await compressImageFile(file);
    const reader = new FileReader();
    reader.onload = (e) => {
      preview.src = e.target.result;
      previewWrap.classList.remove("hidden");
      placeholder.classList.add("hidden");
    };
    reader.readAsDataURL(compressedPhotoFile);
  });

  $("#removePhotoBtn").addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    input.value = "";
    compressedPhotoFile = null;
    preview.src = "";
    previewWrap.classList.add("hidden");
    placeholder.classList.remove("hidden");
  });
}

function initReportMap() {
  const mapBox = $("#reportMapBox");
  const draw = () => {
    const x = $("#mapX").value ? Number($("#mapX").value) : null;
    const y = $("#mapY").value ? Number($("#mapY").value) : null;
    renderCampusMap(mapBox, {
      x,
      y,
      interactive: true,
      onPick: (px, py, zoneName) => {
        $("#mapX").value = px;
        $("#mapY").value = py;
        if (zoneName && zonesList.includes(zoneName)) {
          $("#itemZone").value = zoneName;
        }
        $("#mapCoordStatus").textContent = `Repère placé (${px}%, ${py}%)${
          zoneName ? ` — ${zoneName}` : ""
        }`;
        draw();
      },
    });
  };
  draw();
  $("#clearPinBtn").addEventListener("click", () => {
    $("#mapX").value = "";
    $("#mapY").value = "";
    $("#mapCoordStatus").textContent = "Aucun repère placé sur le plan";
    draw();
  });
}

async function showAddForm() {
  const meta = await apiFetch("/api/meta");
  zonesList = meta.zones;
  populateSelect($("#itemCategory"), meta.categories);
  populateSelect($("#itemZone"), meta.zones);
  populateSelect($("#custodyLocation"), meta.custody_locations);
  $("#adminLoginCard").classList.add("hidden");
  $("#adminAddPanel").classList.remove("hidden");
  initReportMap();
}

async function checkAuthAndInit() {
  if (!getAdminToken()) {
    $("#adminLoginCard").classList.remove("hidden");
    $("#adminAddPanel").classList.add("hidden");
    return;
  }
  try {
    await apiFetch("/api/admin/dashboard");
    await showAddForm();
  } catch {
    setAdminToken("");
    $("#adminLoginCard").classList.remove("hidden");
    $("#adminAddPanel").classList.add("hidden");
  }
}

function bindEvents() {
  initPhotoUpload();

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
      await showAddForm();
    } catch (err) {
      $("#adminLoginError").textContent = err.message;
    }
  });

  $("#reportForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("#submitReportBtn");
    const feedback = $("#reportFeedback");
    feedback.textContent = "";
    feedback.className = "feedback-msg";
    btn.disabled = true;

    try {
      const fd = new FormData(e.target);
      if (compressedPhotoFile) {
        fd.set("photo", compressedPhotoFile, compressedPhotoFile.name);
      }
      const res = await apiFetch("/api/items", { method: "POST", body: fd });
      showToast("Objet publié dans LostinSchools !");
      window.location.href = `/objet/${res.item.id}`;
    } catch (err) {
      feedback.textContent = err.message;
      feedback.classList.add("error");
      btn.disabled = false;
    }
  });
}

bindEvents();
checkAuthAndInit();
