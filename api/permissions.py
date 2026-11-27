from rest_framework.permissions import SAFE_METHODS, BasePermission

from users.models import Role
from users.permissions import has_role


class IsClinicStaff(BasePermission):
    """Admins and receptionists get full access; doctors are read-only."""

    def has_permission(self, request, view):
        if has_role(request.user, Role.ADMIN, Role.RECEPTIONIST):
            return True
        return request.method in SAFE_METHODS and has_role(request.user, Role.DOCTOR)
