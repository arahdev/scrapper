from __future__ import annotations

import base64
import binascii
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
from io import BytesIO
import json
import secrets
import struct
from typing import Any
from urllib.parse import quote, urlencode

from app.config import settings

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError:  # pragma: no cover - production installs cryptography from project deps.
    AESGCM = None
    InvalidTag = ValueError

try:
    import pyotp as _pyotp
except ImportError:  # pragma: no cover - production installs pyotp from project deps.
    _pyotp = None

try:
    import qrcode as _qrcode
except ImportError:  # pragma: no cover - production installs qrcode from project deps.
    _qrcode = None

JWT_ALGORITHM = "HS256"
PASSWORD_HASH_ALGORITHM = "pbkdf2_sha256"
PASSWORD_HASH_ITERATIONS = 390_000
TOTP_ALGORITHM = "SHA1"
TOTP_DIGITS = 6
TOTP_INTERVAL_SECONDS = 30
TOTP_SECRET_ENCRYPTION_VERSION = "totp-v2"
TOTP_LEGACY_SECRET_ENCRYPTION_VERSION = "totp-v1"
TOTP_AES_GCM_NONCE_BYTES = 12


class AuthTokenError(ValueError):
    pass


class TotpSecretError(ValueError):
    pass


class TotpQrCodeError(ValueError):
    pass


def _base64url_encode(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")


def _base64url_decode(payload: str) -> bytes:
    padding = "=" * (-len(payload) % 4)
    return base64.urlsafe_b64decode(f"{payload}{padding}".encode("ascii"))


def _json_dumps(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")


def _totp_encryption_key_source() -> str:
    key_source = settings.effective_totp_encryption_key
    if not key_source:
        raise TotpSecretError("TOTP encryption key is not configured.")
    return key_source


def _derive_totp_aes_key() -> bytes:
    key_source = _totp_encryption_key_source()
    return hashlib.sha256(f"totp-aes-gcm:{key_source}".encode("utf-8")).digest()


def _legacy_totp_key_sources() -> list[str]:
    seen: set[str] = set()
    key_sources: list[str] = []
    for key_source in (
        settings.auth_totp_secret_encryption_key.strip(),
        settings.totp_encryption_key.strip(),
        settings.auth_jwt_secret.strip(),
    ):
        if key_source and key_source not in seen:
            key_sources.append(key_source)
            seen.add(key_source)
    return key_sources


def _derive_legacy_totp_secret_keys(key_source: str) -> tuple[bytes, bytes]:
    master_key = hashlib.sha256(f"totp-secret:{key_source}".encode("utf-8")).digest()
    encryption_key = hmac.new(master_key, b"encryption", hashlib.sha256).digest()
    mac_key = hmac.new(master_key, b"authentication", hashlib.sha256).digest()
    return encryption_key, mac_key


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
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


def normalize_totp_secret(secret: str) -> str:
    return secret.strip().replace(" ", "").upper()


def is_current_totp_secret_encryption(encrypted_secret: str) -> bool:
    return encrypted_secret.startswith(f"{TOTP_SECRET_ENCRYPTION_VERSION}:")


def encrypt_totp_secret(secret: str) -> str:
    if AESGCM is None:
        raise TotpSecretError("TOTP AES-GCM encryption is unavailable.")

    normalized_secret = normalize_totp_secret(secret)
    plaintext = normalized_secret.encode("ascii")
    nonce = secrets.token_bytes(TOTP_AES_GCM_NONCE_BYTES)
    ciphertext = AESGCM(_derive_totp_aes_key()).encrypt(
        nonce,
        plaintext,
        TOTP_SECRET_ENCRYPTION_VERSION.encode("ascii"),
    )
    return ":".join(
        [
            TOTP_SECRET_ENCRYPTION_VERSION,
            _base64url_encode(nonce),
            _base64url_encode(ciphertext),
        ]
    )


def decrypt_totp_secret(encrypted_secret: str) -> str:
    try:
        version, *parts = encrypted_secret.split(":")
    except (ValueError, binascii.Error) as exc:
        raise TotpSecretError("Malformed TOTP secret.") from exc

    if version != TOTP_SECRET_ENCRYPTION_VERSION:
        if version == TOTP_LEGACY_SECRET_ENCRYPTION_VERSION:
            return _decrypt_legacy_totp_secret(encrypted_secret)
        raise TotpSecretError("Unsupported TOTP secret version.")
    if len(parts) != 2:
        raise TotpSecretError("Malformed TOTP secret.")

    try:
        nonce_text, ciphertext_text = parts
        nonce = _base64url_decode(nonce_text)
        ciphertext = _base64url_decode(ciphertext_text)
    except (ValueError, binascii.Error) as exc:
        raise TotpSecretError("Malformed TOTP secret.") from exc
    if len(nonce) != TOTP_AES_GCM_NONCE_BYTES:
        raise TotpSecretError("Malformed TOTP secret.")
    if AESGCM is None:
        raise TotpSecretError("TOTP AES-GCM encryption is unavailable.")

    try:
        plaintext = AESGCM(_derive_totp_aes_key()).decrypt(
            nonce,
            ciphertext,
            TOTP_SECRET_ENCRYPTION_VERSION.encode("ascii"),
        )
    except InvalidTag as exc:
        raise TotpSecretError("Invalid TOTP secret signature.") from exc

    try:
        return normalize_totp_secret(plaintext.decode("ascii"))
    except UnicodeDecodeError as exc:
        raise TotpSecretError("Invalid TOTP secret payload.") from exc


def _decrypt_legacy_totp_secret(encrypted_secret: str) -> str:
    try:
        version, nonce_text, ciphertext_text, tag_text = encrypted_secret.split(":", 3)
    except ValueError as exc:
        raise TotpSecretError("Malformed TOTP secret.") from exc
    if version != TOTP_LEGACY_SECRET_ENCRYPTION_VERSION:
        raise TotpSecretError("Unsupported TOTP secret version.")

    try:
        nonce = _base64url_decode(nonce_text)
        ciphertext = _base64url_decode(ciphertext_text)
        actual_tag = _base64url_decode(tag_text)
    except (ValueError, binascii.Error) as exc:
        raise TotpSecretError("Malformed TOTP secret.") from exc

    encryption_key = None
    for key_source in _legacy_totp_key_sources():
        candidate_encryption_key, mac_key = _derive_legacy_totp_secret_keys(key_source)
        signed_payload = b".".join([version.encode("ascii"), nonce, ciphertext])
        expected_tag = hmac.new(mac_key, signed_payload, hashlib.sha256).digest()
        if hmac.compare_digest(actual_tag, expected_tag):
            encryption_key = candidate_encryption_key
            break
    if encryption_key is None:
        raise TotpSecretError("Invalid TOTP secret signature.")

    plaintext = _xor_bytes(ciphertext, _keystream(encryption_key, nonce, len(ciphertext)))
    try:
        return normalize_totp_secret(plaintext.decode("ascii"))
    except UnicodeDecodeError as exc:
        raise TotpSecretError("Invalid TOTP secret payload.") from exc


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_HASH_ITERATIONS,
    )
    return "$".join(
        [
            PASSWORD_HASH_ALGORITHM,
            str(PASSWORD_HASH_ITERATIONS),
            _base64url_encode(salt),
            _base64url_encode(digest),
        ]
    )


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        algorithm, iterations_text, salt_text, digest_text = password_hash.split("$", 3)
        if algorithm != PASSWORD_HASH_ALGORITHM:
            return False
        iterations = int(iterations_text)
        salt = _base64url_decode(salt_text)
        expected_digest = _base64url_decode(digest_text)
    except (AttributeError, ValueError, TypeError):
        return False

    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(actual_digest, expected_digest)


def create_access_token(
    *,
    subject: str,
    email: str,
    role: str,
    auth_stage: str = "full",
    ttl_minutes: int | None = None,
    extra_claims: dict[str, Any] | None = None,
) -> tuple[str, datetime]:
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=ttl_minutes or settings.auth_access_token_ttl_minutes)
    header = {"alg": JWT_ALGORITHM, "typ": "JWT"}
    payload = {
        "sub": subject,
        "email": email,
        "role": role,
        "auth_stage": auth_stage,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    signing_input = ".".join(
        [
            _base64url_encode(_json_dumps(header)),
            _base64url_encode(_json_dumps(payload)),
        ]
    )
    signature = hmac.new(
        settings.auth_jwt_secret.encode("utf-8"),
        signing_input.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{signing_input}.{_base64url_encode(signature)}", expires_at


def create_two_factor_token(*, subject: str, email: str, role: str, challenge: str) -> tuple[str, datetime]:
    return create_access_token(
        subject=subject,
        email=email,
        role=role,
        auth_stage="totp_pending",
        ttl_minutes=settings.auth_totp_pending_token_ttl_minutes,
        extra_claims={"totp_challenge": challenge},
    )


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def refresh_token_expires_at() -> datetime:
    return datetime.now(UTC) + timedelta(days=settings.auth_refresh_token_ttl_days)


def refresh_cookie_max_age() -> int:
    return settings.auth_refresh_token_ttl_days * 24 * 60 * 60


def access_cookie_max_age() -> int:
    return settings.auth_access_token_ttl_minutes * 60


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        header_text, payload_text, signature_text = token.split(".", 2)
    except ValueError as exc:
        raise AuthTokenError("Malformed token.") from exc

    signing_input = f"{header_text}.{payload_text}"
    expected_signature = hmac.new(
        settings.auth_jwt_secret.encode("utf-8"),
        signing_input.encode("ascii"),
        hashlib.sha256,
    ).digest()
    try:
        actual_signature = _base64url_decode(signature_text)
        header = json.loads(_base64url_decode(header_text))
        payload = json.loads(_base64url_decode(payload_text))
    except (ValueError, json.JSONDecodeError) as exc:
        raise AuthTokenError("Malformed token.") from exc

    if not hmac.compare_digest(actual_signature, expected_signature):
        raise AuthTokenError("Invalid token signature.")
    if header.get("alg") != JWT_ALGORITHM or header.get("typ") != "JWT":
        raise AuthTokenError("Unsupported token header.")

    expires_at = payload.get("exp")
    if not isinstance(expires_at, int):
        raise AuthTokenError("Token expiry is missing.")
    if datetime.now(UTC).timestamp() >= expires_at:
        raise AuthTokenError("Token has expired.")
    if not payload.get("sub"):
        raise AuthTokenError("Token subject is missing.")

    return payload


def normalize_totp_code(code: str) -> str | None:
    normalized = "".join(char for char in code.strip() if char.isdigit())
    if len(normalized) != TOTP_DIGITS:
        return None
    return normalized


def generate_totp_secret() -> str:
    if _pyotp is not None:
        return normalize_totp_secret(_pyotp.random_base32(length=32))
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _base32_decode(secret: str) -> bytes:
    normalized = normalize_totp_secret(secret)
    padding = "=" * (-len(normalized) % 8)
    return base64.b32decode(f"{normalized}{padding}", casefold=True)


def _totp_counter(for_time: datetime) -> int:
    timestamp = for_time.replace(tzinfo=UTC).timestamp() if for_time.tzinfo is None else for_time.timestamp()
    return int(timestamp) // TOTP_INTERVAL_SECONDS


def _totp_code_for_counter(secret: str, counter: int) -> str:
    key = _base32_decode(secret)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10**TOTP_DIGITS)).zfill(TOTP_DIGITS)


def generate_totp_code(secret: str, *, for_time: datetime | None = None) -> str:
    return _totp_code_for_counter(secret, _totp_counter(for_time or datetime.now(UTC)))


def verify_totp_code(
    secret: str,
    code: str,
    *,
    for_time: datetime | None = None,
    valid_window: int | None = None,
) -> bool:
    normalized_code = normalize_totp_code(code)
    if normalized_code is None:
        return False

    verification_time = for_time or datetime.now(UTC)
    allowed_window = settings.auth_totp_valid_window_steps if valid_window is None else valid_window
    normalized_secret = normalize_totp_secret(secret)

    if _pyotp is not None:
        try:
            return bool(
                _pyotp.TOTP(
                    normalized_secret,
                    digits=TOTP_DIGITS,
                    interval=TOTP_INTERVAL_SECONDS,
                    digest=hashlib.sha1,
                ).verify(
                    normalized_code,
                    for_time=verification_time,
                    valid_window=allowed_window,
                )
            )
        except (TypeError, ValueError):
            return False

    counter = _totp_counter(verification_time)
    for offset in range(-allowed_window, allowed_window + 1):
        try:
            expected_code = _totp_code_for_counter(normalized_secret, counter + offset)
        except (ValueError, TypeError):
            return False
        if hmac.compare_digest(expected_code, normalized_code):
            return True
    return False


def build_totp_provisioning_uri(*, secret: str, account_name: str, issuer: str) -> str:
    normalized_secret = normalize_totp_secret(secret)
    issuer_name = issuer.strip()
    label_name = account_name.strip()
    if _pyotp is not None:
        return _pyotp.TOTP(
            normalized_secret,
            digits=TOTP_DIGITS,
            interval=TOTP_INTERVAL_SECONDS,
            digest=hashlib.sha1,
        ).provisioning_uri(name=label_name, issuer_name=issuer_name)

    label = quote(f"{issuer_name}:{label_name}")
    query = urlencode(
        {
            "secret": normalized_secret,
            "issuer": issuer_name,
            "algorithm": TOTP_ALGORITHM,
            "digits": str(TOTP_DIGITS),
            "period": str(TOTP_INTERVAL_SECONDS),
        }
    )
    return f"otpauth://totp/{label}?{query}"


def build_totp_qr_code_data_url(provisioning_uri: str) -> str:
    if _qrcode is None:
        raise TotpQrCodeError("TOTP QR code generation is unavailable.")

    image = _qrcode.make(provisioning_uri)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return f"data:image/png;base64,{base64.b64encode(buffer.getvalue()).decode('ascii')}"
