import os
from datetime import UTC, datetime, timedelta
import unittest

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from app.features.auth import security


class AuthSecurityTests(unittest.TestCase):
    def test_password_hash_round_trip(self) -> None:
        password_hash = security.hash_password("correct-horse-123")

        self.assertTrue(security.verify_password("correct-horse-123", password_hash))
        self.assertFalse(security.verify_password("wrong-password", password_hash))
        self.assertNotIn("correct-horse-123", password_hash)

    def test_access_token_round_trip(self) -> None:
        token, expires_at = security.create_access_token(
            subject="00000000-0000-0000-0000-000000000001",
            email="admin@example.com",
            role="admin",
        )

        payload = security.decode_access_token(token)

        self.assertEqual(payload["sub"], "00000000-0000-0000-0000-000000000001")
        self.assertEqual(payload["email"], "admin@example.com")
        self.assertEqual(payload["role"], "admin")
        self.assertGreater(expires_at, datetime.now(UTC) + timedelta(minutes=1))

    def test_tampered_access_token_is_rejected(self) -> None:
        token, _ = security.create_access_token(
            subject="00000000-0000-0000-0000-000000000001",
            email="admin@example.com",
            role="admin",
        )
        header, payload, signature = token.split(".", 2)
        next_payload = f"{payload[:-1]}{'A' if payload[-1] != 'A' else 'B'}"
        tampered_token = f"{header}.{next_payload}.{signature}"

        with self.assertRaises(security.AuthTokenError):
            security.decode_access_token(tampered_token)

    def test_refresh_token_generation_and_hashing(self) -> None:
        token = security.generate_refresh_token()
        token_hash = security.hash_refresh_token(token)

        self.assertGreaterEqual(len(token), 32)
        self.assertEqual(len(token_hash), 64)
        self.assertEqual(token_hash, security.hash_refresh_token(token))

    def test_refresh_token_expiry_uses_day_based_ttl(self) -> None:
        expires_at = security.refresh_token_expires_at()

        self.assertGreater(expires_at, datetime.now(UTC) + timedelta(days=1))

    def test_totp_secret_aes_gcm_encrypt_decrypt_round_trip(self) -> None:
        secret = "JBSWY3DPEHPK3PXP"

        encrypted_secret = security.encrypt_totp_secret(secret)

        self.assertTrue(encrypted_secret.startswith("totp-v2:"))
        self.assertNotIn(secret, encrypted_secret)
        self.assertEqual(security.decrypt_totp_secret(encrypted_secret), secret)

    def test_totp_secret_tampering_is_rejected(self) -> None:
        encrypted_secret = security.encrypt_totp_secret("JBSWY3DPEHPK3PXP")
        version, nonce, ciphertext = encrypted_secret.split(":", 2)
        next_first_ciphertext_char = "A" if ciphertext[0] != "A" else "B"
        tampered_secret = f"{version}:{nonce}:{next_first_ciphertext_char}{ciphertext[1:]}"

        with self.assertRaises(security.TotpSecretError):
            security.decrypt_totp_secret(tampered_secret)


if __name__ == "__main__":
    unittest.main()
