"""Application FastAPI LostinSchools — Collège Catts Pressoir."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import load_local_env
from app.database import (
    CAMPUS_ZONES,
    CUSTODY_LOCATIONS,
    ITEM_CATEGORIES,
    STATIC_DIR,
    generate_public_id,
    get_connection,
    get_db_backend,
    init_db,
    now_iso,
)
from app.events import broker
from app.mailer import build_mailto_url, get_notify_email, send_requisition_email
from app.schemas import AdminClaimAction, AdminItemUpdate, AdminLoginRequest, ClaimCreate
from app.storage import delete_photo, is_cloud_storage_enabled, save_photo

APP_NAME = "LostinSchools"
SCHOOL_NAME = "Collège Catts Pressoir"
TOKEN_TTL_SECONDS = 12 * 3600
_FALLBACK_SECRET = secrets.token_hex(32)


def _get_admin_pin() -> str:
    load_local_env()
    return os.environ.get("CATTS_ADMIN_PIN", "catts2026")


def _get_signing_secret() -> bytes:
    load_local_env()
    return os.environ.get("CATTS_SESSION_SECRET", _FALLBACK_SECRET).encode("utf-8")


def _create_admin_token() -> str:
    exp = str(int(time.time()) + TOKEN_TTL_SECONDS)
    sig = hmac.new(_get_signing_secret(), exp.encode("utf-8"), hashlib.sha256).hexdigest()
    raw = f"{exp}.{sig}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _verify_admin_token(token: str) -> bool:
    try:
        decoded = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        exp_str, sig = decoded.split(".", 1)
        if int(exp_str) < int(time.time()):
            return False
        expected = hmac.new(_get_signing_secret(), exp_str.encode("utf-8"), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, expected)
    except Exception:
        return False


def require_admin(x_admin_token: Optional[str] = Header(default=None)) -> str:
    """Vérifie le jeton d'administration du dépôt."""
    if not x_admin_token or not _verify_admin_token(x_admin_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Accès réservé au responsable du dépôt.",
        )
    return x_admin_token


def _serialize_item(row: Any, include_secret: bool = False) -> dict[str, Any]:
    data = {
        "id": row["public_id"],
        "report_type": row["report_type"],
        "title": row["title"],
        "category": row["category"],
        "description": row["description"],
        "zone": row["zone"],
        "location_detail": row["location_detail"],
        "map_x": row["map_x"],
        "map_y": row["map_y"],
        "custody_location": row["custody_location"],
        "has_secret_detail": bool(row["secret_detail"]),
        "photo_url": row["photo_url"],
        "reporter_name": row["reporter_name"],
        "reporter_role": row["reporter_role"],
        "status": row["status"],
        "returned_to": row["returned_to"],
        "returned_at": row["returned_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_secret:
        data["secret_detail"] = row["secret_detail"]
    return data


def _serialize_claim(row: Any, item_public_id: Optional[str] = None) -> dict[str, Any]:
    data = dict(row)
    if item_public_id is not None:
        data["item_id"] = item_public_id
    elif "item_public_id" in data:
        data["item_id"] = data.pop("item_public_id")
    return data


def _get_item_by_public_id(conn: Any, public_id: str) -> Any:
    row = conn.execute("SELECT * FROM items WHERE public_id = ?", (public_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Objet introuvable.")
    return row


def _generate_claim_code(conn: Any) -> str:
    for _ in range(10):
        code = f"CCP-{secrets.randbelow(9000) + 1000}"
        exists = conn.execute("SELECT 1 AS ok FROM claims WHERE claim_code = ?", (code,)).fetchone()
        if not exists:
            return code
    return f"CCP-{uuid.uuid4().hex[:6].upper()}"


def _parse_coord(value: Optional[str]) -> Optional[float]:
    if value is None or value.strip() == "":
        return None
    try:
        num = float(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Coordonnée de carte invalide.") from exc
    if not (0.0 <= num <= 100.0):
        raise HTTPException(status_code=400, detail="Les coordonnées doivent être entre 0 et 100.")
    return round(num, 2)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=f"{APP_NAME} — {SCHOOL_NAME}",
    version="2.0.0",
    lifespan=lifespan,
)

STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/objet/{public_id}", include_in_schema=False)
def item_page(public_id: str) -> FileResponse:
    return FileResponse(str(STATIC_DIR / "item.html"))


@app.get("/admin", include_in_schema=False)
def admin_page() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "admin.html"))


@app.get("/admin/ajouter", include_in_schema=False)
def admin_add_page() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "admin_add.html"))


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/meta")
def get_meta() -> dict[str, Any]:
    return {
        "app_name": APP_NAME,
        "school_name": SCHOOL_NAME,
        "contact_email": get_notify_email(),
        "db_backend": get_db_backend(),
        "cloud_storage": is_cloud_storage_enabled(),
        "zones": CAMPUS_ZONES,
        "categories": ITEM_CATEGORIES,
        "custody_locations": CUSTODY_LOCATIONS,
    }


@app.get("/api/events", include_in_schema=False)
async def stream_events(request: Request) -> StreamingResponse:
    """Flux SSE temps réel pour actualiser le catalogue et l'espace admin sans recharger."""
    sub = broker.subscribe()

    async def event_generator():
        _, queue = sub
        try:
            yield "data: {\"type\": \"connected\"}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=25.0)
                    yield f"data: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            broker.unsubscribe(sub)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/stats")
def get_stats() -> dict[str, int]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT report_type, status, COUNT(*) AS cnt FROM items GROUP BY report_type, status"
        ).fetchall()
        pending_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM claims WHERE status IN ('pending', 'approved')"
        ).fetchone()

    stats = {
        "available": 0,
        "claimed": 0,
        "returned": 0,
        "searching": 0,
        "pending_review": 0,
        "resolved": 0,
        "pending_claims": int(pending_row["cnt"]),
        "total": 0,
    }
    for r in rows:
        st = r["status"]
        cnt = int(r["cnt"])
        if st in stats:
            stats[st] += cnt
        stats["total"] += cnt
    return stats


@app.get("/api/items")
def list_items(
    report_type: str = Query("all"),
    category: str = Query("all"),
    zone: str = Query("all"),
    status_filter: str = Query("all", alias="status"),
    q: str = Query(""),
    limit: int = Query(24, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []

    if report_type != "all":
        clauses.append("report_type = ?")
        params.append(report_type)
    if category != "all":
        clauses.append("category = ?")
        params.append(category)
    if zone != "all":
        clauses.append("zone = ?")
        params.append(zone)
    if status_filter != "all":
        clauses.append("status = ?")
        params.append(status_filter)
    else:
        clauses.append("status != 'pending_review'")

    search = q.strip().lower()
    if search:
        clauses.append(
            "(LOWER(title) LIKE ? OR LOWER(description) LIKE ? OR LOWER(zone) LIKE ? "
            "OR LOWER(location_detail) LIKE ? OR LOWER(category) LIKE ?)"
        )
        like = f"%{search}%"
        params.extend([like, like, like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    count_sql = f"SELECT COUNT(*) AS cnt FROM items {where_sql}"
    data_sql = f"SELECT * FROM items {where_sql} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?"

    with get_connection() as conn:
        total = int(conn.execute(count_sql, params).fetchone()["cnt"])
        rows = conn.execute(data_sql, [*params, limit, offset]).fetchall()
        claim_counts_rows = conn.execute(
            """
            SELECT i.public_id AS public_id, COUNT(*) AS cnt
            FROM claims c
            JOIN items i ON i.id = c.item_id
            WHERE c.status IN ('pending', 'approved')
            GROUP BY i.public_id
            """
        ).fetchall()

    claim_counts = {str(r["public_id"]): int(r["cnt"]) for r in claim_counts_rows}
    items = []
    for row in rows:
        item = _serialize_item(row, include_secret=False)
        item["active_claims_count"] = claim_counts.get(item["id"], 0)
        items.append(item)

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": (offset + len(items)) < total,
    }


@app.get("/api/items/{public_id}")
def get_item(public_id: str) -> dict[str, Any]:
    with get_connection() as conn:
        row = _get_item_by_public_id(conn, public_id)
        active_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM claims WHERE item_id = ? AND status IN ('pending', 'approved')",
            (int(row["id"]),),
        ).fetchone()

    item = _serialize_item(row, include_secret=False)
    item["active_claims_count"] = int(active_row["cnt"])
    return {"item": item}


@app.post("/api/items", status_code=status.HTTP_201_CREATED)
async def create_item(
    report_type: str = Form("found"),
    title: str = Form(...),
    category: str = Form(...),
    description: str = Form(""),
    zone: str = Form(...),
    location_detail: str = Form(""),
    map_x: Optional[str] = Form(None),
    map_y: Optional[str] = Form(None),
    custody_location: str = Form("Dépôt principal"),
    secret_detail: str = Form(""),
    reporter_name: str = Form(""),
    reporter_role: str = Form("Responsable dépôt"),
    photo: Optional[UploadFile] = File(None),
    _token: str = Depends(require_admin),
) -> dict[str, Any]:
    """Ajoute un objet trouvé (avec photo et emplacement) — réservé à l'administrateur."""
    clean_title = title.strip()
    if len(clean_title) < 2:
        raise HTTPException(status_code=400, detail="Le nom de l'objet est trop court.")
    if report_type not in {"found", "lost"}:
        raise HTTPException(status_code=400, detail="Type de signalement invalide.")

    parsed_x = _parse_coord(map_x)
    parsed_y = _parse_coord(map_y)
    photo_url = await save_photo(photo)
    initial_status = "available" if report_type == "found" else "searching"
    public_id = generate_public_id()
    ts = now_iso()

    with get_connection() as conn:
        new_id = conn.insert_returning_id(
            """
            INSERT INTO items (
                public_id, report_type, title, category, description, zone, location_detail,
                map_x, map_y, custody_location, secret_detail, photo_url,
                reporter_name, reporter_role, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                public_id,
                report_type,
                clean_title,
                category.strip() or "Autres",
                description.strip(),
                zone.strip() or "Cour principale",
                location_detail.strip(),
                parsed_x,
                parsed_y,
                custody_location.strip() or "Dépôt principal",
                secret_detail.strip(),
                photo_url,
                reporter_name.strip() or "Administration",
                reporter_role.strip() or "Responsable dépôt",
                initial_status,
                ts,
                ts,
            ),
        )
        row = conn.execute("SELECT * FROM items WHERE id = ?", (new_id,)).fetchone()

    broker.publish("catalog_updated", {"item_id": public_id})
    return {"item": _serialize_item(row, include_secret=True)}


@app.post("/api/items/{public_id}/claims", status_code=status.HTTP_201_CREATED)
def create_claim(public_id: str, payload: ClaimCreate) -> dict[str, Any]:
    """Permet à un utilisateur de réquisitionner un objet et notifie l'admin par e-mail."""
    with get_connection() as conn:
        item = _get_item_by_public_id(conn, public_id)
        internal_item_id = int(item["id"])
        if item["report_type"] != "found":
            raise HTTPException(status_code=400, detail="Impossible de réquisitionner cet élément.")
        if item["status"] in {"returned", "resolved"}:
            raise HTTPException(status_code=400, detail="Cet objet a déjà été restitué.")

        code = _generate_claim_code(conn)
        ts = now_iso()
        clean_name = payload.claimant_name.strip()
        clean_class = payload.claimant_class.strip()
        clean_contact = payload.claimant_contact.strip()
        clean_proof = payload.proof_description.strip()

        email_status, email_detail = send_requisition_email(
            item_title=item["title"],
            claim_code=code,
            claimant_name=clean_name,
            claimant_class=clean_class,
            claimant_contact=clean_contact,
            proof_description=clean_proof,
            zone=item["zone"],
            custody_location=item["custody_location"],
        )

        new_claim_id = conn.insert_returning_id(
            """
            INSERT INTO claims (
                item_id, claim_code, claimant_name, claimant_class,
                claimant_contact, proof_description, status, email_status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)
            """,
            (
                internal_item_id,
                code,
                clean_name,
                clean_class,
                clean_contact,
                clean_proof,
                email_status,
                ts,
                ts,
            ),
        )
        if item["status"] == "available":
            conn.execute(
                "UPDATE items SET status = 'claimed', updated_at = ? WHERE id = ?",
                (ts, internal_item_id),
            )
        claim = conn.execute("SELECT * FROM claims WHERE id = ?", (new_claim_id,)).fetchone()

    notify_email = get_notify_email()
    mailto_url = build_mailto_url(
        recipient=notify_email,
        item_title=item["title"],
        claim_code=code,
        claimant_name=clean_name,
        claimant_class=clean_class,
        claimant_contact=clean_contact,
        proof_description=clean_proof,
        zone=item["zone"],
        custody_location=item["custody_location"],
    )

    broker.publish("claim_created", {"item_id": public_id, "claim_code": code})
    return {
        "claim": _serialize_claim(claim, item_public_id=public_id),
        "email_status": email_status,
        "email_detail": email_detail,
        "notify_email": notify_email,
        "mailto_url": mailto_url,
    }


@app.post("/api/admin/login")
def admin_login(payload: AdminLoginRequest) -> dict[str, Any]:
    if not hmac.compare_digest(payload.pin, _get_admin_pin()):
        raise HTTPException(status_code=401, detail="Code PIN incorrect.")
    return {"token": _create_admin_token(), "expires_in": TOKEN_TTL_SECONDS}


@app.get("/api/admin/dashboard")
def admin_dashboard(_token: str = Depends(require_admin)) -> dict[str, Any]:
    with get_connection() as conn:
        item_rows = conn.execute("SELECT * FROM items ORDER BY created_at DESC, id DESC").fetchall()
        claim_rows = conn.execute(
            """
            SELECT c.*, i.public_id AS item_public_id, i.title AS item_title,
                   i.photo_url AS item_photo_url, i.custody_location AS item_custody_location,
                   i.secret_detail AS item_secret_detail, i.status AS item_status
            FROM claims c
            JOIN items i ON i.id = c.item_id
            ORDER BY
                CASE c.status WHEN 'pending' THEN 0 WHEN 'approved' THEN 1 ELSE 2 END,
                c.created_at DESC
            """
        ).fetchall()

    return {
        "items": [_serialize_item(r, include_secret=True) for r in item_rows],
        "claims": [_serialize_claim(c) for c in claim_rows],
    }


@app.patch("/api/admin/items/{public_id}")
def admin_update_item(
    public_id: str,
    payload: AdminItemUpdate,
    _token: str = Depends(require_admin),
) -> dict[str, Any]:
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="Aucune modification fournie.")

    ts = now_iso()
    if updates.get("status") == "returned" and "returned_at" not in updates:
        updates["returned_at"] = ts

    set_clauses = [f"{col} = ?" for col in updates]
    set_clauses.append("updated_at = ?")

    with get_connection() as conn:
        existing = _get_item_by_public_id(conn, public_id)
        internal_id = int(existing["id"])
        values = list(updates.values()) + [ts, internal_id]
        conn.execute(f"UPDATE items SET {', '.join(set_clauses)} WHERE id = ?", values)
        updated = conn.execute("SELECT * FROM items WHERE id = ?", (internal_id,)).fetchone()

    broker.publish("catalog_updated", {"item_id": public_id})
    return {"item": _serialize_item(updated, include_secret=True)}


@app.delete("/api/admin/items/{public_id}")
def admin_delete_item(public_id: str, _token: str = Depends(require_admin)) -> dict[str, bool]:
    with get_connection() as conn:
        row = _get_item_by_public_id(conn, public_id)
        photo_url = row["photo_url"]
        conn.execute("DELETE FROM items WHERE id = ?", (int(row["id"]),))

    delete_photo(photo_url)
    broker.publish("catalog_updated", {"item_id": public_id})
    return {"deleted": True}


@app.patch("/api/admin/claims/{claim_id}")
def admin_handle_claim(
    claim_id: int,
    payload: AdminClaimAction,
    _token: str = Depends(require_admin),
) -> dict[str, Any]:
    ts = now_iso()
    status_map = {
        "approve": "approved",
        "complete": "completed",
        "reject": "rejected",
    }
    new_claim_status = status_map[payload.action]

    with get_connection() as conn:
        claim = conn.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
        if not claim:
            raise HTTPException(status_code=404, detail="Réquisition introuvable.")

        conn.execute(
            "UPDATE claims SET status = ?, admin_note = ?, updated_at = ? WHERE id = ?",
            (new_claim_status, payload.admin_note.strip(), ts, claim_id),
        )

        internal_item_id = int(claim["item_id"])
        item_row = conn.execute("SELECT public_id FROM items WHERE id = ?", (internal_item_id,)).fetchone()
        public_id = item_row["public_id"] if item_row else ""

        if payload.action == "complete":
            recipient = f"{claim['claimant_name']} ({claim['claimant_class']})"
            conn.execute(
                """
                UPDATE items
                SET status = 'returned', returned_to = ?, returned_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (recipient, ts, ts, internal_item_id),
            )
            conn.execute(
                "UPDATE claims SET status = 'rejected', updated_at = ? WHERE item_id = ? AND id != ? AND status = 'pending'",
                (ts, internal_item_id, claim_id),
            )
        elif payload.action == "approve":
            conn.execute(
                "UPDATE items SET status = 'claimed', updated_at = ? WHERE id = ?",
                (ts, internal_item_id),
            )
        elif payload.action == "reject":
            remaining = int(
                conn.execute(
                    "SELECT COUNT(*) AS cnt FROM claims WHERE item_id = ? AND status IN ('pending', 'approved')",
                    (internal_item_id,),
                ).fetchone()["cnt"]
            )
            if remaining == 0:
                conn.execute(
                    "UPDATE items SET status = 'available', updated_at = ? WHERE id = ? AND status = 'claimed'",
                    (ts, internal_item_id),
                )

        updated_claim = conn.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()

    broker.publish("claim_updated", {"item_id": public_id, "claim_id": claim_id})
    return {"claim": _serialize_claim(updated_claim, item_public_id=public_id)}
