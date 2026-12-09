"""Envoi automatique d'e-mails de notification pour LostinSchools."""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from urllib.parse import quote

from app.config import load_local_env


def get_notify_email() -> str:
    load_local_env()
    return os.environ.get("CATTS_NOTIFY_EMAIL", "hadassavolcimus@gmail.com")


def build_mailto_url(
    *,
    recipient: str,
    item_title: str,
    claim_code: str,
    claimant_name: str,
    claimant_class: str,
    claimant_contact: str,
    proof_description: str,
    zone: str,
    custody_location: str,
) -> str:
    """Construit un lien mailto pré-rempli pour une réquisition."""
    subject = f"[LostinSchools] Réquisition : {item_title} ({claim_code})"
    body = "\n".join(
        [
            "Bonjour,",
            "",
            f"Une nouvelle réquisition a été effectuée sur LostinSchools :",
            f"- Code de retrait : {claim_code}",
            f"- Objet réquisitionné : {item_title}",
            f"- Zone / Point de retrait : {zone} ({custody_location})",
            f"- Élève : {claimant_name} ({claimant_class})",
            f"- Contact : {claimant_contact or 'Non renseigné'}",
            f"- Message / Justification : {proof_description}",
            "",
            "Ce message a également été enregistré dans l'Espace Dépôt (Admin).",
        ]
    )
    return f"mailto:{quote(recipient, safe='@')}?subject={quote(subject)}&body={quote(body)}"


def send_requisition_email(
    *,
    item_title: str,
    claim_code: str,
    claimant_name: str,
    claimant_class: str,
    claimant_contact: str,
    proof_description: str,
    zone: str,
    custody_location: str,
) -> tuple[str, str]:
    """Tente d'envoyer l'e-mail automatiquement via SMTP si configuré.

    Retourne un tuple (statut, détail) parmi :
    - ('sent', '')
    - ('not_configured', 'SMTP non configuré')
    - ('failed', '<raison>')
    """
    load_local_env()
    recipient = get_notify_email()
    smtp_user = os.environ.get("CATTS_SMTP_USER", "").strip()
    smtp_password = os.environ.get("CATTS_SMTP_PASSWORD", "").strip()
    smtp_host = os.environ.get("CATTS_SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.environ.get("CATTS_SMTP_PORT", "465"))

    if not smtp_user or not smtp_password:
        return ("not_configured", "Variables CATTS_SMTP_USER / CATTS_SMTP_PASSWORD absentes.")

    msg = EmailMessage()
    msg["Subject"] = f"[LostinSchools] Réquisition : {item_title} ({claim_code})"
    msg["From"] = smtp_user
    msg["To"] = recipient
    msg.set_content(
        "\n".join(
            [
                "Nouvelle réquisition sur LostinSchools (Collège Catts Pressoir)",
                "===============================================================",
                f"Code de retrait : {claim_code}",
                f"Objet           : {item_title}",
                f"Zone / Dépôt    : {zone} — {custody_location}",
                f"Élève           : {claimant_name} ({claimant_class})",
                f"Contact         : {claimant_contact or 'Non renseigné'}",
                "",
                "Message de réquisition :",
                proof_description,
            ]
        )
    )

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10) as server:
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        return ("sent", "")
    except Exception as exc:  # pragma: no cover - dépend du serveur SMTP externe
        return ("failed", str(exc))
