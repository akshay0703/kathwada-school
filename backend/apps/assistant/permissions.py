from rest_framework.permissions import BasePermission


class IsAdminRole(BasePermission):
    """
    Hard Admin-only gate for the AI assistant, independent of the
    RolePermission table.

    The assistant is deliberately restricted to the Admin role (or a
    superuser) in code, in addition to the data-driven `ai_assistant` module
    permission. That way it stays Admin-only even if someone later grants
    another role the module's permission rows by mistake (for example by
    editing permissions in Django admin).
    """

    message = "The AI assistant is available to Administrators only."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if user.is_superuser:
            return True
        return bool(user.role) and user.role.name == "Admin"
