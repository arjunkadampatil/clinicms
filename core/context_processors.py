from django.conf import settings

from users.permissions import user_roles


def site(request):
    roles = user_roles(request.user) if hasattr(request, "user") else set()
    return {
        "CLINIC": settings.CLINIC,
        "DEMO_MODE": settings.DEMO_MODE,
        "user_roles": roles,
        "primary_role": next((r for r in ("admin", "receptionist", "doctor", "patient") if r in roles), None),
    }
