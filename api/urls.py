from django.urls import include, path
from drf_spectacular.utils import extend_schema, extend_schema_view
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import AppointmentViewSet, DoctorViewSet, PatientViewSet

router = DefaultRouter()
router.register("appointments", AppointmentViewSet, basename="appointment")
router.register("patients", PatientViewSet, basename="patient")
router.register("doctors", DoctorViewSet, basename="doctor")

TokenObtain = extend_schema_view(post=extend_schema(tags=["Auth"], summary="Get JWT access + refresh tokens"))(
    TokenObtainPairView
)
TokenRefresh = extend_schema_view(post=extend_schema(tags=["Auth"], summary="Refresh an access token"))(
    TokenRefreshView
)

urlpatterns = [
    path("auth/token/", TokenObtain.as_view(), name="token_obtain"),
    path("auth/token/refresh/", TokenRefresh.as_view(), name="token_refresh"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger"),
    path("redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    path("", include(router.urls)),
]
