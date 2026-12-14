"""Права доступа (упрощённая модель).

* Любой вошедший пользователь видит данные и может создавать записи.
* Обычный пользователь изменяет и удаляет только СВОИ операции и документы.
* Сотрудник (is_staff) / суперпользователь: правит любые записи,
  согласует документы, удаляет справочные данные.
"""


def is_manager(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def can_modify_object(user, obj):
    if is_manager(user):
        return True
    owner = getattr(obj, "created_by_id", None) or getattr(obj, "author_id", None)
    return user.is_authenticated and owner == user.id
