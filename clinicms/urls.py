from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from core import views as core_views
from users import views as user_views

handler403 = "core.views.error_403"
handler404 = "core.views.error_404"

urlpatterns = [
    path("", core_views.landing, name="landing"),
    path("dashboard/", core_views.dashboard, name="dashboard"),
    path("cron/reseed/", core_views.cron_reseed, name="cron_reseed"),
    path("login/", user_views.ClinicLoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("signup/", user_views.signup, name="signup"),
    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(template_name="users/password_reset.html"),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(template_name="users/password_reset_done.html"),
        name="password_reset_done",
    ),
    path(
        "reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(template_name="users/password_reset_confirm.html"),
        name="password_reset_confirm",
    ),
    path(
        "reset/done/",
        auth_views.PasswordResetCompleteView.as_view(template_name="users/password_reset_complete.html"),
        name="password_reset_complete",
    ),
    path("profile/", user_views.profile, name="profile"),
    path("availability/", user_views.availability, name="availability"),
    path("patients/", user_views.patient_list, name="patient_list"),
    path("patients/new/", user_views.patient_create, name="patient_create"),
    path("patients/<int:pk>/", user_views.patient_detail, name="patient_detail"),
    path("doctors/", user_views.doctor_list, name="doctor_list"),
    path("appointments/", include("appointments.urls")),
    path("prescriptions/", include("prescriptions.urls")),
    path("invoices/", include("billing.urls")),
    path("api/", include("api.urls")),
    path("admin/", admin.site.urls),
]

admin.site.site_header = "ClinicMS administration"
admin.site.site_title = "ClinicMS admin"
