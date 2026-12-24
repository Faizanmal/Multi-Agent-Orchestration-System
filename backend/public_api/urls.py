from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from .keys import DeveloperKeyListCreateView, DeveloperKeyRevokeRotateView
from .webhooks import (
    WebhookDeliveryListView,
    WebhookSubscriptionView,
    WebhookVerifyView,
)

urlpatterns = [
    path("api/v1/", include("public_api.api_urls")),
    path(
        "api/schema/v1/",
        SpectacularAPIView.as_view(urlconf="public_api.urls"),
        name="public-api-schema-v1",
    ),
    path(
        "api/docs/v1/",
        SpectacularSwaggerView.as_view(url_name="public-api-schema-v1"),
        name="public-api-docs-v1",
    ),
    path(
        "api/auth/workspaces/<uuid:workspace_id>/developer-keys/",
        DeveloperKeyListCreateView.as_view(),
        name="developer-keys",
    ),
    path(
        "api/auth/workspaces/<uuid:workspace_id>/developer-keys/<uuid:key_id>/",
        DeveloperKeyRevokeRotateView.as_view(),
        name="developer-key-action",
    ),
    path(
        "api/auth/workspaces/<uuid:workspace_id>/webhooks/",
        WebhookSubscriptionView.as_view(),
        name="developer-webhooks",
    ),
    path(
        "api/auth/workspaces/<uuid:workspace_id>/webhooks/<uuid:subscription_id>/verify/",
        WebhookVerifyView.as_view(),
        name="developer-webhook-verify",
    ),
    path(
        "api/auth/workspaces/<uuid:workspace_id>/webhooks/<uuid:subscription_id>/deliveries/",
        WebhookDeliveryListView.as_view(),
        name="developer-webhook-deliveries",
    ),
]
