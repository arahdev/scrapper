from __future__ import annotations

from datetime import UTC, datetime
from dataclasses import dataclass
import json
import re
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError, URLError
from uuid import UUID

from fastapi import HTTPException, status

from app.config import settings
from app.repositories import user_repository
from app.features.auth import repository as auth_repository
from app.features.auth.schemas import (
    AuthBootstrapRequest,
    AuthLoginResponse,
    AuthLoginRequest,
    AuthRefreshRequest,
    AuthTokenResponse,
    AuthTotpSetupResponse,
    AuthTotpVerifyRequest,
    AuthTwoFactorRequiredResponse,
    AuthUserResponse,
    GoogleLoginRequest,
)
from app.features.auth.security import (
    TotpQrCodeError,
    TotpSecretError,
    build_totp_qr_code_data_url,
    build_totp_provisioning_uri,
    create_access_token,
    create_two_factor_token,
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_refresh_token,
    generate_totp_secret,
    hash_password,
    hash_refresh_token,
    refresh_token_expires_at,
    verify_totp_code,
    verify_password,
)
from app.features.auth.login_throttle import (
    ensure_login_allowed,
    record_login_failure,
    reset_login_failures,
)
from app.features.auth.totp_throttle import (
    ensure_totp_allowed,
    record_totp_failure,
    reset_totp_failures,
)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    name: str | None
    picture_url: str | None


def normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if not EMAIL_PATTERN.match(normalized):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Email tidak valid.",
        )
    return normalized


def validate_password_strength(password: str) -> None:
    if len(password) < 12:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password minimal 12 karakter.",
        )
    if not any(char.isalpha() for char in password) or not any(char.isdigit() for char in password):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password harus berisi huruf dan angka.",
        )


def _requires_admin_totp(user: AuthUserResponse) -> bool:
    return user.role.strip().lower() == "admin"


def _issue_session(user: AuthUserResponse, *, totp_verified: bool | None = None) -> tuple[AuthTokenResponse, UUID]:
    is_totp_verified = bool(totp_verified) if totp_verified is not None else not _requires_admin_totp(user)
    access_token, expires_at = create_access_token(
        subject=str(user.id),
        email=user.email,
        role=user.role,
        extra_claims={"totp_verified": is_totp_verified},
    )
    refresh_token = generate_refresh_token()
    refresh_expires_at = refresh_token_expires_at()
    refresh_token_id = auth_repository.create_refresh_token(
        user_id=user.id,
        token_hash=hash_refresh_token(refresh_token),
        expires_at=refresh_expires_at,
        totp_verified=is_totp_verified,
    )
    return (
        AuthTokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
            refresh_expires_at=refresh_expires_at,
            user=user,
        ),
        refresh_token_id,
    )


def _issue_two_factor_challenge(
    user: AuthUserResponse,
    *,
    challenge: str,
) -> AuthTwoFactorRequiredResponse:
    two_factor_token, expires_at = create_two_factor_token(
        subject=str(user.id),
        email=user.email,
        role=user.role,
        challenge=challenge,
    )
    return AuthTwoFactorRequiredResponse(
        challenge=challenge,
        two_factor_token=two_factor_token,
        expires_at=expires_at,
        user=user,
    )


def bootstrap_admin(payload: AuthBootstrapRequest) -> AuthTokenResponse:
    if user_repository.count_users() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bootstrap sudah tidak tersedia karena user sudah ada.",
        )

    email = normalize_email(payload.email)
    validate_password_strength(payload.password)
    user = user_repository.create_user(
        email=email,
        password_hash=hash_password(payload.password),
        display_name=(payload.display_name or "").strip() or None,
        role="admin",
    )
    response, _ = _issue_session(user)
    return response


def _invalid_login_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Email atau password salah.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def authenticate_user(payload: AuthLoginRequest, *, client_ip: str | None = None) -> AuthLoginResponse:
    ensure_login_allowed(payload.email, client_ip)
    email = normalize_email(payload.email)
    user_record = user_repository.get_user_by_email(email)
    if not user_record:
        locked_until = record_login_failure(email, client_ip)
        if locked_until:
            from app.features.auth.login_throttle import _lockout_exception

            raise _lockout_exception(locked_until)
        raise _invalid_login_exception()

    user, password_hash = user_record
    if not user.is_active or not verify_password(payload.password, password_hash):
        locked_until = record_login_failure(email, client_ip)
        if locked_until:
            from app.features.auth.login_throttle import _lockout_exception

            raise _lockout_exception(locked_until)
        raise _invalid_login_exception()

    reset_login_failures(email, client_ip)
    if _requires_admin_totp(user):
        challenge = "verify" if user.totp_enabled else "setup"
        return _issue_two_factor_challenge(user, challenge=challenge)

    user = user_repository.update_last_login_at(user.id) or user
    response, _ = _issue_session(user)
    return response


def authenticate_google_user(payload: GoogleLoginRequest) -> AuthTokenResponse:
    identity = verify_google_id_token(payload.credential)
    user = user_repository.upsert_google_user(
        google_sub=identity.sub,
        email=identity.email,
        display_name=identity.name,
        picture_url=identity.picture_url,
    )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User tidak aktif.",
        )
    response, _ = _issue_session(user)
    return response


def _invalid_totp_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Kode OTP salah atau sudah kedaluwarsa.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _ensure_totp_admin(user: AuthUserResponse) -> None:
    if not _requires_admin_totp(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="2FA hanya diterapkan untuk dashboard operasional admin.",
        )


def _load_totp_state(user: AuthUserResponse) -> dict[str, object]:
    state = user_repository.get_user_totp_state(user.id)
    if state is None or not state["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User tidak aktif atau tidak ditemukan.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return state


def _decrypt_totp_secret_or_error(encrypted_secret: str) -> str:
    try:
        return decrypt_totp_secret(encrypted_secret)
    except TotpSecretError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Konfigurasi 2FA tidak dapat dibaca.",
        ) from exc


def _build_totp_qr_code_or_error(provisioning_uri: str) -> str:
    try:
        return build_totp_qr_code_data_url(provisioning_uri)
    except TotpQrCodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="QR Authenticator tidak dapat dibuat.",
        ) from exc


def _record_invalid_totp(user: AuthUserResponse, client_ip: str | None) -> None:
    locked_until = record_totp_failure(user.id, client_ip)
    if locked_until:
        from app.features.auth.totp_throttle import _totp_lockout_exception

        raise _totp_lockout_exception(locked_until)
    raise _invalid_totp_exception()


def start_totp_setup(user: AuthUserResponse) -> AuthTotpSetupResponse:
    _ensure_totp_admin(user)
    state = _load_totp_state(user)
    if state["totp_enabled"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Authenticator sudah aktif untuk user ini.",
        )

    secret = generate_totp_secret()
    user_repository.save_user_totp_secret(user.id, encrypt_totp_secret(secret))

    issuer = settings.auth_totp_issuer.strip()
    account_name = user.email
    provisioning_uri = build_totp_provisioning_uri(
        secret=secret,
        account_name=account_name,
        issuer=issuer,
    )
    return AuthTotpSetupResponse(
        qr_code_data_url=_build_totp_qr_code_or_error(provisioning_uri),
        issuer=issuer,
        account_name=account_name,
    )


def verify_totp_setup(
    user: AuthUserResponse,
    payload: AuthTotpVerifyRequest,
    *,
    client_ip: str | None = None,
) -> AuthTokenResponse:
    _ensure_totp_admin(user)
    ensure_totp_allowed(user.id, client_ip)
    state = _load_totp_state(user)
    if state["totp_enabled"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Authenticator sudah aktif untuk user ini.",
        )

    encrypted_secret = state.get("totp_secret")
    if not isinstance(encrypted_secret, str) or not encrypted_secret.strip():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Setup Authenticator belum dimulai.",
        )

    secret = _decrypt_totp_secret_or_error(encrypted_secret)
    if not verify_totp_code(secret, payload.code):
        _record_invalid_totp(user, client_ip)

    reset_totp_failures(user.id, client_ip)
    activated_user = user_repository.activate_user_totp(user.id)
    if activated_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User tidak ditemukan.")
    auth_repository.revoke_refresh_tokens_for_user(user.id)
    activated_user = user_repository.update_last_login_at(user.id) or activated_user
    response, _ = _issue_session(activated_user, totp_verified=True)
    return response


def verify_totp_login(
    user: AuthUserResponse,
    payload: AuthTotpVerifyRequest,
    *,
    client_ip: str | None = None,
) -> AuthTokenResponse:
    _ensure_totp_admin(user)
    ensure_totp_allowed(user.id, client_ip)
    state = _load_totp_state(user)
    if not state["totp_enabled"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Setup Authenticator wajib diselesaikan terlebih dahulu.",
        )

    encrypted_secret = state.get("totp_secret")
    if not isinstance(encrypted_secret, str) or not encrypted_secret.strip():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Konfigurasi 2FA belum lengkap.",
        )

    secret = _decrypt_totp_secret_or_error(encrypted_secret)
    if not verify_totp_code(secret, payload.code):
        _record_invalid_totp(user, client_ip)

    reset_totp_failures(user.id, client_ip)
    verified_user = user_repository.update_last_login_at(user.id) or user
    response, _ = _issue_session(verified_user, totp_verified=True)
    return response


def verify_google_id_token(id_token: str) -> GoogleIdentity:
    client_id = settings.google_oauth_client_id.strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GOOGLE_OAUTH_CLIENT_ID belum dikonfigurasi.",
        )

    tokeninfo_url = "https://oauth2.googleapis.com/tokeninfo?" + urlencode({"id_token": id_token})
    try:
        with urlopen(tokeninfo_url, timeout=settings.google_tokeninfo_timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google credential tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Verifikasi Google credential gagal.",
        ) from exc

    audience = str(payload.get("aud") or "")
    email_verified = payload.get("email_verified")
    if audience != client_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Audience Google credential tidak sesuai.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if email_verified not in (True, "true", "True", "1", 1):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email Google belum terverifikasi.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    google_sub = str(payload.get("sub") or "").strip()
    email = normalize_email(str(payload.get("email") or ""))
    if not google_sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google credential tidak memiliki subject.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return GoogleIdentity(
        sub=google_sub,
        email=email,
        name=str(payload.get("name") or "").strip() or None,
        picture_url=str(payload.get("picture") or "").strip() or None,
    )


def refresh_auth_session(
    payload: AuthRefreshRequest | None,
    *,
    refresh_token_from_cookie: str | None = None,
) -> AuthTokenResponse:
    refresh_token = (payload.refresh_token if payload else None) or refresh_token_from_cookie
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_hash = hash_refresh_token(refresh_token)
    token_record = auth_repository.get_refresh_token(token_hash)
    if token_record is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if token_record["revoked_at"] is not None or token_record["expires_at"] <= datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_user_for_subject(str(token_record["user_id"]))
    session_totp_verified = bool(token_record.get("totp_verified"))
    if _requires_admin_totp(user) and user.totp_enabled and not session_totp_verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Verifikasi 2FA wajib diselesaikan sebelum memperbarui session.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    response, replacement_token_id = _issue_session(user, totp_verified=session_totp_verified)
    auth_repository.replace_refresh_token(
        token_id=token_record["id"],
        replacement_token_id=replacement_token_id,
    )
    return response


def revoke_refresh_token(refresh_token: str | None) -> None:
    if not refresh_token:
        return
    auth_repository.revoke_refresh_token(hash_refresh_token(refresh_token))


def get_user_for_subject(subject: str) -> AuthUserResponse:
    try:
        user_id = UUID(subject)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = user_repository.get_user_by_id(user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User tidak aktif atau tidak ditemukan.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
