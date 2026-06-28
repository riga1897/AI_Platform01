"""URL-маршруты приложения payments."""

from django.urls import path

from payments.views import SBPConfirmView, SBPInitView, SBPStatusView

urlpatterns = [
    path("payments/sbp/init/", SBPInitView.as_view(), name="sbp-init"),
    path("payments/sbp/<str:attempt_id>/confirm/", SBPConfirmView.as_view(), name="sbp-confirm"),
    path("payments/sbp/<str:attempt_id>/status/", SBPStatusView.as_view(), name="sbp-status"),
]
