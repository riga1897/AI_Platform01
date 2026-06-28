"""
Tests for admin-only access to OpenAPI documentation endpoints.

Covers:
- _is_admin() helper logic.
- _check_basic_auth() helper logic.
- docs_admin_required() decorator (anonymous, regular user, is_staff, account_type=ADMIN,
  valid/invalid HTTP Basic Auth).
- Real /api/schema/, /api/docs/, /api/redoc/ routes (registered in
  electronics_network.urls) — gating works end-to-end through the
  production URL conf.
"""

from __future__ import annotations

import base64

import pytest
from django.contrib.auth.models import AnonymousUser, User
from django.http import HttpResponse
from django.test import Client, RequestFactory, override_settings

from rest_framework_simplejwt.tokens import RefreshToken

from electronics_network.docs_auth import _check_basic_auth, _is_admin, docs_admin_required
from network.models import UserProfile

DOC_ENDPOINTS = ["/api/schema/", "/api/docs/", "/api/redoc/"]


def _dummy_view(request, *args, **kwargs):
    return HttpResponse("OK", status=200)


# ---------------------------------------------------------------------------
# Unit tests: _is_admin()
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestIsAdmin:
    def test_anonymous_user_is_not_admin(self):
        assert _is_admin(AnonymousUser()) is False

    def test_none_is_not_admin(self):
        assert _is_admin(None) is False

    def test_is_staff_user_is_admin(self):
        user = User.objects.create_user(username="staffer", password="x", is_staff=True)
        assert _is_admin(user) is True

    def test_is_superuser_is_admin(self):
        user = User.objects.create_superuser(username="root", email="root@x.ru", password="x")
        assert _is_admin(user) is True

    def test_account_type_admin_is_admin(self):
        user = User.objects.create_user(username="biz_admin", password="x", is_staff=False)
        user.profile.account_type = UserProfile.AccountType.ADMIN
        user.profile.save()
        assert _is_admin(user) is True

    def test_regular_customer_is_not_admin(self):
        user = User.objects.create_user(username="cust", password="x", is_staff=False)
        # default profile.account_type == CUSTOMER
        assert _is_admin(user) is False

    def test_user_without_profile_is_not_admin(self):
        """Если по какой-то причине профиля нет (RelatedObjectDoesNotExist) — не падаем 500."""
        user = User.objects.create_user(username="noprof", password="x", is_staff=False)
        # Удаляем профиль, созданный сигналом, и сбрасываем кэш связанного объекта.
        user.profile.delete()
        if hasattr(user, "_state"):
            user.refresh_from_db()
        assert _is_admin(user) is False

    def test_b2b_user_is_not_admin(self):
        user = User.objects.create_user(username="b2b", password="x", is_staff=False)
        user.profile.account_type = UserProfile.AccountType.B2B
        user.profile.save()
        assert _is_admin(user) is False


# ---------------------------------------------------------------------------
# Unit tests: docs_admin_required() decorator with a dummy view
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestDocsAdminRequiredDecoratorUnit:
    def setup_method(self):
        self.factory = RequestFactory()
        self.protected = docs_admin_required(_dummy_view)

    def test_anonymous_redirects_to_admin_login(self):
        request = self.factory.get("/api/docs/")
        request.user = AnonymousUser()
        response = self.protected(request)
        assert response.status_code == 302
        assert "/admin/login/" in response["Location"]
        assert "next=" in response["Location"]

    def test_regular_user_returns_403(self):
        user = User.objects.create_user(username="reg", password="x", is_staff=False)
        request = self.factory.get("/api/docs/")
        request.user = user
        response = self.protected(request)
        assert response.status_code == 403

    def test_is_staff_user_returns_200(self):
        user = User.objects.create_user(username="staff2", password="x", is_staff=True)
        request = self.factory.get("/api/docs/")
        request.user = user
        response = self.protected(request)
        assert response.status_code == 200

    def test_account_type_admin_returns_200(self):
        user = User.objects.create_user(username="biz_admin2", password="x", is_staff=False)
        user.profile.account_type = UserProfile.AccountType.ADMIN
        user.profile.save()
        request = self.factory.get("/api/docs/")
        request.user = user
        response = self.protected(request)
        assert response.status_code == 200


# ---------------------------------------------------------------------------
# Integration tests: actual registered endpoints via Django test Client
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestDocEndpointsAdminGating:
    """End-to-end через настоящий electronics_network.urls."""

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    def test_anonymous_redirected_to_login(self, path):
        response = Client().get(path)
        # Принимаем любой «не пускает» — задача допускает 401/403/302.
        assert response.status_code in (301, 302, 401, 403)
        if response.status_code in (301, 302):
            assert "/admin/login/" in response["Location"]

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    def test_regular_user_forbidden(self, path):
        user = User.objects.create_user(
            username=f"reg_{path.strip('/').replace('/', '_')}", password="x", is_staff=False
        )
        client = Client()
        client.force_login(user)
        response = client.get(path)
        assert response.status_code == 403

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    def test_b2b_user_forbidden(self, path):
        user = User.objects.create_user(
            username=f"b2b_{path.strip('/').replace('/', '_')}", password="x", is_staff=False
        )
        user.profile.account_type = UserProfile.AccountType.B2B
        user.profile.save()
        client = Client()
        client.force_login(user)
        response = client.get(path)
        assert response.status_code == 403

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    def test_is_staff_user_allowed(self, path):
        user = User.objects.create_user(
            username=f"staff_{path.strip('/').replace('/', '_')}", password="x", is_staff=True
        )
        client = Client()
        client.force_login(user)
        response = client.get(path)
        assert response.status_code == 200

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    def test_account_type_admin_allowed(self, path):
        user = User.objects.create_user(
            username=f"biz_admin_{path.strip('/').replace('/', '_')}",
            password="x",
            is_staff=False,
        )
        user.profile.account_type = UserProfile.AccountType.ADMIN
        user.profile.save()
        client = Client()
        client.force_login(user)
        response = client.get(path)
        assert response.status_code == 200


@pytest.mark.django_db
class TestDocEndpointsJWTGating:
    """JWT Bearer-токен тоже должен открывать доступ только админам."""

    @staticmethod
    def _bearer(user: User) -> str:
        return f"Bearer {RefreshToken.for_user(user).access_token}"

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    def test_admin_jwt_allowed(self, path):
        admin = User.objects.create_user(
            username=f"jwt_admin_{path.strip('/').replace('/', '_')}",
            password="x",
            is_staff=True,
        )
        response = Client().get(path, HTTP_AUTHORIZATION=self._bearer(admin))
        assert response.status_code == 200

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    def test_account_type_admin_jwt_allowed(self, path):
        user = User.objects.create_user(
            username=f"jwt_biz_admin_{path.strip('/').replace('/', '_')}",
            password="x",
            is_staff=False,
        )
        user.profile.account_type = UserProfile.AccountType.ADMIN
        user.profile.save()
        response = Client().get(path, HTTP_AUTHORIZATION=self._bearer(user))
        assert response.status_code == 200

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    def test_non_admin_jwt_forbidden(self, path):
        user = User.objects.create_user(
            username=f"jwt_reg_{path.strip('/').replace('/', '_')}",
            password="x",
            is_staff=False,
        )
        response = Client().get(path, HTTP_AUTHORIZATION=self._bearer(user))
        assert response.status_code == 403

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    def test_invalid_jwt_redirects_to_login(self, path):
        # Невалидный токен не должен пускать; декоратор трактует это как
        # «не аутентифицирован» → 302 на /admin/login/.
        response = Client().get(path, HTTP_AUTHORIZATION="Bearer not-a-real-jwt-token")
        assert response.status_code in (301, 302, 401, 403)
        if response.status_code in (301, 302):
            assert "/admin/login/" in response["Location"]


# ---------------------------------------------------------------------------
# Unit tests: _check_basic_auth()
# ---------------------------------------------------------------------------


def _basic_header(username: str, password: str) -> str:
    encoded = base64.b64encode(f"{username}:{password}".encode()).decode()
    return f"Basic {encoded}"


class TestCheckBasicAuth:
    def setup_method(self):
        self.factory = RequestFactory()

    @override_settings(SPECTACULAR_DOCS_USERNAME="docsuser", SPECTACULAR_DOCS_PASSWORD="docspass")
    def test_valid_credentials_returns_true(self):
        request = self.factory.get("/api/docs/", HTTP_AUTHORIZATION=_basic_header("docsuser", "docspass"))
        assert _check_basic_auth(request) is True

    @override_settings(SPECTACULAR_DOCS_USERNAME="docsuser", SPECTACULAR_DOCS_PASSWORD="docspass")
    def test_wrong_password_returns_false(self):
        request = self.factory.get("/api/docs/", HTTP_AUTHORIZATION=_basic_header("docsuser", "wrong"))
        assert _check_basic_auth(request) is False

    @override_settings(SPECTACULAR_DOCS_USERNAME="docsuser", SPECTACULAR_DOCS_PASSWORD="docspass")
    def test_wrong_username_returns_false(self):
        request = self.factory.get("/api/docs/", HTTP_AUTHORIZATION=_basic_header("other", "docspass"))
        assert _check_basic_auth(request) is False

    @override_settings(SPECTACULAR_DOCS_USERNAME="", SPECTACULAR_DOCS_PASSWORD="docspass")
    def test_empty_username_disables_basic_auth(self):
        request = self.factory.get("/api/docs/", HTTP_AUTHORIZATION=_basic_header("", "docspass"))
        assert _check_basic_auth(request) is False

    @override_settings(SPECTACULAR_DOCS_USERNAME="docsuser", SPECTACULAR_DOCS_PASSWORD="")
    def test_empty_password_disables_basic_auth(self):
        request = self.factory.get("/api/docs/", HTTP_AUTHORIZATION=_basic_header("docsuser", ""))
        assert _check_basic_auth(request) is False

    @override_settings(SPECTACULAR_DOCS_USERNAME="docsuser", SPECTACULAR_DOCS_PASSWORD="docspass")
    def test_no_auth_header_returns_false(self):
        request = self.factory.get("/api/docs/")
        assert _check_basic_auth(request) is False

    @override_settings(SPECTACULAR_DOCS_USERNAME="docsuser", SPECTACULAR_DOCS_PASSWORD="docspass")
    def test_malformed_base64_returns_false(self):
        request = self.factory.get("/api/docs/", HTTP_AUTHORIZATION="Basic !!!not-base64!!!")
        assert _check_basic_auth(request) is False

    @override_settings(SPECTACULAR_DOCS_USERNAME="docsuser", SPECTACULAR_DOCS_PASSWORD="docspass")
    def test_bearer_token_not_treated_as_basic(self):
        request = self.factory.get("/api/docs/", HTTP_AUTHORIZATION="Bearer some-token")
        assert _check_basic_auth(request) is False

    @override_settings(SPECTACULAR_DOCS_USERNAME="docsuser", SPECTACULAR_DOCS_PASSWORD="docspass")
    def test_password_with_colon_is_handled(self):
        # RFC 7617: password may contain colons; only the first ':' is the separator
        request = self.factory.get(
            "/api/docs/",
            HTTP_AUTHORIZATION=_basic_header("docsuser", "pass:with:colons"),
        )
        assert _check_basic_auth(request) is False  # password doesn't match "docspass"


# ---------------------------------------------------------------------------
# Integration tests: Basic Auth via real endpoints
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestDocEndpointsBasicAuthGating:
    """HTTP Basic Auth access to docs endpoints when credentials are configured."""

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    @override_settings(SPECTACULAR_DOCS_USERNAME="ci_user", SPECTACULAR_DOCS_PASSWORD="ci_pass")
    def test_valid_basic_auth_allows_access(self, path):
        response = Client().get(path, HTTP_AUTHORIZATION=_basic_header("ci_user", "ci_pass"))
        assert response.status_code == 200

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    @override_settings(SPECTACULAR_DOCS_USERNAME="ci_user", SPECTACULAR_DOCS_PASSWORD="ci_pass")
    def test_wrong_basic_auth_denies_access(self, path):
        response = Client().get(path, HTTP_AUTHORIZATION=_basic_header("ci_user", "wrongpass"))
        assert response.status_code in (301, 302, 403)

    @pytest.mark.parametrize("path", DOC_ENDPOINTS)
    @override_settings(SPECTACULAR_DOCS_USERNAME="", SPECTACULAR_DOCS_PASSWORD="")
    def test_basic_auth_disabled_when_credentials_empty(self, path):
        # When credentials are empty, Basic Auth is inactive — anonymous request is redirected
        response = Client().get(path, HTTP_AUTHORIZATION=_basic_header("any", "any"))
        assert response.status_code in (301, 302, 403)
