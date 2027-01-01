from rest_framework import permissions


class IsOrganizerOrStaffOrReadOnly(permissions.BasePermission):
    """
    - Safe methods (GET, HEAD, OPTIONS): allowed for everyone.
    - Create (POST): allowed for authenticated staff/organizers.
    - Update/Delete (PUT, PATCH, DELETE): allowed for the event's organizer or superuser.
    """

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff)

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.is_superuser or obj.organizer_id == user.id)
        )


class IsRegistrationOwnerOrStaff(permissions.BasePermission):
    """Only the registration owner or staff may access or cancel a registration."""

    def has_object_permission(self, request, view, obj):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.is_staff or obj.user_id == user.id)
        )
