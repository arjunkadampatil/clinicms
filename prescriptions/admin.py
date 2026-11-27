from django.contrib import admin

from .models import Medicine, Prescription, PrescriptionItem


class PrescriptionItemInline(admin.TabularInline):
    model = PrescriptionItem
    extra = 0
    readonly_fields = ("unit_price",)


@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    list_display = ("id", "appointment", "diagnosis", "created_at")
    search_fields = ("diagnosis", "appointment__patient__username")
    inlines = [PrescriptionItemInline]


@admin.register(Medicine)
class MedicineAdmin(admin.ModelAdmin):
    list_display = ("name", "strength", "form", "unit_price", "is_active")
    list_filter = ("form", "is_active")
    search_fields = ("name",)
