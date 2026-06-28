"""URL-маршруты приложения ai_assistant."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from ai_assistant.views import AIHistoryView, AIPingView, AIProviderStatusView, AIStatusView
from ai_assistant.views_agents import (
    AgentCancelView,
    AgentDeleteView,
    AgentListView,
    AgentReplyView,
    AgentResultView,
    AgentRunView,
    AgentStatusView,
    AgentStreamView,
)
from ai_assistant.views_b2b import (
    BulkGenerateProductDescriptionView,
    DemandForecastView,
    GenerateProductDescriptionView,
)
from ai_assistant.views_mvp_demo import CrossReferenceDemoView, PayGuardDemoView, ProfitGuardDemoView
from ai_assistant.views_rag import (
    KnowledgeDocumentViewSet,
    RagAskView,
    RagConfigView,
    RagSearchView,
    SystemInstructionFileView,
    SystemInstructionViewSet,
)
from ai_assistant.views_shopping import (
    AIChatFeedbackView,
    AIChatSessionDetailView,
    AIChatSessionsView,
    AIChatView,
    ParseProductUrlView,
    ShoppingAdviceView,
)

router = SimpleRouter()
router.register(r"ai/rag/documents", KnowledgeDocumentViewSet, basename="rag-document")
router.register(r"ai/system-instructions", SystemInstructionViewSet, basename="ai-system-instruction")

urlpatterns = [
    path("ai/ping/", AIPingView.as_view(), name="ai-ping"),
    path("ai/status/", AIStatusView.as_view(), name="ai-status"),
    path("ai/history/", AIHistoryView.as_view(), name="ai-history"),
    path("ai/provider-status/", AIProviderStatusView.as_view(), name="ai-provider-status"),
    path("ai/shopping-advice/", ShoppingAdviceView.as_view(), name="ai-shopping-advice"),
    path("ai/chat/", AIChatView.as_view(), name="ai-chat"),
    path("ai/chat/feedback/", AIChatFeedbackView.as_view(), name="ai-chat-feedback"),
    path("ai/sessions/", AIChatSessionsView.as_view(), name="ai-chat-sessions"),
    path("ai/sessions/<str:session_id>/", AIChatSessionDetailView.as_view(), name="ai-chat-session-detail"),
    path("ai/parse-product-url/", ParseProductUrlView.as_view(), name="ai-parse-product-url"),
    path("ai/generate-product-description/", GenerateProductDescriptionView.as_view(), name="ai-generate-product-description"),
    path("ai/bulk-generate-product-descriptions/", BulkGenerateProductDescriptionView.as_view(), name="ai-bulk-generate-product-descriptions"),
    path("ai/demand-forecast/", DemandForecastView.as_view(), name="ai-demand-forecast"),
    path("ai/mvp/payguard/", PayGuardDemoView.as_view(), name="ai-mvp-payguard"),
    path("ai/mvp/cross-reference/", CrossReferenceDemoView.as_view(), name="ai-mvp-cross-reference"),
    path("ai/mvp/profitguard/", ProfitGuardDemoView.as_view(), name="ai-mvp-profitguard"),
    path("ai/rag/search/", RagSearchView.as_view(), name="ai-rag-search"),
    path("ai/rag/ask/", RagAskView.as_view(), name="ai-rag-ask"),
    path("ai/rag/config/", RagConfigView.as_view(), name="ai-rag-config"),
    path(
        "ai/system-instructions/<str:scope>/file/",
        SystemInstructionFileView.as_view(),
        name="ai-system-instruction-file",
    ),
    path("ai/agent/", AgentListView.as_view(), name="ai-agent-list"),
    path("ai/agent/run/", AgentRunView.as_view(), name="ai-agent-run"),
    path("ai/agent/<int:pipeline_id>/", AgentDeleteView.as_view(), name="ai-agent-delete"),
    path("ai/agent/<int:pipeline_id>/status/", AgentStatusView.as_view(), name="ai-agent-status"),
    path("ai/agent/<int:pipeline_id>/stream/", AgentStreamView.as_view(), name="ai-agent-stream"),
    path("ai/agent/<int:pipeline_id>/reply/", AgentReplyView.as_view(), name="ai-agent-reply"),
    path("ai/agent/<int:pipeline_id>/result/", AgentResultView.as_view(), name="ai-agent-result"),
    path("ai/agent/<int:pipeline_id>/cancel/", AgentCancelView.as_view(), name="ai-agent-cancel"),
    path("", include(router.urls)),
]
