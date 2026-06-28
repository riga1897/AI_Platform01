"""
Management command: render_email_templates

Renders all transactional HTML email templates to static .html files
so developers can open them in a browser and visually inspect layout
before sending to real clients (Gmail, Outlook, Apple Mail, etc.).

Usage:
    poetry run python manage.py render_email_templates
    poetry run python manage.py render_email_templates --out /tmp/previews/

Output directory defaults to /tmp/email_previews/.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from django.contrib.sites.models import Site
from django.core.management.base import BaseCommand
from django.template.loader import render_to_string


class Command(BaseCommand):
    help = (
        "Render transactional HTML email templates to static files "
        "for cross-client visual inspection (Gmail, Outlook, mobile)."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--out",
            default="/tmp/email_previews",
            help="Output directory for rendered HTML files (default: /tmp/email_previews).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        out_dir = Path(options["out"])
        out_dir.mkdir(parents=True, exist_ok=True)

        try:
            site = Site.objects.get_current()
        except Exception:
            site = type("Site", (), {"domain": "example.com", "name": "Retail Network"})()

        dummy_user = type("User", (), {"username": "preview_user"})()

        templates: list[dict[str, Any]] = [
            {
                "template": "account/email/email_confirmation_message.html",
                "filename": "01_email_confirmation.html",
                "context": {
                    "current_site": site,
                    "email": "user@example.com",
                    "activate_url": "https://example.com/auth/registration/verify-email/abc123def456/",
                    "user": dummy_user,
                },
                "label": "Email Confirmation",
            },
            {
                "template": "account/email/password_reset_key_message.html",
                "filename": "02_password_reset.html",
                "context": {
                    "current_site": site,
                    "password_reset_url": "https://example.com/auth/password/reset/confirm/uid/token/",
                },
                "label": "Password Reset",
            },
        ]

        written: list[str] = []
        for tpl in templates:
            html = render_to_string(tpl["template"], tpl["context"])
            out_path = out_dir / tpl["filename"]
            out_path.write_text(html, encoding="utf-8")
            written.append(str(out_path))
            self.stdout.write(f"  ✓  {tpl['label']:25s}  →  {out_path}")

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                f"Rendered {len(written)} template(s) to {out_dir}/\n"
                "Open the HTML files in a browser to inspect layout.\n"
                "For cross-client testing, paste the HTML into:\n"
                "  • https://www.litmus.com/email-builder (Litmus)\n"
                "  • https://www.emailonacid.com          (Email on Acid)\n"
                "  • https://putsmail.com                 (free SMTP send)"
            )
        )
