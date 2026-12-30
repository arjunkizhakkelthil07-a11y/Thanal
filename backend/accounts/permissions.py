"""Role-based access control permissions for Thanal."""

from rest_framework.permissions import BasePermission


class IsAdminRole(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "admin")


class HasRole(BasePermission):
    allowed_roles = ()

    def has_permission(self, request, view):
        roles = getattr(view, "allowed_roles", self.allowed_roles)
        return bool(request.user and request.user.is_authenticated and request.user.role in roles)
