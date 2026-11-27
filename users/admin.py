from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "get_full_name", "role", "email", "phone", "is_active")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("username", "first_name", "last_name", "email", "phone")
    fieldsets = BaseUserAdmin.fieldsets + (
        (
            "Clinic",
            {
                "fields": (
                    "role",
                    "phone",
                    "date_of_birth",
                    "gender",
                    "blood_group",
                    "address",
                    "specialization",
                    "consultation_fee",
                )
            },
        ),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Clinic", {"fields": ("role", "first_name", "last_name", "email")}),
    )
