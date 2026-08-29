import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import uuid4

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from app.features.auth import security

TEST_TOTP_ENCRYPTION_KEY = "test-suite-totp-encryption-key-0123456789abcdef"


def _load_migration_module():
    migration_path = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "20260825_0075_encrypt_totp_secrets_with_aes_gcm.py"
    )
    spec = importlib.util.spec_from_file_location("totp_secret_aes_gcm_migration", migration_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load TOTP migration module.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _Connection:
    def __init__(self, rows):
        self.rows = rows
        self.updates = []

    def execute(self, _statement, params=None):
        if params is None:
            return _Result(self.rows)
        self.updates.append(params)
        return _Result([])


class TotpSecretMigrationTests(unittest.TestCase):
    def test_plaintext_totp_secret_is_rewritten_as_aes_gcm_ciphertext(self) -> None:
        migration = _load_migration_module()
        user_id = uuid4()
        plaintext_secret = "JBSWY3DPEHPK3PXP"
        connection = _Connection([(user_id, plaintext_secret)])

        with patch.dict(
            os.environ,
            {"TOTP_ENCRYPTION_KEY": TEST_TOTP_ENCRYPTION_KEY},
        ), patch.object(migration.op, "get_bind", return_value=connection):
            migration.upgrade()

        self.assertEqual(len(connection.updates), 1)
        update = connection.updates[0]
        encrypted_secret = update["totp_secret"]
        self.assertEqual(update["user_id"], user_id)
        self.assertTrue(encrypted_secret.startswith("totp-v2:"))
        self.assertNotIn(plaintext_secret, encrypted_secret)
        self.assertEqual(security.decrypt_totp_secret(encrypted_secret), plaintext_secret)

    def test_current_aes_gcm_totp_secret_is_not_rewritten(self) -> None:
        migration = _load_migration_module()
        encrypted_secret = security.encrypt_totp_secret("JBSWY3DPEHPK3PXP")
        connection = _Connection([(uuid4(), encrypted_secret)])

        with patch.dict(
            os.environ,
            {"TOTP_ENCRYPTION_KEY": TEST_TOTP_ENCRYPTION_KEY},
        ), patch.object(migration.op, "get_bind", return_value=connection):
            migration.upgrade()

        self.assertEqual(connection.updates, [])

    def test_migration_requires_stable_totp_encryption_key(self) -> None:
        migration = _load_migration_module()
        connection = _Connection([(uuid4(), "JBSWY3DPEHPK3PXP")])

        with patch.dict(
            os.environ,
            {
                "TOTP_ENCRYPTION_KEY": "",
                "AUTH_TOTP_SECRET_ENCRYPTION_KEY": "",
            },
        ), patch.object(migration.op, "get_bind", return_value=connection):
            with self.assertRaisesRegex(RuntimeError, "TOTP_ENCRYPTION_KEY"):
                migration.upgrade()

        self.assertEqual(connection.updates, [])


if __name__ == "__main__":
    unittest.main()
