from . import permissions


def roles(request):
    """Флаги для шаблонов: can_write (любой вошедший), can_approve (сотрудник)."""
    user = request.user
    return {
        "can_write": user.is_authenticated,
        "can_approve": permissions.is_manager(user),
    }
