from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import secrets

from alembic import op
import sqlalchemy as sa

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# revision identifiers, used by Alembic.
revision = "20260825_0075"
down_revision = "20260824_0074"
branch_labels = None
depends_on = None

CURRENT_TOTP_SECRET_VERSION = "totp-v2"
LEGACY_TOTP_SECRET_VERSION = "totp-v1"
AES_GCM_NONCE_BYTES = 12

INVALID_KEY_VALUES = {
    "",
    "change-me-in-production",
    "replace-with-a-long-random-secret",
    "replace-with-a-separate-long-random-secret",
    "set-this-to-a-stable-random-secret-before-starting",
    "set-me",
}


def _base64url_encode(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")


def _base64url_decode(payload: str) -> bytes:
    padding = "=" * (-len(payload) % 4)
    return base64.urlsafe_b64decode(f"{payload}{padding}".encode("ascii"))


def _clean_env_value(name: str) -> str:
    return os.getenv(name, "").strip()


def _require_totp_encryption_key() -> str:
    key_source = _clean_env_value("TOTP_ENCRYPTION_KEY") or _clean_env_value(
        "AUTH_TOTP_SECRET_ENCRYPTION_KEY"
    )
    if key_source in INVALID_KEY_VALUES or len(key_source) < 32:
        raise RuntimeError(
            "TOTP_ENCRYPTION_KEY must be a stable random secret with at least 32 characters."
        )
    return key_source


def _derive_aes_key(key_source: str) -> bytes:
    return hashlib.sha256(f"totp-aes-gcm:{key_source}".encode("utf-8")).digest()


def _encrypt_totp_secret(secret: str, *, key_source: str | None = None) -> str:
    normalized_secret = _normalize_totp_secret(secret)
    nonce = secrets.token_bytes(AES_GCM_NONCE_BYTES)
    ciphertext = AESGCM(_derive_aes_key(key_source or _require_totp_encryption_key())).encrypt(
        nonce,
        normalized_secret.encode("ascii"),
        CURRENT_TOTP_SECRET_VERSION.encode("ascii"),
    )
    return ":".join(
        [
            CURRENT_TOTP_SECRET_VERSION,
            _base64url_encode(nonce),
            _base64url_encode(ciphertext),
        ]
    )


def _normalize_totp_secret(secret: str) -> str:
    normalized = secret.strip().replace(" ", "").upper()
    if not normalized:
        raise RuntimeError("Stored TOTP secret is empty.")
    padding = "=" * (-len(normalized) % 8)
    try:
        base64.b32decode(f"{normalized}{padding}", casefold=True)
    except (binascii.Error, ValueError) as exc:
        raise RuntimeError("Stored TOTP secret is not valid Base32.") from exc
    return normalized


def _legacy_key_sources() -> list[str]:
    seen: set[str] = set()
    key_sources: list[str] = []
    for name in ("AUTH_TOTP_SECRET_ENCRYPTION_KEY", "TOTP_ENCRYPTION_KEY", "AUTH_JWT_SECRET"):
        key_source = _clean_env_value(name)
        if key_source and key_source not in seen:
            key_sources.append(key_source)
            seen.add(key_source)
    return key_sources


def _derive_legacy_totp_secret_keys(key_source: str) -> tuple[bytes, bytes]:
    master_key = hashlib.sha256(f"totp-secret:{key_source}".encode("utf-8")).digest()
    encryption_key = hmac.new(master_key, b"encryption", hashlib.sha256).digest()
    mac_key = hmac.new(master_key, b"authentication", hashlib.sha256).digest()
    return encryption_key, mac_key


def _legacy_keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    chunks: list[bytes] = []
    counter = 0
    produced = 0
    while produced < length:
        chunk = hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        chunks.append(chunk)
        produced += len(chunk)
        counter += 1
    return b"".join(chunks)[:length]


def _xor_bytes(payload: bytes, mask: bytes) -> bytes:
    return bytes(payload_byte ^ mask_byte for payload_byte, mask_byte in zip(payload, mask))


def _decrypt_legacy_totp_secret(encrypted_secret: str, key_source: str) -> str:
    try:
        version, nonce_text, ciphertext_text, tag_text = encrypted_secret.split(":", 3)
        nonce = _base64url_decode(nonce_text)
        ciphertext = _base64url_decode(ciphertext_text)
        actual_tag = _base64url_decode(tag_text)
    except (ValueError, binascii.Error) as exc:
        raise RuntimeError("Malformed legacy TOTP secret.") from exc
    if version != LEGACY_TOTP_SECRET_VERSION:
        raise RuntimeError("Unsupported legacy TOTP secret version.")

    encryption_key, mac_key = _derive_legacy_totp_secret_keys(key_source)
    signed_payload = b".".join([version.encode("ascii"), nonce, ciphertext])
    expected_tag = hmac.new(mac_key, signed_payload, hashlib.sha256).digest()
    if not hmac.compare_digest(actual_tag, expected_tag):
        raise InvalidTag

    plaintext = _xor_bytes(ciphertext, _legacy_keystream(encryption_key, nonce, len(ciphertext)))
    try:
        return _normalize_totp_secret(plaintext.decode("ascii"))
    except UnicodeDecodeError as exc:
        raise RuntimeError("Invalid legacy TOTP secret payload.") from exc


def _stored_totp_secret_to_plaintext(stored_secret: str) -> str:
    candidate = stored_secret.strip()
    if candidate.startswith(f"{CURRENT_TOTP_SECRET_VERSION}:"):
        raise RuntimeError("Current TOTP secret format does not need migration.")
    if not candidate.startswith(f"{LEGACY_TOTP_SECRET_VERSION}:"):
        return _normalize_totp_secret(candidate)

    for key_source in _legacy_key_sources():
        try:
            return _decrypt_legacy_totp_secret(candidate, key_source)
        except InvalidTag:
            continue
    raise RuntimeError("Legacy TOTP secret cannot be decrypted with the configured migration keys.")


def upgrade() -> None:
    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            """
            select id, totp_secret
            from app_users
            where totp_secret is not null
              and btrim(totp_secret) <> ''
            """
        )
    ).fetchall()

    for user_id, stored_secret in rows:
        if str(stored_secret).startswith(f"{CURRENT_TOTP_SECRET_VERSION}:"):
            continue

        plaintext_secret = _stored_totp_secret_to_plaintext(str(stored_secret))
        encrypted_secret = _encrypt_totp_secret(plaintext_secret)
        connection.execute(
            sa.text(
                """
                update app_users
                set totp_secret = :totp_secret
                where id = :user_id
                """
            ),
            {"totp_secret": encrypted_secret, "user_id": user_id},
        )


def downgrade() -> None:
    raise RuntimeError(
        "Downgrade would require writing TOTP secrets back to plaintext and is intentionally unsupported."
    )
