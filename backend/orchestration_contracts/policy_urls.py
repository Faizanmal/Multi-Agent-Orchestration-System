from django.urls import path

from .policy_views import (
    PolicyDiffView,
    PolicyLifecycleView,
    PolicyPreflightView,
    PolicyRegressionCaseView,
    PolicyTemplateView,
    PolicyVersionsView,
)

urlpatterns = [
    path(
        "workspaces/<uuid:workspace_id>/versions/",
        PolicyVersionsView.as_view(),
        name="workspace-policy-versions",
    ),
    path(
        "workspaces/<uuid:workspace_id>/templates/",
        PolicyTemplateView.as_view(),
        name="workspace-policy-templates",
    ),
    path(
        "workspaces/<uuid:workspace_id>/preflight/",
        PolicyPreflightView.as_view(),
        name="workspace-policy-preflight",
    ),
    path(
        "workspaces/<uuid:workspace_id>/versions/<uuid:version_id>/",
        PolicyDiffView.as_view(),
        name="workspace-policy-diff",
    ),
    path(
        "workspaces/<uuid:workspace_id>/versions/<uuid:version_id>/<str:action>/",
        PolicyLifecycleView.as_view(),
        name="workspace-policy-lifecycle",
    ),
    path(
        "workspaces/<uuid:workspace_id>/evaluations/<uuid:evaluation_id>/regression-case/",
        PolicyRegressionCaseView.as_view(),
        name="policy-evaluation-regression-case",
    ),
]
