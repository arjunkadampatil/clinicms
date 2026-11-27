from django.urls import path

from . import views

app_name = "prescriptions"

urlpatterns = [
    path("", views.prescription_list, name="list"),
    path("consult/<int:appointment_pk>/", views.consult, name="consult"),
    path("<int:pk>/pdf/", views.prescription_pdf, name="pdf"),
]
