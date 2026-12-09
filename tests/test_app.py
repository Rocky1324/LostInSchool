"""Tests automatisés pour LostinSchools — Collège Catts Pressoir."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.database import UPLOAD_DIR, init_db
from app.main import app


class LostInSchoolsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_catts.db"
        os.environ["CATTS_DB_PATH"] = str(self.db_path)
        os.environ["CATTS_ADMIN_PIN"] = "secret-test-pin"
        init_db()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        os.environ.pop("CATTS_DB_PATH", None)
        os.environ.pop("CATTS_ADMIN_PIN", None)
        self.tmp_dir.cleanup()

    def test_homepage_and_meta(self) -> None:
        for path in ("/", "/objet/1", "/admin", "/admin/ajouter"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200)
            self.assertIn("LostinSchools", resp.text)

        meta = self.client.get("/api/meta").json()
        self.assertEqual(meta["app_name"], "LostinSchools")
        self.assertEqual(meta["contact_email"], "hadassavolcimus@gmail.com")
        self.assertEqual(meta["db_backend"], "sqlite")
        self.assertIn("Cour principale", meta["zones"])
        self.assertIn("Dépôt principal", meta["custody_locations"])

        empty_list = self.client.get("/api/items").json()
        self.assertEqual(empty_list["total"], 0)
        self.assertEqual(empty_list["items"], [])

    def test_only_admin_can_add_items_and_requisition_notifies_admin_and_email(self) -> None:
        fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        form_data = {
            "report_type": "found",
            "title": "Sac à dos bleu marine",
            "category": "Sacs & Trousses",
            "description": "Sac trouvé devant le laboratoire.",
            "zone": "Laboratoires & Sciences",
            "location_detail": "Couloir du 1er étage",
            "map_x": "64.5",
            "map_y": "21.0",
            "custody_location": "Dépôt principal",
            "secret_detail": "Porte-clés fusée dans la poche avant",
            "reporter_name": "Prof. Michel",
            "reporter_role": "Responsable dépôt",
        }

        # Un utilisateur non-admin ne peut pas publier d'objet/photo
        unauth_resp = self.client.post(
            "/api/items",
            data=form_data,
            files={"photo": ("sac.png", fake_png, "image/png")},
        )
        self.assertEqual(unauth_resp.status_code, 401)

        # Connexion admin valide
        login_resp = self.client.post("/api/admin/login", json={"pin": "secret-test-pin"})
        self.assertEqual(login_resp.status_code, 200)
        headers = {"X-Admin-Token": login_resp.json()["token"]}

        create_resp = self.client.post(
            "/api/items",
            headers=headers,
            data=form_data,
            files={"photo": ("sac.png", fake_png, "image/png")},
        )
        self.assertEqual(create_resp.status_code, 201)
        created = create_resp.json()["item"]
        self.assertIsInstance(created["id"], str)
        self.assertGreaterEqual(len(created["id"]), 8)
        self.assertFalse(created["id"].isdigit())
        self.assertEqual(self.client.get("/api/items/1").status_code, 404)
        self.assertEqual(created["status"], "available")
        self.assertTrue(created["photo_url"].startswith("/static/uploads/"))

        uploaded_file = UPLOAD_DIR / Path(created["photo_url"]).name
        self.assertTrue(uploaded_file.exists())

        # Un utilisateur réquisitionne l'objet et l'e-mail automatique est déclenché
        with patch("app.main.send_requisition_email", return_value=("sent", "")) as mock_mail:
            claim_resp = self.client.post(
                f"/api/items/{created['id']}/claims",
                json={
                    "claimant_name": "Nadine Joseph",
                    "claimant_class": "NS1",
                    "claimant_contact": "3811-0000",
                    "proof_description": "Il y a un porte-clés fusée dedans.",
                },
            )
            self.assertEqual(claim_resp.status_code, 201)
            mock_mail.assert_called_once()

        payload = claim_resp.json()
        claim = payload["claim"]
        self.assertTrue(claim["claim_code"].startswith("CCP-"))
        self.assertEqual(payload["email_status"], "sent")
        self.assertEqual(payload["notify_email"], "hadassavolcimus@gmail.com")
        self.assertTrue(payload["mailto_url"].startswith("mailto:hadassavolcimus@gmail.com"))

        # Le message apparaît dans la page admin
        dash = self.client.get("/api/admin/dashboard", headers=headers).json()
        matching_claims = [c for c in dash["claims"] if c["id"] == claim["id"]]
        self.assertEqual(len(matching_claims), 1)
        self.assertEqual(matching_claims[0]["item_id"], created["id"])
        self.assertEqual(matching_claims[0]["proof_description"], "Il y a un porte-clés fusée dedans.")
        self.assertEqual(matching_claims[0]["email_status"], "sent")

        # Confirmer la remise
        complete_resp = self.client.patch(
            f"/api/admin/claims/{claim['id']}",
            headers=headers,
            json={"action": "complete", "admin_note": "Vérifié au dépôt"},
        )
        self.assertEqual(complete_resp.status_code, 200)
        self.assertEqual(self.client.get(f"/api/items/{created['id']}").json()["item"]["status"], "returned")

        # Suppression nettoie aussi l'image uploadée
        del_resp = self.client.delete(f"/api/admin/items/{created['id']}", headers=headers)
        self.assertEqual(del_resp.status_code, 200)
        self.assertFalse(uploaded_file.exists())


if __name__ == "__main__":
    unittest.main()
