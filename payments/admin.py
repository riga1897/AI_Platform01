"""Регистрация PaymentAttempt в Django-админке."""

from django.contrib import admin

from payments.models import PaymentAttempt


@admin.register(PaymentAttempt)
class PaymentAttemptAdmin(admin.ModelAdmin):
    list_display = ["id", "attempt_id", "order_id", "provider", "status", "amount", "currency", "test_mode", "created_at"]
    list_filter = ["status", "provider", "test_mode", "created_at"]
    search_fields = ["attempt_id", "order_id"]
    readonly_fields = ["attempt_id", "order_id", "provider", "amount", "currency", "test_mode", "qr_url", "created_at", "updated_at"]

    def has_add_permission(self, request):  # type: ignore[override]
        return False
