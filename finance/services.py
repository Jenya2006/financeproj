"""Бизнес-логика и агрегирование (вынесено из представлений)."""
import calendar
import datetime
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, ExpressionWrapper, F, Q, Sum
from django.utils import timezone

from . import permissions
from .aggregates import MONEY, total
from .models import Account, Document, Kind, Transaction


def current_month_bounds():
    today = timezone.localdate()
    last = calendar.monthrange(today.year, today.month)[1]
    return datetime.date(today.year, today.month, 1), datetime.date(today.year, today.month, last)


def accounts_with_balance():
    return (
        Account.objects.annotate(
            inc=total("transactions__amount", Q(transactions__kind=Kind.INCOME)),
            exp=total("transactions__amount", Q(transactions__kind=Kind.EXPENSE)),
        )
        .annotate(
            current_balance=ExpressionWrapper(
                F("initial_balance") + F("inc") - F("exp"), output_field=MONEY
            )
        )
        .order_by("name")
    )


SORTS = {
    "date": ("date", "id"),
    "-date": ("-date", "-id"),
    "amount": ("amount", "id"),
    "-amount": ("-amount", "-id"),
}


def filter_transactions(qs, f):
    """Поиск и фильтрация по нескольким параметрам."""
    q = (f.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(description__icontains=q)
            | Q(counterparty__name__icontains=q)
            | Q(category__name__icontains=q)
        )
    if f.get("date_from"):
        qs = qs.filter(date__gte=f["date_from"])
    if f.get("date_to"):
        qs = qs.filter(date__lte=f["date_to"])
    for field in ("kind", "category", "account"):
        if f.get(field):
            qs = qs.filter(**{field: f[field]})
    return qs


def totals(qs):
    t = qs.aggregate(
        income=total("amount", Q(kind=Kind.INCOME)),
        expense=total("amount", Q(kind=Kind.EXPENSE)),
        count=Count("id"),
    )
    t["balance"] = t["income"] - t["expense"]
    return t


# --- бизнес-процесс согласования документа
ACTIONS = {
    "submit": (Document.Status.SUBMITTED, {Document.Status.DRAFT, Document.Status.REJECTED}),
    "approve": (Document.Status.APPROVED, {Document.Status.SUBMITTED}),
    "reject": (Document.Status.REJECTED, {Document.Status.SUBMITTED}),
}


def change_document_status(document, action, user):
    if action not in ACTIONS:
        raise ValidationError("Неизвестное действие.")
    new_status, allowed_from = ACTIONS[action]
    if document.status not in allowed_from:
        raise ValidationError(f"Недопустимый переход из статуса «{document.get_status_display()}».")
    if action == "submit":
        if not permissions.can_modify_object(user, document):
            raise PermissionDenied
    else:
        if not permissions.is_manager(user):
            raise PermissionDenied
        if document.author_id == user.id and not user.is_superuser:
            raise ValidationError("Нельзя согласовывать собственный документ.")
    document.status = new_status
    document.save(update_fields=["status"])
    return document


# --- отчёт за период
def period_report(date_from, date_to):
    qs = Transaction.objects.filter(date__range=(date_from, date_to))
    summary = totals(qs)
    categories = list(
        qs.values("category__name", "kind")
        .annotate(sum=Sum("amount"), cnt=Count("id"))
        .order_by("kind", "-sum")
    )
    base = {Kind.INCOME: summary["income"], Kind.EXPENSE: summary["expense"]}
    for row in categories:
        whole = base[row["kind"]]
        row["share"] = (row["sum"] / whole * 100).quantize(Decimal("0.1")) if whole else Decimal("0")
    counterparties = list(
        qs.filter(counterparty__isnull=False)
        .values("counterparty__id", "counterparty__name")
        .annotate(
            income=total("amount", Q(kind=Kind.INCOME)),
            expense=total("amount", Q(kind=Kind.EXPENSE)),
        )
        .order_by("counterparty__name")
    )
    return {"summary": summary, "categories": categories, "counterparties": counterparties}
