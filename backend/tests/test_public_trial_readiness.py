import json
import logging
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import JsonLogFormatter, app, logger


class PublicTrialReadinessTests(unittest.TestCase):
    next_client_ip = 1

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "dti.db"
        schema_path = Path(__file__).parents[1] / "schema.sql"
        connection = sqlite3.connect(self.database_path)
        try:
            connection.executescript(schema_path.read_text(encoding="utf-8"))
        finally:
            connection.close()

        self.database_patch = patch("app.main.DB_PATH", self.database_path)
        self.database_patch.start()
        client_ip = "192.0.2.{}".format(self.next_client_ip)
        type(self).next_client_ip += 1
        self.client_context = TestClient(
            app, base_url="https://testserver", client=(client_ip, 50000)
        )
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.database_patch.stop()
        self.temp_dir.cleanup()

    def test_account_requires_a_valid_session(self):
        response = self.client.get("/api/account/me")

        self.assertEqual(response.status_code, 401)

    def test_registration_creates_a_session_without_exposing_password(self):
        password = "StrongPass123!"
        with self.assertLogs("dti", level="INFO") as captured_logs:
            response = self.client.post(
                "/api/auth/register",
                json={"email": "researcher@example.org", "password": password},
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["email"], "researcher@example.org")
        self.assertNotIn("password", response.json())
        self.assertNotIn("password_hash", response.json())
        self.assertIn("httponly", response.headers["set-cookie"].lower())
        self.assertIn("secure", response.headers["set-cookie"].lower())
        self.assertNotIn("researcher@example.org", "\n".join(captured_logs.output))
        self.assertNotIn(password, "\n".join(captured_logs.output))

        connection = sqlite3.connect(self.database_path)
        try:
            password_hash, token_hash = connection.execute(
                "SELECT password_hash, token_hash FROM users JOIN sessions ON users.id = sessions.user_id"
            ).fetchone()
        finally:
            connection.close()
        self.assertTrue(password_hash.startswith("$argon2id$"))
        self.assertNotEqual(token_hash, self.client.cookies.get("dti_session"))

        account = self.client.get("/api/account/me")
        self.assertEqual(account.status_code, 200)
        self.assertEqual(account.json()["email"], "researcher@example.org")

    def test_request_log_formatter_produces_structured_fields(self):
        record = logging.LogRecord(
            "dti",
            logging.INFO,
            "main.py",
            1,
            "request_completed",
            (),
            None,
        )
        record.method = "GET"
        record.path = "/api/health"
        record.status_code = 200

        payload = json.loads(JsonLogFormatter().format(record))

        self.assertEqual(payload["message"], "request_completed")
        self.assertEqual(payload["method"], "GET")
        self.assertEqual(payload["status_code"], 200)

    def test_expired_session_is_rejected(self):
        self.client.post(
            "/api/auth/register",
            json={"email": "researcher@example.org", "password": "StrongPass123!"},
        )
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute("UPDATE sessions SET expires_at = 1")
            connection.commit()
        finally:
            connection.close()

        self.assertEqual(self.client.get("/api/account/me").status_code, 401)

    def test_logout_revokes_the_current_session(self):
        credentials = {
            "email": "researcher@example.org",
            "password": "StrongPass123!",
        }
        self.client.post(
            "/api/auth/register",
            json=credentials,
        )

        logout = self.client.post("/api/auth/logout")

        self.assertEqual(logout.status_code, 200)
        self.assertEqual(self.client.get("/api/account/me").status_code, 401)
        login = self.client.post("/api/auth/login", json=credentials)
        self.assertEqual(login.status_code, 200)
        self.assertEqual(self.client.get("/api/account/me").status_code, 200)

    def test_duplicate_email_is_rejected_without_leaking_account_data(self):
        payload = {
            "email": "researcher@example.org",
            "password": "StrongPass123!",
        }
        self.assertEqual(self.client.post("/api/auth/register", json=payload).status_code, 201)

        duplicate = self.client.post("/api/auth/register", json=payload)

        self.assertEqual(duplicate.status_code, 409)

    def test_password_validation_error_does_not_echo_password(self):
        response = self.client.post(
            "/api/auth/register",
            json={"email": "researcher@example.org", "password": "secret"},
        )

        self.assertEqual(response.status_code, 422)
        self.assertNotIn("secret", response.text)

    def test_api_rate_limit_rejects_excess_login_attempts(self):
        responses = [
            self.client.post(
                "/api/auth/login",
                json={
                    "email": "unknown@example.org",
                    "password": "WrongPassword123!",
                },
            )
            for _ in range(6)
        ]

        self.assertTrue(all(response.status_code == 401 for response in responses[:5]))
        self.assertEqual(responses[5].status_code, 429)

    def test_api_default_rate_limit_applies_to_public_endpoints(self):
        was_disabled = logger.disabled
        logger.disabled = True
        try:
            responses = [self.client.get("/api/health") for _ in range(121)]
        finally:
            logger.disabled = was_disabled

        self.assertEqual(responses[-1].status_code, 429)

    def test_health_reports_application_and_confidence_formula_versions(self):
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertTrue(response.json()["app_version"])
        self.assertTrue(response.json()["evidence_confidence_formula_version"])

    def test_api_docs_are_hidden_by_default(self):
        self.assertFalse(app.debug)
        self.assertEqual(self.client.get("/docs").status_code, 404)
        self.assertEqual(self.client.get("/openapi.json").status_code, 404)

    def test_cors_allows_configured_frontend_origin_with_credentials(self):
        response = self.client.options(
            "/api/account/me",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "http://localhost:5173",
        )
        self.assertEqual(response.headers["access-control-allow-credentials"], "true")

    def test_chembl_read_endpoints_remain_public(self):
        response = self.client.get("/api/proteins")

        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
