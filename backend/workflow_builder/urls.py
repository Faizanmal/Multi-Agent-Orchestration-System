from django.urls import include, path
from rest_framework.routers import DefaultRouter

from orchestration_contracts.regression_views import (
    RegressionCaseViewSet,
    ReleaseGateViewSet,
)
from orchestration_contracts.replay_views import ReplayJobViewSet
from orchestration_contracts.views import ApprovalInboxViewSet

from .document_views import DocumentWorkflowViewSet
from .public_demo import PublicDocumentDemoView
from .views import (
    VisualWorkflowViewSet,
    WorkflowExecutionViewSet,
    WorkflowTemplateViewSet,
)

router = DefaultRouter()
router.register(r"templates", WorkflowTemplateViewSet, basename="template")
router.register(r"workflows", VisualWorkflowViewSet, basename="workflow")
router.register(r"executions", WorkflowExecutionViewSet, basename="execution")
router.register(r"approvals", ApprovalInboxViewSet, basename="approval")
router.register(r"replays", ReplayJobViewSet, basename="replay-job")
router.register(r"documents", DocumentWorkflowViewSet, basename="document-workflow")
router.register(r"regression-cases", RegressionCaseViewSet, basename="regression-case")
router.register(r"release-gates", ReleaseGateViewSet, basename="release-gate")

urlpatterns = [
    path(
        "public-demo/invoice/",
        PublicDocumentDemoView.as_view(),
        name="public-invoice-demo",
    ),
    path("api/", include(router.urls)),
]
