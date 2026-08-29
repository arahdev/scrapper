import os
import json
from datetime import UTC, datetime, timedelta
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.features.auth import security, service
from app.features.auth.dependencies import get_current_user
from app.features.auth.schemas import (
    AuthLoginRequest,
    AuthTokenResponse,
    AuthTotpVerifyRequest,
    AuthTwoFactorRequiredResponse,
    AuthUserResponse,
)


def _admin_user(
    *,
    user_id: UUID | None = None,
    totp_enabled: bool = False,
    totp_verified_at: datetime | None = None,
) -> AuthUserResponse:
    now = datetime.now(UTC)
    return AuthUserResponse(
        id=user_id or uuid4(),
        email="admin@example.com",
        display_name="Admin",
        role="admin",
        is_active=True,
        totp_enabled=totp_enabled,
        totp_verified_at=totp_verified_at,
        last_login_at=None,
        created_at=now,
        updated_at=now,
    )


def _totp_state(user: AuthUserResponse, *, encrypted_secret: str | None, enabled: bool) -> dict[str, object]:
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "totp_enabled": enabled,
        "totp_secret": encrypted_secret,
        "totp_verified_at": user.totp_verified_at,
    }


class TotpAuthTests(unittest.TestCase):
    def test_admin_login_without_totp_returns_setup_challenge_without_session(self) -> None:
        user = _admin_user(totp_enabled=False)

        with patch("app.features.auth.service.ensure_login_allowed"), patch(
            "app.features.auth.service.user_repository.get_user_by_email",
            return_value=(user, "hash"),
        ), patch("app.features.auth.service.verify_password", return_value=True), patch(
            "app.features.auth.service.reset_login_failures"
        ), patch("app.features.auth.service.auth_repository.create_refresh_token") as create_refresh_token:
            response = service.authenticate_user(
                AuthLoginRequest(email=user.email, password="correct-password"),
                client_ip="127.0.0.1",
            )

        self.assertIsInstance(response, AuthTwoFactorRequiredResponse)
        self.assertEqual(response.challenge, "setup")
        self.assertEqual(response.user.id, user.id)
        self.assertEqual(security.decode_access_token(response.two_factor_token)["auth_stage"], "totp_pending")
        create_refresh_token.assert_not_called()

    def test_admin_login_with_totp_returns_verify_challenge(self) -> None:
        user = _admin_user(totp_enabled=True, totp_verified_at=datetime.now(UTC))

        with patch("app.features.auth.service.ensure_login_allowed"), patch(
            "app.features.auth.service.user_repository.get_user_by_email",
            return_value=(user, "hash"),
        ), patch("app.features.auth.service.verify_password", return_value=True), patch(
            "app.features.auth.service.reset_login_failures"
        ):
            response = service.authenticate_user(
                AuthLoginRequest(email=user.email, password="correct-password"),
                client_ip="127.0.0.1",
            )

        self.assertIsInstance(response, AuthTwoFactorRequiredResponse)
        self.assertEqual(response.challenge, "verify")

    def test_setup_totp_first_time_generates_encrypted_secret_and_qr_code(self) -> None:
        user = _admin_user(totp_enabled=False)

        with patch(
            "app.features.auth.service.user_repository.get_user_totp_state",
            return_value=_totp_state(user, encrypted_secret=None, enabled=False),
        ), patch(
            "app.features.auth.service.build_totp_qr_code_data_url",
            return_value="data:image/png;base64,qr-code",
        ), patch("app.features.auth.service.user_repository.save_user_totp_secret") as save_secret:
            response = service.start_totp_setup(user)

        self.assertEqual(response.qr_code_data_url, "data:image/png;base64,qr-code")
        response_payload = response.model_dump()
        self.assertNotIn("manual_setup_key", response_payload)
        self.assertNotIn("provisioning_uri", response_payload)
        encrypted_secret = save_secret.call_args.args[1]
        decrypted_secret = security.decrypt_totp_secret(encrypted_secret)
        serialized_response = json.dumps(response_payload)
        self.assertTrue(encrypted_secret.startswith("totp-v2:"))
        self.assertNotEqual(encrypted_secret, decrypted_secret)
        self.assertNotIn(decrypted_secret, encrypted_secret)
        self.assertNotIn(decrypted_secret, serialized_response)
        self.assertNotIn(encrypted_secret, serialized_response)

    def test_setup_totp_does_not_decrypt_existing_pending_secret(self) -> None:
        user = _admin_user(totp_enabled=False)
        existing_secret = security.encrypt_totp_secret(security.generate_totp_secret())

        with patch(
            "app.features.auth.service.user_repository.get_user_totp_state",
            return_value=_totp_state(user, encrypted_secret=existing_secret, enabled=False),
        ), patch("app.features.auth.service.decrypt_totp_secret") as decrypt_secret, patch(
            "app.features.auth.service.build_totp_qr_code_data_url",
            return_value="data:image/png;base64,qr-code",
        ), patch("app.features.auth.service.user_repository.save_user_totp_secret") as save_secret:
            service.start_totp_setup(user)

        decrypt_secret.assert_not_called()
        encrypted_secret = save_secret.call_args.args[1]
        self.assertTrue(encrypted_secret.startswith("totp-v2:"))
        self.assertNotEqual(encrypted_secret, existing_secret)

    def test_verify_totp_setup_valid_code_enables_totp_and_issues_full_session(self) -> None:
        user = _admin_user(totp_enabled=False)
        enabled_user = _admin_user(user_id=user.id, totp_enabled=True, totp_verified_at=datetime.now(UTC))
        secret = security.generate_totp_secret()
        encrypted_secret = security.encrypt_totp_secret(secret)
        code = security.generate_totp_code(secret)

        with patch("app.features.auth.service.ensure_totp_allowed"), patch(
            "app.features.auth.service.user_repository.get_user_totp_state",
            return_value=_totp_state(user, encrypted_secret=encrypted_secret, enabled=False),
        ), patch("app.features.auth.service.reset_totp_failures") as reset_failures, patch(
            "app.features.auth.service.user_repository.activate_user_totp",
            return_value=enabled_user,
        ) as activate_totp, patch(
            "app.features.auth.service.auth_repository.revoke_refresh_tokens_for_user"
        ) as revoke_sessions, patch(
            "app.features.auth.service.user_repository.update_last_login_at",
            return_value=enabled_user,
        ), patch(
            "app.features.auth.service.auth_repository.create_refresh_token",
            return_value=uuid4(),
        ):
            response = service.verify_totp_setup(
                user,
                AuthTotpVerifyRequest(code=code),
                client_ip="127.0.0.1",
            )

        self.assertIsInstance(response, AuthTokenResponse)
        self.assertTrue(security.decode_access_token(response.access_token)["totp_verified"])
        activate_totp.assert_called_once_with(user.id)
        revoke_sessions.assert_called_once_with(user.id)
        reset_failures.assert_called_once_with(user.id, "127.0.0.1")

    def test_verify_totp_setup_wrong_code_records_failure(self) -> None:
        user = _admin_user(totp_enabled=False)
        secret = security.generate_totp_secret()
        encrypted_secret = security.encrypt_totp_secret(secret)
        valid_code = security.generate_totp_code(secret)
        wrong_code = "000000" if valid_code != "000000" else "111111"

        with patch("app.features.auth.service.ensure_totp_allowed"), patch(
            "app.features.auth.service.user_repository.get_user_totp_state",
            return_value=_totp_state(user, encrypted_secret=encrypted_secret, enabled=False),
        ), patch("app.features.auth.service.record_totp_failure", return_value=None) as record_failure:
            with self.assertRaises(HTTPException) as context:
                service.verify_totp_setup(
                    user,
                    AuthTotpVerifyRequest(code=wrong_code),
                    client_ip="127.0.0.1",
                )

        self.assertEqual(context.exception.status_code, 401)
        record_failure.assert_called_once_with(user.id, "127.0.0.1")

    def test_verify_totp_login_valid_code_issues_full_session(self) -> None:
        user = _admin_user(totp_enabled=True, totp_verified_at=datetime.now(UTC))
        secret = security.generate_totp_secret()
        encrypted_secret = security.encrypt_totp_secret(secret)
        code = security.generate_totp_code(secret)

        with patch("app.features.auth.service.ensure_totp_allowed"), patch(
            "app.features.auth.service.user_repository.get_user_totp_state",
            return_value=_totp_state(user, encrypted_secret=encrypted_secret, enabled=True),
        ), patch("app.features.auth.service.reset_totp_failures"), patch(
            "app.features.auth.service.user_repository.update_last_login_at",
            return_value=user,
        ), patch(
            "app.features.auth.service.auth_repository.create_refresh_token",
            return_value=uuid4(),
        ):
            response = service.verify_totp_login(
                user,
                AuthTotpVerifyRequest(code=code),
                client_ip="127.0.0.1",
            )

        self.assertIsInstance(response, AuthTokenResponse)
        self.assertTrue(security.decode_access_token(response.access_token)["totp_verified"])

    def test_verify_totp_login_expired_code_is_rejected(self) -> None:
        user = _admin_user(totp_enabled=True, totp_verified_at=datetime.now(UTC))
        secret = security.generate_totp_secret()
        encrypted_secret = security.encrypt_totp_secret(secret)
        expired_code = security.generate_totp_code(
            secret,
            for_time=datetime.now(UTC) - timedelta(minutes=5),
        )

        with patch("app.features.auth.service.ensure_totp_allowed"), patch(
            "app.features.auth.service.user_repository.get_user_totp_state",
            return_value=_totp_state(user, encrypted_secret=encrypted_secret, enabled=True),
        ), patch("app.features.auth.service.record_totp_failure", return_value=None) as record_failure:
            with self.assertRaises(HTTPException) as context:
                service.verify_totp_login(
                    user,
                    AuthTotpVerifyRequest(code=expired_code),
                    client_ip="127.0.0.1",
                )

        self.assertEqual(context.exception.status_code, 401)
        record_failure.assert_called_once_with(user.id, "127.0.0.1")

    def test_pending_totp_token_cannot_bypass_current_user_dependency(self) -> None:
        token, _ = security.create_two_factor_token(
            subject=str(uuid4()),
            email="admin@example.com",
            role="admin",
            challenge="verify",
        )
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

        with patch("app.features.auth.dependencies.get_user_for_subject") as get_subject:
            with self.assertRaises(HTTPException) as context:
                get_current_user(credentials=credentials, access_token_cookie=None)

        self.assertEqual(context.exception.status_code, 401)
        get_subject.assert_not_called()

    def test_admin_totp_enabled_rejects_full_token_without_totp_claim(self) -> None:
        user = _admin_user(totp_enabled=True, totp_verified_at=datetime.now(UTC))
        token, _ = security.create_access_token(
            subject=str(user.id),
            email=user.email,
            role=user.role,
        )
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

        with patch("app.features.auth.dependencies.get_user_for_subject", return_value=user):
            with self.assertRaises(HTTPException) as context:
                get_current_user(credentials=credentials, access_token_cookie=None)

        self.assertEqual(context.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
