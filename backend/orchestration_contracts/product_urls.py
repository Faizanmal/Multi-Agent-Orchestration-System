from django.urls import path

from .product_views import (
    AnalyticsPreferenceView,
    FeatureFlagsView,
    ProductAnalyticsDashboardView,
)

urlpatterns = [
    path("feature-flags/", FeatureFlagsView.as_view()),
    path("analytics-preference/", AnalyticsPreferenceView.as_view()),
    path("product-analytics/dashboard/", ProductAnalyticsDashboardView.as_view()),
]
