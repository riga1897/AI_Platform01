"""
Management command: ensure_broker_tables

Explicitly initialises the kombu SQLAlchemy transport tables
(kombu_message, kombu_queue) so they exist before the Celery worker starts.

When the broker is Redis (or any non-sqla+… URL) the command exits silently
without doing anything — it is safe to call unconditionally from dev.sh.

Usage:
    python manage.py ensure_broker_tables

Startup order requirement
-------------------------
Django migrations MUST be applied (manage.py migrate) before this command is
run, and this command MUST complete before the Celery worker is started.
This guarantees that the kombu_message / kombu_queue tables exist in
PostgreSQL so that tasks dispatched while the worker is down are stored
durably and not silently dropped.

How it works
------------
kombu's SQLAlchemy transport creates its tables (kombu_message, kombu_queue)
inside Channel._open(), which is lazily called the first time channel.session
is accessed.  Accessing channel.session here forces that call at startup,
before any task is dispatched or the Celery worker is started.
"""

import re

from django.conf import settings
from django.core.management.base import BaseCommand

_CREDENTIALS_RE = re.compile(r"://[^@]*@")


def _redact_url(url: str) -> str:
    """Replace user:password@ in a URL with ***@."""
    return _CREDENTIALS_RE.sub("://***@", url)


class Command(BaseCommand):
    help = "Ensure kombu SQLAlchemy broker tables exist. No-op when CELERY_BROKER_URL is not sqla+…."

    def handle(self, *args: object, **options: object) -> None:
        broker_url: str = getattr(settings, "CELERY_BROKER_URL", "")

        if not broker_url.startswith("sqla+"):
            self.stdout.write(self.style.SUCCESS("Broker is not SQLAlchemy — skipping."))
            return

        safe_url = _redact_url(broker_url)
        self.stdout.write(f"Initialising kombu SQLAlchemy tables for {safe_url!r:.80}…")

        try:
            from kombu import Connection  # type: ignore[import-untyped]

            with Connection(broker_url) as conn:
                chan = conn.default_channel
                _ = chan.session
        except Exception as exc:
            self.stderr.write(self.style.ERROR(f"Failed to initialise broker tables: {exc}"))
            raise SystemExit(1) from exc

        self.stdout.write(self.style.SUCCESS("kombu_message and kombu_queue tables are ready."))
