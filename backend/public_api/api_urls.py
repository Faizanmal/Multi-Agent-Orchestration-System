from django.urls import path

from .views import (
    ApprovalDecisionView,
    ApprovalListView,
    ArtifactDetailView,
    RunArtifactsView,
    RunCompareView,
    RunDetailView,
    RunEventsView,
    RunListCreateView,
    WorkflowListView,
    WorkflowVersionListView,
)

urlpatterns = [
    path("workflows/", WorkflowListView.as_view(), name="public-workflows"),
    path(
        "workflows/<uuid:workflow_id>/versions/",
        WorkflowVersionListView.as_view(),
        name="public-workflow-versions",
    ),
    path("runs/", RunListCreateView.as_view(), name="public-runs"),
    path("runs/compare/", RunCompareView.as_view(), name="public-run-compare"),
    path("runs/<uuid:run_id>/", RunDetailView.as_view(), name="public-run-detail"),
    path(
        "runs/<uuid:run_id>/events/", RunEventsView.as_view(), name="public-run-events"
    ),
    path(
        "runs/<uuid:run_id>/artifacts/",
        RunArtifactsView.as_view(),
        name="public-run-artifacts",
    ),
    path(
        "artifacts/<uuid:artifact_id>/",
        ArtifactDetailView.as_view(),
        name="public-artifact-detail",
    ),
    path("approvals/", ApprovalListView.as_view(), name="public-approvals"),
    path(
        "approvals/<uuid:approval_id>/decide/",
        ApprovalDecisionView.as_view(),
        name="public-approval-decide",
    ),
]
