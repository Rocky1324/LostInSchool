"""Stockage des photos (Supabase Storage CDN si configuré, sinon disque local)."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Optional

import httpx
from fastapi import HTTPException, UploadFile, status

from app.config import load_local_env
from app.database import UPLOAD_DIR

MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 Mo
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _supabase_settings() -> tuple[str, str, str]:
    load_local_env()
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
    bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "lostinschools").strip()
    return url, key, bucket


def is_cloud_storage_enabled() -> bool:
    url, key, bucket = _supabase_settings()
    return bool(url and key and bucket)


async def save_photo(photo: Optional[UploadFile]) -> str:
    """Valide et enregistre une photo sur Supabase Storage ou en local."""
    if photo is None or not photo.filename:
        return ""

    ext = Path(photo.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Format d'image non supporté (utilisez JPG, PNG, WebP ou GIF).",
        )

    content = await photo.read()
    if not content:
        return ""
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La photo dépasse la limite maximale de 8 Mo.",
        )

    safe_name = f"{uuid.uuid4().hex}{ext}"
    supa_url, supa_key, bucket = _supabase_settings()
    if supa_url and supa_key and bucket:
        upload_endpoint = f"{supa_url}/storage/v1/object/{bucket}/{safe_name}"
        headers = {
            "Authorization": f"Bearer {supa_key}",
            "apikey": supa_key,
            "Content-Type": CONTENT_TYPES.get(ext, "application/octet-stream"),
            "x-upsert": "true",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(upload_endpoint, content=content, headers=headers)
        if resp.status_code not in (200, 201):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Échec de l'envoi vers le stockage cloud ({resp.status_code}).",
            )
        return f"{supa_url}/storage/v1/object/public/{bucket}/{safe_name}"

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    (UPLOAD_DIR / safe_name).write_bytes(content)
    return f"/static/uploads/{safe_name}"


def delete_photo(photo_url: str) -> None:
    """Supprime une photo locale ou hébergée sur Supabase Storage."""
    if not photo_url:
        return
    if photo_url.startswith("/static/uploads/"):
        filename = Path(photo_url).name
        target = UPLOAD_DIR / filename
        if target.exists() and target.is_file():
            target.unlink(missing_ok=True)
        return

    supa_url, supa_key, bucket = _supabase_settings()
    prefix = f"{supa_url}/storage/v1/object/public/{bucket}/" if supa_url else ""
    if prefix and photo_url.startswith(prefix) and supa_key:
        obj_name = photo_url[len(prefix) :]
        endpoint = f"{supa_url}/storage/v1/object/{bucket}/{obj_name}"
        try:
            httpx.delete(
                endpoint,
                headers={"Authorization": f"Bearer {supa_key}", "apikey": supa_key},
                timeout=8.0,
            )
        except Exception:
            pass
