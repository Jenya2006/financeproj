"""Вспомогательные ORM-выражения для денежных агрегатов."""
from decimal import Decimal

from django.db import models
from django.db.models import Sum, Value
from django.db.models.functions import Coalesce

MONEY = models.DecimalField(max_digits=14, decimal_places=2)
ZERO = Value(Decimal("0.00"), output_field=MONEY)


def total(field="amount", condition=None):
    """Сумма поля (по умолчанию amount) с необязательным условием Q; NULL -> 0."""
    return Coalesce(
        Sum(field, filter=condition, output_field=MONEY),
        ZERO,
        output_field=MONEY,
    )
