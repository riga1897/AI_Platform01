"""
Tests for the email preview admin view at /admin/email-preview/.

Covers:
- Access control (anonymous / non-staff / staff)
- Chooser page (no template param, or valid template key)
- Body mode (?mode=body) renders correct HTML content
- Subject mode (?mode=subject) returns plain-text subject
- Unknown template key returns 400
"""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings

User = get_user_model()

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_INSECURE_SESSION = override_settings(SESSION_COOKIE_SECURE=False)


def _staff_client(db: None) -> Client:
    user = User.objects.create_user(username="preview_staff", password="x", is_staff=True)
    c = Client()
    c.force_login(user)
    return c


def _regular_client(db: None) -> Client:
    user = User.objects.create_user(username="preview_regular", password="x", is_staff=False)
    c = Client()
    c.force_login(user)
    return c


# ---------------------------------------------------------------------------
# Access control
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestEmailPreviewAccess:
    def test_anonymous_redirected_to_admin_login(self, db: None) -> None:
        response = Client().get("/admin/email-preview/")
        assert response.status_code == 302
        assert "/admin/login/" in response["Location"]

    @_INSECURE_SESSION
    def test_non_staff_redirected(self, db: None) -> None:
        response = _regular_client(db).get("/admin/email-preview/")
        assert response.status_code == 302
        assert "/admin/login/" in response["Location"]

    @_INSECURE_SESSION
    def test_staff_can_access_chooser(self, db: None) -> None:
        response = _staff_client(db).get("/admin/email-preview/")
        assert response.status_code == 200

    @_INSECURE_SESSION
    def test_chooser_lists_all_templates(self, db: None) -> None:
        response = _staff_client(db).get("/admin/email-preview/")
        content = response.content.decode()
        assert "email_confirmation" in content
        assert "password_reset" in content
        assert "email_confirmation_existing" in content


# ---------------------------------------------------------------------------
# Chooser page with a selected template
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestEmailPreviewChooser:
    @_INSECURE_SESSION
    def test_chooser_shows_selected_template_name(self, db: None) -> None:
        response = _staff_client(db).get("/admin/email-preview/?template=email_confirmation")
        assert response.status_code == 200
        content = response.content.decode()
        assert "Подтверждение email" in content

    @_INSECURE_SESSION
    def test_chooser_shows_mock_badge(self, db: None) -> None:
        response = _staff_client(db).get("/admin/email-preview/?template=password_reset")
        assert response.status_code == 200
        assert b"MOCK" in response.content

    @_INSECURE_SESSION
    def test_chooser_shows_iframe(self, db: None) -> None:
        response = _staff_client(db).get("/admin/email-preview/?template=email_confirmation")
        assert response.status_code == 200
        assert b"email-body-frame" in response.content


# ---------------------------------------------------------------------------
# Body mode
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestEmailPreviewBodyMode:
    @_INSECURE_SESSION
    @pytest.mark.parametrize(
        "template_key,expected_text",
        [
            ("email_confirmation", "Подтвердите ваш email"),
            ("email_confirmation_existing", "Подтвердите ваш email"),
            ("password_reset", "Сброс пароля"),
        ],
    )
    def test_body_renders_for_each_template(self, db: None, template_key: str, expected_text: str) -> None:
        response = _staff_client(db).get(f"/admin/email-preview/?template={template_key}&mode=body")
        assert response.status_code == 200
        content = response.content.decode()
        assert expected_text in content

    @_INSECURE_SESSION
    def test_body_contains_mock_email(self, db: None) -> None:
        response = _staff_client(db).get("/admin/email-preview/?template=email_confirmation&mode=body")
        assert b"ivan.petrov@example.com" in response.content

    @_INSECURE_SESSION
    def test_body_contains_mock_link(self, db: None) -> None:
        response = _staff_client(db).get("/admin/email-preview/?template=password_reset&mode=body")
        assert b"mock-token-xyz" in response.content

    @_INSECURE_SESSION
    def test_body_unknown_template_returns_400(self, db: None) -> None:
        response = _staff_client(db).get("/admin/email-preview/?template=nonexistent&mode=body")
        assert response.status_code == 400


# ---------------------------------------------------------------------------
# Subject mode
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestEmailPreviewSubjectMode:
    @_INSECURE_SESSION
    @pytest.mark.parametrize(
        "template_key,expected_subject",
        [
            ("email_confirmation", "Подтвердите ваш email-адрес"),
            ("email_confirmation_existing", "Подтвердите ваш email-адрес"),
            ("password_reset", "Сброс пароля"),
        ],
    )
    def test_subject_plain_text(self, db: None, template_key: str, expected_subject: str) -> None:
        response = _staff_client(db).get(f"/admin/email-preview/?template={template_key}&mode=subject")
        assert response.status_code == 200
        assert response["Content-Type"].startswith("text/plain")
        assert expected_subject in response.content.decode()

    @_INSECURE_SESSION
    def test_subject_unknown_template_returns_400(self, db: None) -> None:
        response = _staff_client(db).get("/admin/email-preview/?template=nonexistent&mode=subject")
        assert response.status_code == 400
