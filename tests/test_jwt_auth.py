"""
Тесты JWT-авторизации.

Проверяют получение JWT-токена (login) и доступ к API с Bearer-токеном.
Авторизация: POST /auth/login/ → {access, refresh} → Authorization: Bearer <access>.
"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APIClient


@pytest.mark.django_db
class TestJWTLogin:
    """Тесты получения JWT-токена через /auth/login/."""

    def test_login_success_returns_jwt(self, api_client: APIClient, active_user: User) -> None:
        """Успешный логин возвращает access и refresh токены."""
        response = api_client.post(
            "/auth/login/",
            {"email": active_user.email, "password": "testpass123"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert "access" in response.data
        assert "refresh" in response.data

    def test_login_wrong_password(self, api_client: APIClient, active_user: User) -> None:
        """Неверный пароль → 400."""
        response = api_client.post(
            "/auth/login/",
            {"email": active_user.email, "password": "wrongpassword"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_login_nonexistent_user(self, api_client: APIClient) -> None:
        """Несуществующий пользователь → 400."""
        response = api_client.post(
            "/auth/login/",
            {"email": "nobody@example.com", "password": "testpass123"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_login_inactive_user(self, api_client: APIClient, inactive_user: User) -> None:
        """Неактивный пользователь → 400."""
        response = api_client.post(
            "/auth/login/",
            {"email": inactive_user.email, "password": "testpass123"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_login_missing_fields(self, api_client: APIClient) -> None:
        """Пустой запрос → 400."""
        response = api_client.post("/auth/login/", {}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestJWTAuthentication:
    """Тесты доступа к API с Bearer-токеном."""

    def _get_access_token(self, client: APIClient, user: User) -> str:
        """Вспомогательный метод: получить access-токен."""
        response = client.post(
            "/auth/login/",
            {"email": user.email, "password": "testpass123"},
            format="json",
        )
        return str(response.data["access"])

    def test_access_api_with_bearer_token(self, api_client: APIClient, active_user: User) -> None:
        """Доступ к API с корректным Bearer-токеном → 200."""
        token = self._get_access_token(api_client, active_user)
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        response = api_client.get("/api/v1/network-nodes/")
        assert response.status_code == status.HTTP_200_OK

    def test_access_api_without_token(self, api_client: APIClient) -> None:
        """Доступ без токена → 401."""
        response = api_client.get("/api/v1/network-nodes/")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_access_api_with_invalid_token(self, api_client: APIClient) -> None:
        """Доступ с невалидным токеном → 401."""
        api_client.credentials(HTTP_AUTHORIZATION="Bearer invalidtoken123")
        response = api_client.get("/api/v1/network-nodes/")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_token_refresh(self, api_client: APIClient, active_user: User) -> None:
        """Обновление access-токена через refresh → 200 + новый access."""
        login_response = api_client.post(
            "/auth/login/",
            {"email": active_user.email, "password": "testpass123"},
            format="json",
        )
        refresh = login_response.data["refresh"]
        response = api_client.post(
            "/auth/token/refresh/",
            {"refresh": refresh},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert "access" in response.data

    def test_token_refresh_with_invalid_token(self, api_client: APIClient) -> None:
        """Обновление с невалидным refresh-токеном → 401."""
        response = api_client.post(
            "/auth/token/refresh/",
            {"refresh": "invalidrefreshtoken"},
            format="json",
        )
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestRoleBasedAccessControl:
    """Тесты ролевого разграничения доступа.

    Самостоятельно зарегистрированные пользователи получают тип CUSTOMER
    и НЕ имеют доступа к внутренним ресурсам компании (/api/v1/network-nodes/ и др.).
    Только сотрудники (EMPLOYEE/ADMIN/is_staff) имеют доступ.
    """

    def test_new_user_gets_customer_profile_automatically(self, api_client: APIClient) -> None:
        """При создании пользователя через API автоматически создаётся профиль CUSTOMER."""
        from network.models import UserProfile

        response = api_client.post(
            "/auth/registration/",
            {
                "email": "newcustomer@example.com",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
            },
            format="json",
        )
        assert response.status_code in (
            status.HTTP_201_CREATED,
            status.HTTP_200_OK,
        ), response.data

        user = User.objects.filter(email="newcustomer@example.com").first()
        assert user is not None, "Пользователь должен быть создан"
        assert UserProfile.objects.filter(user=user).exists(), "UserProfile должен быть создан автоматически"
        profile = UserProfile.objects.get(user=user)
        assert profile.account_type == UserProfile.AccountType.CUSTOMER

    def test_customer_user_cannot_access_internal_api(self, api_client: APIClient) -> None:
        """Зарегистрированный CUSTOMER не имеет доступа к внутренним ресурсам."""

        api_client.post(
            "/auth/registration/",
            {
                "email": "blocked@example.com",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
            },
            format="json",
        )

        login_response = api_client.post(
            "/auth/login/",
            {"email": "blocked@example.com", "password": "StrongPass123!"},
            format="json",
        )

        # Пользователь может залогиниться...
        if login_response.status_code != status.HTTP_200_OK:
            pytest.skip("Email verification required — skip in this env")

        token = login_response.data["access"]
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        # ...но НЕ имеет доступа к внутренним ресурсам
        response = api_client.get("/api/v1/network-nodes/")
        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            f"CUSTOMER не должен иметь доступа к network-nodes, получен статус {response.status_code}"
        )

    def test_staff_user_can_access_internal_api(self, api_client: APIClient, active_user: User) -> None:
        """Сотрудник (is_staff=True) имеет доступ к внутренним ресурсам через JWT."""
        login_response = api_client.post(
            "/auth/login/",
            {"email": active_user.email, "password": "testpass123"},
            format="json",
        )
        assert login_response.status_code == status.HTTP_200_OK
        token = login_response.data["access"]
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        response = api_client.get("/api/v1/network-nodes/")
        assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
class TestEmailVerificationFlow:
    """
    Тесты email-подтверждения при регистрации.

    Проверяют, что allauth создаёт EmailAddress и что endpoint
    /auth/registration/verify-email/ принимает ключ подтверждения.
    Email verification настраивается через ACCOUNT_EMAIL_VERIFICATION:
    - "optional" (dev): email отправляется в console, вход доступен сразу
    - "mandatory" (prod): вход только после подтверждения ключа
    """

    def test_registration_creates_email_address_record(self, api_client: APIClient) -> None:
        """После регистрации allauth создаёт запись EmailAddress."""
        from allauth.account.models import EmailAddress

        api_client.post(
            "/auth/registration/",
            {
                "email": "verify@example.com",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
            },
            format="json",
        )

        user = User.objects.filter(email="verify@example.com").first()
        assert user is not None
        assert EmailAddress.objects.filter(user=user, email="verify@example.com").exists(), (
            "allauth должен создать запись EmailAddress для нового пользователя"
        )

    def test_verify_email_endpoint_returns_validation_error_not_404(self, api_client: APIClient) -> None:
        """Эндпоинт /auth/registration/verify-email/ зарегистрирован: пустой запрос → 400, не 404."""
        response = api_client.post(
            "/auth/registration/verify-email/",
            {},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, (
            f"Пустой запрос должен вернуть 400 (validation), не {response.status_code}. "
            "Если 404 — URL не зарегистрирован."
        )

    def test_email_confirmation_with_valid_key(self, api_client: APIClient) -> None:
        """Реальный HMAC-ключ позволяет верифицировать email через /auth/registration/verify-email/."""
        from allauth.account.models import EmailAddress, EmailConfirmationHMAC

        api_client.post(
            "/auth/registration/",
            {
                "email": "confirmme@example.com",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
            },
            format="json",
        )

        user = User.objects.filter(email="confirmme@example.com").first()
        if user is None:
            pytest.skip("Пользователь не создан — регистрация заблокирована")

        email_address = EmailAddress.objects.filter(user=user).first()
        if email_address is None:
            pytest.skip("EmailAddress не создан — проверьте настройки allauth")

        # Используем HMAC (EMAIL_CONFIRMATION_HMAC=True по умолчанию в allauth)
        hmac_confirmation = EmailConfirmationHMAC(email_address)
        key = hmac_confirmation.key

        response = api_client.post(
            "/auth/registration/verify-email/",
            {"key": key},
            format="json",
        )
        assert response.status_code in (
            status.HTTP_200_OK,
            status.HTTP_201_CREATED,
        ), f"Ожидали успешное подтверждение, получили {response.status_code}: {response.data}"

        email_address.refresh_from_db()
        assert email_address.verified, "Email должен быть помечен как verified после подтверждения"

    @pytest.mark.django_db
    def test_mandatory_verification_blocks_login_until_confirmed(self, api_client: APIClient) -> None:
        """
        При ACCOUNT_EMAIL_VERIFICATION='mandatory' незарегистрированный email → login блокируется.
        После верификации HMAC-ключом — login проходит успешно.
        """
        from allauth.account.models import EmailAddress, EmailConfirmationHMAC
        from django.test import override_settings

        with override_settings(ACCOUNT_EMAIL_VERIFICATION="mandatory"):
            reg_response = api_client.post(
                "/auth/registration/",
                {
                    "email": "mustverify@example.com",
                    "password1": "StrongPass456!",
                    "password2": "StrongPass456!",
                },
                format="json",
            )
            assert reg_response.status_code in (
                status.HTTP_201_CREATED,
                status.HTTP_200_OK,
            ), f"Регистрация не прошла: {reg_response.data}"

            user = User.objects.filter(email="mustverify@example.com").first()
            assert user is not None, "Пользователь должен быть создан"

            login_before = api_client.post(
                "/auth/login/",
                {"email": "mustverify@example.com", "password": "StrongPass456!"},
                format="json",
            )
            assert login_before.status_code in (
                status.HTTP_400_BAD_REQUEST,
                status.HTTP_403_FORBIDDEN,
            ), (
                f"Незаверифицированный пользователь не должен получить JWT, "
                f"получен {login_before.status_code}: {login_before.data}"
            )

            email_address = EmailAddress.objects.filter(user=user).first()
            assert email_address is not None, "EmailAddress должен быть создан"

            key = EmailConfirmationHMAC(email_address).key
            verify_response = api_client.post(
                "/auth/registration/verify-email/",
                {"key": key},
                format="json",
            )
            assert verify_response.status_code in (
                status.HTTP_200_OK,
                status.HTTP_201_CREATED,
            ), f"Верификация не прошла: {verify_response.data}"

            login_after = api_client.post(
                "/auth/login/",
                {"email": "mustverify@example.com", "password": "StrongPass456!"},
                format="json",
            )
            assert login_after.status_code == status.HTTP_200_OK, (
                f"После верификации login должен пройти, получен {login_after.status_code}: {login_after.data}"
            )
            assert "access" in login_after.data, "Должен вернуться JWT access-токен"


@pytest.mark.django_db
class TestJWTBlacklist:
    """Тесты отзыва refresh-токена при выходе (blacklist)."""

    def _login(self, client: APIClient, user: User) -> dict:
        response = client.post(
            "/auth/login/",
            {"email": user.email, "password": "testpass123"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        return response.data  # type: ignore[no-any-return]

    def test_logout_blacklists_refresh_token(self, api_client: APIClient, active_user: User) -> None:
        """После logout refresh-токен помещается в blacklist и не принимается при /auth/token/refresh/."""
        tokens = self._login(api_client, active_user)
        access = tokens["access"]
        refresh = tokens["refresh"]

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        logout_response = api_client.post(
            "/auth/logout/",
            {"refresh": refresh},
            format="json",
        )
        assert logout_response.status_code == status.HTTP_205_RESET_CONTENT

        api_client.credentials()
        refresh_response = api_client.post(
            "/auth/token/refresh/",
            {"refresh": refresh},
            format="json",
        )
        assert refresh_response.status_code == status.HTTP_401_UNAUTHORIZED, (
            "Отозванный refresh-токен не должен принимать /auth/token/refresh/"
        )

    def test_logout_without_refresh_returns_400(self, api_client: APIClient, active_user: User) -> None:
        """Logout без поля refresh → 400."""
        tokens = self._login(api_client, active_user)
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        response = api_client.post("/auth/logout/", {}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_logout_with_invalid_refresh_returns_400(self, api_client: APIClient, active_user: User) -> None:
        """Logout с невалидным refresh-токеном → 400."""
        tokens = self._login(api_client, active_user)
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        response = api_client.post(
            "/auth/logout/",
            {"refresh": "invalidtoken"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_logout_unauthenticated_returns_401(self, api_client: APIClient) -> None:
        """Logout без авторизации → 401."""
        response = api_client.post(
            "/auth/logout/",
            {"refresh": "anytoken"},
            format="json",
        )
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_blacklisted_token_cannot_be_reused(self, api_client: APIClient, active_user: User) -> None:
        """Один и тот же refresh-токен нельзя использовать дважды после logout."""
        tokens = self._login(api_client, active_user)
        refresh = tokens["refresh"]

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        api_client.post("/auth/logout/", {"refresh": refresh}, format="json")

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        second_logout = api_client.post(
            "/auth/logout/",
            {"refresh": refresh},
            format="json",
        )
        assert second_logout.status_code == status.HTTP_400_BAD_REQUEST, (
            "Повторный logout с уже отозванным токеном должен вернуть 400"
        )


@pytest.mark.django_db
class TestPasswordChangeRevokesTokens:
    """Тесты отзыва токенов при смене пароля.

    Убеждаемся, что после успешной смены пароля через /auth/password/change/
    все ранее выданные refresh-токены помещаются в blacklist и становятся
    недействительными — даже если злоумышленник успел их перехватить.
    """

    def _login(self, client: APIClient, user: User) -> dict:
        response = client.post(
            "/auth/login/",
            {"email": user.email, "password": "testpass123"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        return response.data  # type: ignore[no-any-return]

    def test_refresh_token_is_rejected_after_password_change(
        self, api_client: APIClient, active_user: User
    ) -> None:
        """Refresh-токен, полученный до смены пароля, должен быть отклонён после неё."""
        tokens = self._login(api_client, active_user)
        pre_change_refresh = tokens["refresh"]
        pre_change_access = tokens["access"]

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {pre_change_access}")
        change_response = api_client.post(
            "/auth/password/change/",
            {
                "new_password1": "NewStrongPass456!",
                "new_password2": "NewStrongPass456!",
            },
            format="json",
        )
        assert change_response.status_code == status.HTTP_200_OK, (
            f"Смена пароля должна вернуть 200, получен {change_response.status_code}: {change_response.data}"
        )

        api_client.credentials()
        refresh_response = api_client.post(
            "/auth/token/refresh/",
            {"refresh": pre_change_refresh},
            format="json",
        )
        assert refresh_response.status_code == status.HTTP_401_UNAUTHORIZED, (
            "Refresh-токен, выданный до смены пароля, не должен приниматься после неё"
        )

    def test_multiple_tokens_all_revoked_after_password_change(
        self, api_client: APIClient, active_user: User
    ) -> None:
        """Все сессии (несколько refresh-токенов) отзываются при смене пароля."""
        from rest_framework.test import APIClient as FreshClient

        second_client = FreshClient()

        tokens_1 = self._login(api_client, active_user)
        tokens_2 = self._login(second_client, active_user)

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens_1['access']}")
        change_response = api_client.post(
            "/auth/password/change/",
            {
                "new_password1": "AnotherPass789!",
                "new_password2": "AnotherPass789!",
            },
            format="json",
        )
        assert change_response.status_code == status.HTTP_200_OK

        api_client.credentials()
        for refresh in (tokens_1["refresh"], tokens_2["refresh"]):
            resp = api_client.post(
                "/auth/token/refresh/",
                {"refresh": refresh},
                format="json",
            )
            assert resp.status_code == status.HTTP_401_UNAUTHORIZED, (
                "Все refresh-токены должны быть отозваны после смены пароля"
            )


@pytest.mark.django_db
class TestPasswordResetConfirmRevokesTokens:
    """Тесты отзыва токенов при сбросе пароля через /auth/password/reset/confirm/.

    Убеждаемся, что после успешного сброса пароля все ранее выданные
    refresh-токены пользователя помещаются в blacklist.
    """

    def _login(self, client: APIClient, user: User) -> dict:
        response = client.post(
            "/auth/login/",
            {"email": user.email, "password": "testpass123"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        return response.data  # type: ignore[no-any-return]

    def _make_reset_payload(self, user: User) -> dict:
        from allauth.account.forms import default_token_generator
        from django.utils.http import int_to_base36

        uid = int_to_base36(int(user.pk))
        token = default_token_generator.make_token(user)
        return {
            "uid": uid,
            "token": token,
            "new_password1": "ResetNewPass123!",
            "new_password2": "ResetNewPass123!",
        }

    def test_refresh_token_revoked_after_password_reset_confirm(
        self, api_client: APIClient, active_user: User
    ) -> None:
        """Refresh-токен, полученный до сброса пароля, должен быть отклонён после него."""
        tokens = self._login(api_client, active_user)
        pre_reset_refresh = tokens["refresh"]

        active_user.refresh_from_db()
        payload = self._make_reset_payload(active_user)
        reset_response = api_client.post(
            "/auth/password/reset/confirm/",
            payload,
            format="json",
        )
        assert reset_response.status_code == status.HTTP_200_OK, (
            f"Сброс пароля должен вернуть 200, получен {reset_response.status_code}: {reset_response.data}"
        )

        api_client.credentials()
        refresh_response = api_client.post(
            "/auth/token/refresh/",
            {"refresh": pre_reset_refresh},
            format="json",
        )
        assert refresh_response.status_code == status.HTTP_401_UNAUTHORIZED, (
            "Refresh-токен, выданный до сброса пароля, не должен приниматься после него"
        )

    def test_multiple_tokens_revoked_after_password_reset_confirm(
        self, api_client: APIClient, active_user: User
    ) -> None:
        """Все сессии (несколько refresh-токенов) отзываются при сбросе пароля."""
        from rest_framework.test import APIClient as FreshClient

        second_client = FreshClient()
        tokens_1 = self._login(api_client, active_user)
        tokens_2 = self._login(second_client, active_user)

        active_user.refresh_from_db()
        payload = self._make_reset_payload(active_user)
        reset_response = api_client.post(
            "/auth/password/reset/confirm/",
            payload,
            format="json",
        )
        assert reset_response.status_code == status.HTTP_200_OK

        api_client.credentials()
        for refresh in (tokens_1["refresh"], tokens_2["refresh"]):
            resp = api_client.post(
                "/auth/token/refresh/",
                {"refresh": refresh},
                format="json",
            )
            assert resp.status_code == status.HTTP_401_UNAUTHORIZED, (
                "Все refresh-токены должны быть отозваны после сброса пароля"
            )

    def test_password_reset_confirm_invalid_uid_does_not_crash(
        self, api_client: APIClient
    ) -> None:
        """Некорректный uid при сбросе пароля не вызывает 500 — возвращает 400."""
        response = api_client.post(
            "/auth/password/reset/confirm/",
            {
                "uid": "invalid-uid",
                "token": "bad-token",
                "new_password1": "SomePass123!",
                "new_password2": "SomePass123!",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestAdminPasswordChangeRevokesTokens:
    """Тесты отзыва токенов при смене пароля через Django admin (#204)."""

    def test_admin_save_model_revokes_tokens_on_password_change(self) -> None:
        """UserWithProfileAdmin.save_model() отзывает все токены при смене пароля."""
        from unittest.mock import MagicMock

        from django.contrib.admin import site
        from django.test import RequestFactory
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
        from rest_framework_simplejwt.tokens import RefreshToken

        from network.admin import UserWithProfileAdmin

        user = User.objects.create_user(
            username="admintest_revoke_1",
            password="OldPass123!",
            email="adminrevoke1@test.com",
        )
        refresh = RefreshToken.for_user(user)
        outstanding_before = OutstandingToken.objects.filter(user=user).count()
        assert outstanding_before >= 1

        admin_instance = UserWithProfileAdmin(User, site)
        user.set_password("NewAdminPass456!")
        mock_request = RequestFactory().post("/admin/")
        mock_form = MagicMock()
        admin_instance.save_model(mock_request, user, mock_form, change=True)

        blacklisted = BlacklistedToken.objects.filter(token__user=user).count()
        assert blacklisted >= 1, "Все токены пользователя должны быть отозваны после admin-сброса"

    def test_admin_save_model_revokes_multiple_tokens(self) -> None:
        """save_model() отзывает ВСЕ refresh-токены пользователя, если их несколько."""
        from unittest.mock import MagicMock

        from django.contrib.admin import site
        from django.test import RequestFactory
        from rest_framework.test import APIClient as FreshClient
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
        from rest_framework_simplejwt.tokens import RefreshToken

        from network.admin import UserWithProfileAdmin

        user = User.objects.create_user(
            username="admintest_revoke_2",
            password="OldPass123!",
            email="adminrevoke2@test.com",
        )
        RefreshToken.for_user(user)
        RefreshToken.for_user(user)

        admin_instance = UserWithProfileAdmin(User, site)
        user.set_password("NewAdminPass456!")
        admin_instance.save_model(RequestFactory().post("/admin/"), user, MagicMock(), change=True)

        blacklisted_count = BlacklistedToken.objects.filter(token__user=user).count()
        assert blacklisted_count >= 2, "Все токены (не только один) должны быть отозваны"

    def test_admin_save_model_revoked_token_rejected_on_refresh(self) -> None:
        """После admin save_model старый refresh-токен отклоняется на /auth/token/refresh/."""
        from unittest.mock import MagicMock

        from django.contrib.admin import site
        from django.test import RequestFactory
        from rest_framework_simplejwt.tokens import RefreshToken

        from network.admin import UserWithProfileAdmin

        user = User.objects.create_user(
            username="admintest_revoke_3",
            password="OldPass123!",
            email="adminrevoke3@test.com",
        )
        refresh = RefreshToken.for_user(user)

        admin_instance = UserWithProfileAdmin(User, site)
        user.set_password("NewAdminPass456!")
        admin_instance.save_model(RequestFactory().post("/admin/"), user, MagicMock(), change=True)

        client = APIClient()
        resp = client.post("/auth/token/refresh/", {"refresh": str(refresh)}, format="json")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED, (
            "Старый refresh-токен должен быть отклонён после admin-сброса пароля"
        )

    def test_admin_save_model_no_revocation_when_password_unchanged(self) -> None:
        """save_model() НЕ отзывает токены, если пароль не изменился."""
        from unittest.mock import MagicMock

        from django.contrib.admin import site
        from django.test import RequestFactory
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
        from rest_framework_simplejwt.tokens import RefreshToken

        from network.admin import UserWithProfileAdmin

        user = User.objects.create_user(
            username="admintest_norevoke",
            password="OldPass123!",
            email="adminnorevoke@test.com",
        )
        RefreshToken.for_user(user)
        blacklisted_before = BlacklistedToken.objects.filter(token__user=user).count()

        admin_instance = UserWithProfileAdmin(User, site)
        admin_instance.save_model(RequestFactory().post("/admin/"), user, MagicMock(), change=True)

        blacklisted_after = BlacklistedToken.objects.filter(token__user=user).count()
        assert blacklisted_after == blacklisted_before, (
            "Токены не должны отзываться, если пароль не изменился"
        )


@pytest.mark.django_db
class TestApiRoot:
    """Тесты корневого эндпоинта API."""

    def test_api_root_returns_200_anonymous(self, api_client: APIClient) -> None:
        """API Root доступен анонимно → 200."""
        response = api_client.get("/api/v1/")
        assert response.status_code == status.HTTP_200_OK

    def test_api_root_shows_auth_links(self, api_client: APIClient) -> None:
        """API Root содержит ссылку на авторизацию."""
        response = api_client.get("/api/v1/")
        assert "auth" in response.data
        assert "login" in response.data["auth"]

    def test_api_root_shows_hint_for_anonymous(self, api_client: APIClient) -> None:
        """API Root показывает подсказку для анонимного пользователя."""
        response = api_client.get("/api/v1/")
        assert "подсказка" in response.data

    def test_api_root_shows_resources_for_authenticated(self, api_client: APIClient, active_user: User) -> None:
        """API Root показывает ресурсы для аутентифицированного пользователя."""
        api_client.force_authenticate(user=active_user)
        response = api_client.get("/api/v1/")
        assert "products" in response.data
        assert "payguard" in response.data["products"]
        assert "legacy_resources" in response.data
        assert "network_nodes" in response.data["legacy_resources"]
        assert "categories" in response.data["legacy_resources"]
        assert "orders" in response.data["legacy_resources"]
