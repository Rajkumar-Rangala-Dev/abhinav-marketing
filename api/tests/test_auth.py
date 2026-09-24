"""Authentication: registration, login, token rotation, roles, password reset."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_token
from app.models import Cart, PasswordResetToken, RefreshToken, User, UserRole
from app.routers.auth import REFRESH_COOKIE_NAME

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"


def auth_header(user: User) -> dict[str, str]:
    token, _ = create_access_token(user_id=user.id, role=str(user.role), email=user.email)
    return {"Authorization": f"Bearer {token}"}


class TestRegistration:
    def test_creates_account_and_returns_tokens(self, client: TestClient, db: Session) -> None:
        response = client.post(
            REGISTER,
            json={
                "email": "Priya@Example.com",
                "password": "Mushroom@2026",
                "name": "  Priya   Sharma ",
                "phone": "9876543210",
            },
        )

        assert response.status_code == 201
        body = response.json()
        assert body["access_token"]
        assert body["refresh_token"]
        assert body["token_type"] == "bearer"
        assert body["expires_in"] == 30 * 60

        user = body["user"]
        assert user["email"] == "priya@example.com"   # normalised to lower case
        assert user["name"] == "Priya Sharma"          # whitespace collapsed
        assert user["phone"] == "+919876543210"        # stored in E.164
        assert user["role"] == "customer"
        assert "password" not in response.text.lower() or "password_hash" not in response.text

    def test_creates_a_cart_for_the_new_customer(self, client: TestClient, db: Session) -> None:
        client.post(
            REGISTER,
            json={"email": "cart@example.com", "password": "Mushroom@2026", "name": "Cart Owner"},
        )

        user = db.scalar(select(User).where(User.email == "cart@example.com"))
        assert user is not None
        assert db.scalar(select(Cart).where(Cart.user_id == user.id)) is not None

    def test_sets_httponly_refresh_cookie(self, client: TestClient) -> None:
        response = client.post(
            REGISTER,
            json={"email": "cookie@example.com", "password": "Mushroom@2026", "name": "Cookie"},
        )

        cookie_header = response.headers.get("set-cookie", "")
        assert REFRESH_COOKIE_NAME in cookie_header
        assert "HttpOnly" in cookie_header

    def test_rejects_duplicate_email(self, client: TestClient, customer: User) -> None:
        response = client.post(
            REGISTER,
            json={"email": customer.email, "password": "Mushroom@2026", "name": "Impostor"},
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "email_taken"

    def test_duplicate_check_is_case_insensitive(
        self, client: TestClient, customer: User
    ) -> None:
        response = client.post(
            REGISTER,
            json={"email": customer.email.upper(), "password": "Mushroom@2026", "name": "Dup"},
        )

        assert response.status_code == 409

    def test_rejects_weak_password(self, client: TestClient) -> None:
        response = client.post(
            REGISTER,
            json={"email": "weak@example.com", "password": "alllettersnodigits", "name": "Weak"},
        )

        assert response.status_code == 422
        assert "letter and one number" in response.text

    def test_rejects_short_password(self, client: TestClient) -> None:
        response = client.post(
            REGISTER, json={"email": "short@example.com", "password": "Ab1", "name": "Short"}
        )

        assert response.status_code == 422

    def test_rejects_invalid_email(self, client: TestClient) -> None:
        response = client.post(
            REGISTER, json={"email": "not-an-email", "password": "Mushroom@2026", "name": "Nope"}
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"

    def test_rejects_invalid_indian_mobile_number(self, client: TestClient) -> None:
        response = client.post(
            REGISTER,
            json={
                "email": "badphone@example.com",
                "password": "Mushroom@2026",
                "name": "Bad Phone",
                "phone": "12345",
            },
        )

        assert response.status_code == 422

    def test_accepts_phone_with_country_code_and_spaces(self, client: TestClient) -> None:
        response = client.post(
            REGISTER,
            json={
                "email": "goodphone@example.com",
                "password": "Mushroom@2026",
                "name": "Good Phone",
                "phone": "+91 98765 43210",
            },
        )

        assert response.status_code == 201
        assert response.json()["user"]["phone"] == "+919876543210"


class TestLogin:
    def test_succeeds_with_correct_credentials(
        self, client: TestClient, customer: User
    ) -> None:
        response = client.post(
            LOGIN, json={"email": customer.email, "password": "Customer@123"}
        )

        assert response.status_code == 200
        assert response.json()["user"]["id"] == customer.id

    def test_email_is_case_insensitive(self, client: TestClient, customer: User) -> None:
        response = client.post(
            LOGIN, json={"email": customer.email.upper(), "password": "Customer@123"}
        )

        assert response.status_code == 200

    def test_records_last_login(self, client: TestClient, customer: User, db: Session) -> None:
        assert customer.last_login_at is None

        client.post(LOGIN, json={"email": customer.email, "password": "Customer@123"})

        db.refresh(customer)
        assert customer.last_login_at is not None

    def test_rejects_wrong_password(self, client: TestClient, customer: User) -> None:
        response = client.post(LOGIN, json={"email": customer.email, "password": "WrongPass1"})

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_credentials"

    def test_unknown_email_gives_the_same_error_as_wrong_password(
        self, client: TestClient
    ) -> None:
        response = client.post(
            LOGIN, json={"email": "nobody@example.com", "password": "Whatever1"}
        )

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_credentials"

    def test_rejects_deactivated_account(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        customer.is_active = False
        db.flush()

        response = client.post(LOGIN, json={"email": customer.email, "password": "Customer@123"})

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "account_disabled"


class TestCurrentUser:
    def test_returns_the_signed_in_user(self, client: TestClient, customer: User) -> None:
        response = client.get(ME, headers=auth_header(customer))

        assert response.status_code == 200
        assert response.json()["email"] == customer.email

    def test_requires_a_token(self, client: TestClient) -> None:
        response = client.get(ME)

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "not_authenticated"

    def test_rejects_a_garbage_token(self, client: TestClient) -> None:
        response = client.get(ME, headers={"Authorization": "Bearer not.a.jwt"})

        assert response.status_code == 401

    def test_rejects_an_expired_token(self, client: TestClient, customer: User) -> None:
        token, _ = create_access_token(
            user_id=customer.id,
            role=str(customer.role),
            email=customer.email,
            expires_delta=timedelta(minutes=-5),
        )

        response = client.get(ME, headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 401

    def test_rejects_a_token_for_a_deactivated_account(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        headers = auth_header(customer)
        customer.is_active = False
        db.flush()

        response = client.get(ME, headers=headers)

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "account_disabled"

    def test_updates_name_and_phone(self, client: TestClient, customer: User) -> None:
        response = client.patch(
            ME,
            headers=auth_header(customer),
            json={"name": "Renamed Customer", "phone": "8888888888"},
        )

        assert response.status_code == 200
        assert response.json()["name"] == "Renamed Customer"
        assert response.json()["phone"] == "+918888888888"


class TestRefreshRotation:
    def _login(self, client: TestClient, customer: User) -> str:
        response = client.post(
            LOGIN, json={"email": customer.email, "password": "Customer@123"}
        )
        return response.json()["refresh_token"]

    def test_returns_a_new_pair(self, client: TestClient, customer: User) -> None:
        refresh_token = self._login(client, customer)

        response = client.post(REFRESH, json={"refresh_token": refresh_token})

        assert response.status_code == 200
        body = response.json()
        assert body["access_token"]
        assert body["refresh_token"] != refresh_token   # rotated

    def test_works_from_the_cookie_alone(self, client: TestClient, customer: User) -> None:
        self._login(client, customer)  # TestClient keeps the cookie jar

        response = client.post(REFRESH)

        assert response.status_code == 200

    def test_old_token_stops_working_after_rotation(
        self, client: TestClient, customer: User
    ) -> None:
        first = self._login(client, customer)
        client.post(REFRESH, json={"refresh_token": first})

        response = client.post(REFRESH, json={"refresh_token": first})

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "refresh_token_reused"

    def test_reuse_revokes_every_session(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        first = self._login(client, customer)
        second = client.post(REFRESH, json={"refresh_token": first}).json()["refresh_token"]

        # Replaying the already-rotated token looks like theft.
        client.post(REFRESH, json={"refresh_token": first})

        # ...so even the legitimately issued newer token is dead.
        response = client.post(REFRESH, json={"refresh_token": second})
        assert response.status_code == 401

        active = db.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == customer.id, RefreshToken.revoked_at.is_(None)
            )
        ).all()
        assert active == []

    def test_rejects_unknown_token(self, client: TestClient) -> None:
        response = client.post(REFRESH, json={"refresh_token": "totally-made-up"})

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_refresh"

    def test_rejects_expired_token(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        refresh_token = self._login(client, customer)
        record = db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token))
        )
        assert record is not None
        record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.flush()

        response = client.post(REFRESH, json={"refresh_token": refresh_token})

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "refresh_expired"

    def test_missing_token_is_reported_clearly(self, client: TestClient) -> None:
        response = client.post(REFRESH)

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "missing_refresh_token"

    def test_access_token_cannot_be_used_as_a_refresh_token(
        self, client: TestClient, customer: User
    ) -> None:
        access = client.post(
            LOGIN, json={"email": customer.email, "password": "Customer@123"}
        ).json()["access_token"]

        response = client.post(REFRESH, json={"refresh_token": access})

        assert response.status_code == 401


class TestLogout:
    def test_revokes_the_refresh_token(self, client: TestClient, customer: User) -> None:
        refresh_token = client.post(
            LOGIN, json={"email": customer.email, "password": "Customer@123"}
        ).json()["refresh_token"]

        assert client.post(LOGOUT, json={"refresh_token": refresh_token}).status_code == 200

        assert client.post(REFRESH, json={"refresh_token": refresh_token}).status_code == 401

    def test_succeeds_even_without_a_session(self, client: TestClient) -> None:
        assert client.post(LOGOUT).status_code == 200

    def test_logout_all_ends_every_session(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        client.post(LOGIN, json={"email": customer.email, "password": "Customer@123"})
        client.post(LOGIN, json={"email": customer.email, "password": "Customer@123"})

        response = client.post("/api/v1/auth/logout-all", headers=auth_header(customer))

        assert response.status_code == 200
        active = db.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == customer.id, RefreshToken.revoked_at.is_(None)
            )
        ).all()
        assert active == []


class TestRoles:
    def test_admin_dependency_rejects_customers(
        self, client: TestClient, customer: User
    ) -> None:
        # /admin/settings is the thinnest admin-guarded route.
        response = client.get("/api/v1/admin/settings", headers=auth_header(customer))

        assert response.status_code in {403, 404}
        if response.status_code == 403:
            assert response.json()["error"]["code"] == "admin_required"

    def test_admin_role_is_reflected_in_me(self, client: TestClient, admin_user: User) -> None:
        response = client.get(ME, headers=auth_header(admin_user))

        assert response.status_code == 200
        assert response.json()["role"] == "admin"

    def test_role_claim_alone_does_not_grant_admin(
        self, client: TestClient, customer: User
    ) -> None:
        """The token claim is a hint; authorisation reads the database row."""
        forged, _ = create_access_token(
            user_id=customer.id, role=UserRole.ADMIN.value, email=customer.email
        )

        response = client.get(
            "/api/v1/admin/settings", headers={"Authorization": f"Bearer {forged}"}
        )

        assert response.status_code in {403, 404}


class TestChangePassword:
    def test_changes_the_password(self, client: TestClient, customer: User) -> None:
        response = client.post(
            "/api/v1/auth/change-password",
            headers=auth_header(customer),
            json={"current_password": "Customer@123", "new_password": "BrandNew@2026"},
        )

        assert response.status_code == 200

        with_new = client.post(
            LOGIN, json={"email": customer.email, "password": "BrandNew@2026"}
        )
        with_old = client.post(
            LOGIN, json={"email": customer.email, "password": "Customer@123"}
        )
        assert with_new.status_code == 200
        assert with_old.status_code == 401

    def test_rejects_wrong_current_password(self, client: TestClient, customer: User) -> None:
        response = client.post(
            "/api/v1/auth/change-password",
            headers=auth_header(customer),
            json={"current_password": "NotMyPassword1", "new_password": "BrandNew@2026"},
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "incorrect_password"

    def test_rejects_reusing_the_same_password(self, client: TestClient, customer: User) -> None:
        response = client.post(
            "/api/v1/auth/change-password",
            headers=auth_header(customer),
            json={"current_password": "Customer@123", "new_password": "Customer@123"},
        )

        assert response.status_code == 422

    def test_ends_other_sessions(self, client: TestClient, customer: User) -> None:
        old_refresh = client.post(
            LOGIN, json={"email": customer.email, "password": "Customer@123"}
        ).json()["refresh_token"]

        client.post(
            "/api/v1/auth/change-password",
            headers=auth_header(customer),
            json={"current_password": "Customer@123", "new_password": "BrandNew@2026"},
        )

        assert client.post(REFRESH, json={"refresh_token": old_refresh}).status_code == 401


class TestPasswordReset:
    def _request_reset(self, client: TestClient, email: str) -> None:
        response = client.post("/api/v1/auth/forgot-password", json={"email": email})
        assert response.status_code == 200

    def _token_for(self, db: Session, user: User) -> str:
        """Reset tokens are stored hashed, so tests mint a known one directly."""
        from app.services.auth_service import create_password_reset_token

        result = create_password_reset_token(db, user.email)
        assert result is not None
        return result[1]

    def test_reports_success_for_unknown_email(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/auth/forgot-password", json={"email": "ghost@example.com"}
        )

        assert response.status_code == 200
        assert "if an account exists" in response.json()["message"].lower()

    def test_creates_a_token_for_a_real_account(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        self._request_reset(client, customer.email)

        tokens = db.scalars(
            select(PasswordResetToken).where(PasswordResetToken.user_id == customer.id)
        ).all()
        assert len(tokens) == 1

    def test_requesting_again_invalidates_the_previous_link(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        first = self._token_for(db, customer)
        second = self._token_for(db, customer)

        assert (
            client.post(
                "/api/v1/auth/reset-password",
                json={"token": first, "new_password": "Fresh@2026pass"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/auth/reset-password",
                json={"token": second, "new_password": "Fresh@2026pass"},
            ).status_code
            == 200
        )

    def test_resets_the_password(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        token = self._token_for(db, customer)

        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": "Fresh@2026pass"},
        )

        assert response.status_code == 200
        assert (
            client.post(
                LOGIN, json={"email": customer.email, "password": "Fresh@2026pass"}
            ).status_code
            == 200
        )

    def test_token_is_single_use(self, client: TestClient, customer: User, db: Session) -> None:
        token = self._token_for(db, customer)
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": "Fresh@2026pass"},
        )

        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": "Another@2026pass"},
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "reset_token_used"

    def test_rejects_expired_token(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        token = self._token_for(db, customer)
        record = db.scalar(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == hash_token(token)
            )
        )
        assert record is not None
        record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.flush()

        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": "Fresh@2026pass"},
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "reset_token_expired"

    def test_rejects_unknown_token(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": "made-up-token-value", "new_password": "Fresh@2026pass"},
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_reset_token"

    def test_rejects_weak_new_password(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        token = self._token_for(db, customer)

        response = client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": "onlyletters"},
        )

        assert response.status_code == 422

    def test_reset_ends_all_sessions(
        self, client: TestClient, customer: User, db: Session
    ) -> None:
        refresh_token = client.post(
            LOGIN, json={"email": customer.email, "password": "Customer@123"}
        ).json()["refresh_token"]
        token = self._token_for(db, customer)

        client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": "Fresh@2026pass"},
        )

        assert client.post(REFRESH, json={"refresh_token": refresh_token}).status_code == 401
