"""
Custom Django admin view: Email Preview.

Accessible at /admin/email-preview/ (staff users only).
Renders any allauth email template in the browser using mock context data so
developers can iterate on templates without sending real emails.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.contrib import admin
from django.contrib.sites.models import Site
from django.http import HttpRequest, HttpResponse, HttpResponseBase
from django.template import loader
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.clickjacking import xframe_options_sameorigin

# ---------------------------------------------------------------------------
# Template catalogue
# ---------------------------------------------------------------------------

TEMPLATES: dict[str, dict[str, Any]] = {
    "email_confirmation": {
        "label": "Подтверждение email (регистрация)",
        "subject_template": "account/email/email_confirmation_signup_subject.txt",
        "body_template": "account/email/email_confirmation_signup_message.html",
    },
    "email_confirmation_existing": {
        "label": "Подтверждение email (повторная отправка)",
        "subject_template": "account/email/email_confirmation_subject.txt",
        "body_template": "account/email/email_confirmation_message.html",
    },
    "password_reset": {
        "label": "Сброс пароля",
        "subject_template": "account/email/password_reset_key_subject.txt",
        "body_template": "account/email/password_reset_key_message.html",
    },
}


# ---------------------------------------------------------------------------
# Mock objects
# ---------------------------------------------------------------------------


@dataclass
class _MockUser:
    username: str = "ivan_petrov"
    first_name: str = "Иван"
    last_name: str = "Петров"
    email: str = "ivan.petrov@example.com"

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name}"


@dataclass
class _MockSite:
    name: str = "Retail Network"
    domain: str = "retailnetwork.example.com"

    def __str__(self) -> str:
        return self.name


def _build_mock_context(template_key: str, site: _MockSite) -> dict[str, Any]:
    """Return mock context variables for the requested template."""
    base = {"current_site": site}
    if template_key in ("email_confirmation", "email_confirmation_existing"):
        return {
            **base,
            "user": _MockUser(),
            "email": "ivan.petrov@example.com",
            "activate_url": f"https://{site.domain}/auth/registration/verify-email/mock-key-abc123/",
        }
    if template_key == "password_reset":
        return {
            **base,
            "user": _MockUser(),
            "password_reset_url": f"https://{site.domain}/auth/password/reset/confirm/Mg/mock-token-xyz/",
        }
    return base


# ---------------------------------------------------------------------------
# View
# ---------------------------------------------------------------------------


def _get_site() -> _MockSite:
    """Try to read the real Site record; fall back to a sensible mock.

    Expected failure modes:
    - Site.DoesNotExist — SITE_ID not in DB yet (fresh env, missing fixture).
    - RequestSite / ObjectDoesNotExist — sites framework not fully configured.
    - django.db.utils.OperationalError / ProgrammingError — DB not migrated.
    """
    from django.core.exceptions import ObjectDoesNotExist
    from django.db import OperationalError, ProgrammingError

    try:
        real = Site.objects.get_current()
        return _MockSite(name=real.name, domain=real.domain)
    except (ObjectDoesNotExist, OperationalError, ProgrammingError):
        return _MockSite()


class EmailPreviewView(View):
    """Admin view that renders email templates in the browser."""

    # Wrap in xframe_options_sameorigin so the rendered body can be embedded
    # inside an <iframe> on the chooser page (same origin).
    @method_decorator(xframe_options_sameorigin)
    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponseBase:
        if not request.user.is_authenticated or not request.user.is_staff:
            from django.contrib.auth.views import redirect_to_login

            return redirect_to_login(request.get_full_path(), login_url="/admin/login/")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request: HttpRequest) -> HttpResponse:
        template_key = request.GET.get("template", "")
        mode = request.GET.get("mode", "chooser")  # "chooser" | "body" | "subject"

        site = _get_site()

        # ── Render body in an iframe-friendly bare HTML response ──────────
        if template_key and mode == "body":
            entry = TEMPLATES.get(template_key)
            if not entry:
                return HttpResponse("Unknown template.", status=400)
            ctx = _build_mock_context(template_key, site)
            rendered = loader.render_to_string(entry["body_template"], ctx, request=request)
            return HttpResponse(rendered)

        # ── Render subject as plain text ───────────────────────────────────
        if template_key and mode == "subject":
            entry = TEMPLATES.get(template_key)
            if not entry:
                return HttpResponse("Unknown template.", status=400)
            ctx = _build_mock_context(template_key, site)
            rendered = loader.render_to_string(entry["subject_template"], ctx, request=request)
            return HttpResponse(rendered.strip(), content_type="text/plain; charset=utf-8")

        # ── Chooser page ───────────────────────────────────────────────────
        selected_key = template_key if template_key in TEMPLATES else ""
        selected_label = TEMPLATES[selected_key]["label"] if selected_key else ""

        context = {
            **admin.site.each_context(request),
            "title": "Предпросмотр email-шаблонов",
            "templates": TEMPLATES,
            "selected_key": selected_key,
            "selected_label": selected_label,
        }
        return HttpResponse(loader.render_to_string("admin/email_preview.html", context, request=request))
