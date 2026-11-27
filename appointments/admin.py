from django.contrib import admin

from .models import Appointment, DoctorAvailability


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "doctor", "start", "appointment_type", "status")
    list_filter = ("status", "appointment_type", "doctor")
    search_fields = ("patient__username", "patient__first_name", "patient__last_name", "reason")
    date_hierarchy = "start"
    autocomplete_fields = ("patient", "doctor")
    readonly_fields = ("created_at", "updated_at", "checked_in_at", "completed_at", "cancelled_at")


@admin.register(DoctorAvailability)
class DoctorAvailabilityAdmin(admin.ModelAdmin):
    list_display = ("doctor", "weekday", "start_time", "end_time", "slot_minutes")
    list_filter = ("weekday", "doctor")
